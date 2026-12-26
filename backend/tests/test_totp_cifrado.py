"""SEC-04: a semente do TOTP só existe cifrada em repouso e o MFA falha fechado.

Cobre o slot cifrado pela API, o backfill do boot sobre uma CÓPIA de banco antigo
(com o TOTP em texto plano), o login real depois da migração, a chave Fernet trocada
(503, nunca "sem MFA", com texto por modo), a recuperação pelo `setup_user` e a chave
malformada (o boot falha alto sem apagar nada).
"""

import logging
import re
import sqlite3
import time

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, cripto, inicializacao, segredos, setup_user, totp_segredo
from app import db as db_mod
from app.db import connect
from app.main import app

from .conftest import SENHA

NOVA = "Valida-12345!"
SEGREDO = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
PENDENTE = "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"


def _linhas_totp(caminho) -> dict[str, str]:
    conn = sqlite3.connect(caminho)
    try:
        return dict(conn.execute("SELECT chave, valor FROM config WHERE chave LIKE 'totp_secret%'"))
    finally:
        conn.close()


@pytest.fixture
def banco_antigo(tmp_path, monkeypatch):
    """Banco de ANTES do SEC-04 (migrations < 024, TOTP e pendente em texto plano).

    Constrói o banco antigo em `origem/` com só as migrations anteriores à 024, copia com
    a API de backup do sqlite para `copia/` e aponta o app para a cópia, com as migrations
    REAIS da árvore. O original fica à mão para provar que ninguém o toca."""
    reais_dir = db_mod.MIGRATIONS_DIR
    migrations = tmp_path / "migrations_antigas"
    migrations.mkdir()
    for p in sorted(reais_dir.glob("*.sql")):
        if p.name < "024":
            (migrations / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    origem = tmp_path / "origem"
    copia = tmp_path / "copia"
    origem.mkdir()
    copia.mkdir()

    monkeypatch.setattr(db_mod, "DATA_DIR", origem)
    monkeypatch.setattr(db_mod, "DB_PATH", origem / "fincontrol.db")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", migrations)
    db_mod.migrate()
    conn = db_mod.connect()
    try:
        for chave, valor in (("senha_hash", auth.ph.hash(SENHA)), ("totp_secret", SEGREDO),
                             ("totp_secret_pendente", PENDENTE)):
            conn.execute("INSERT INTO config (chave, valor) VALUES (?, ?)", (chave, valor))
        conn.commit()
        destino = sqlite3.connect(copia / "fincontrol.db")
        try:
            conn.backup(destino)
        finally:
            destino.close()
    finally:
        conn.close()

    monkeypatch.setattr(db_mod, "DATA_DIR", copia)
    monkeypatch.setattr(db_mod, "DB_PATH", copia / "fincontrol.db")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", reais_dir)
    # O boot descarta o retrato se falhar e marca `_feito`: ambos voltam ao estado da suíte.
    monkeypatch.setattr(inicializacao, "_feito", False)
    monkeypatch.setattr(segredos, "_cache", segredos._cache)
    return origem / "fincontrol.db", copia / "fincontrol.db"


def _ativar_mfa_no_banco() -> pyotp.TOTP:
    segredo = pyotp.random_base32()
    db = connect()
    totp_segredo.gravar(db, segredo)
    db.commit()
    db.close()
    return pyotp.TOTP(segredo)


def test_ativar_mfa_pela_api_grava_so_ciphertext(autenticado):
    r = autenticado.post("/api/auth/mfa/iniciar", json={})
    assert r.status_code == 200, r.text
    segredo = r.json()["secret"]
    r = autenticado.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(segredo).now()})
    assert r.status_code == 200, r.text

    db = connect()
    try:
        valores = {x["chave"]: x["valor"] for x in db.execute("SELECT chave, valor FROM config")}
    finally:
        db.close()
    assert valores["totp_secret_enc"].startswith("gAAAA")
    assert segredo not in valores["totp_secret_enc"]
    assert not {"totp_secret", "totp_secret_pendente", "totp_secret_pendente_enc"} & valores.keys()
    assert all(segredo not in v for v in valores.values())

    with TestClient(app) as outro:
        r = outro.post("/api/auth/login", json={"senha": SENHA})
        assert (r.status_code, r.json()["detail"]) == (401, "codigo_totp_necessario")
        # O código da confirmação já foi gasto (anti-replay): usa o do próximo passo, dentro da janela.
        proximo = pyotp.TOTP(segredo).at(time.time() + 30)
        r = outro.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": proximo})
        assert r.status_code == 200, r.text


def test_backfill_sobre_copia_de_banco_antigo(banco_antigo):
    origem, copia = banco_antigo

    inicializacao.inicializar()
    inicializacao._feito = False  # segunda passada: idempotente, sem tocar em nada
    inicializacao.inicializar()

    linhas = _linhas_totp(copia)
    assert set(linhas) == {"totp_secret_enc", "totp_secret_pendente_enc"}
    db = connect()
    try:
        assert totp_segredo.ler(db) == SEGREDO
        assert totp_segredo.ler(db, pendente=True) == PENDENTE
    finally:
        db.close()
    assert SEGREDO not in "".join(linhas.values())
    # O original nunca foi tocado: continua em texto plano.
    assert _linhas_totp(origem) == {"totp_secret": SEGREDO, "totp_secret_pendente": PENDENTE}

    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"senha": SENHA})
        assert (r.status_code, r.json()["detail"]) == (401, "codigo_totp_necessario")
        r = c.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": pyotp.TOTP(SEGREDO).now()})
        assert r.status_code == 200, r.text


def test_backfill_nao_deixa_o_plano_nas_paginas_do_arquivo(banco_antigo):
    _, copia = banco_antigo

    inicializacao.inicializar()

    bruto = b"".join(p.read_bytes() for p in copia.parent.glob("fincontrol.db*"))
    assert SEGREDO.encode() not in bruto
    assert PENDENTE.encode() not in bruto


def test_503_e_ciente_do_modo(monkeypatch, cliente):
    monkeypatch.setattr(auth, "MODO_DESKTOP", False)
    assert "python -m app.setup_user" in auth._mfa_indisponivel_detalhe()
    monkeypatch.setattr(auth, "MODO_DESKTOP", True)
    embutido = auth._mfa_indisponivel_detalhe()
    assert "pre-migracao" in embutido
    assert "setup_user" not in embutido

    monkeypatch.setattr(auth, "MODO_DESKTOP", False)
    _ativar_mfa_no_banco()
    monkeypatch.setattr(cripto, "chave_mestra", lambda: Fernet.generate_key())
    r = cliente.post("/api/auth/login", json={"senha": SENHA})
    assert r.status_code == 503
    assert "python -m app.setup_user" in r.json()["detail"]


def test_login_com_chave_trocada_falha_fechado(autenticado, monkeypatch, caplog):
    totp = _ativar_mfa_no_banco()
    monkeypatch.setattr(cripto, "chave_mestra", lambda: Fernet.generate_key())

    with TestClient(app) as novo, caplog.at_level(logging.ERROR, logger="uvicorn.error"):
        r = novo.post("/api/auth/login", json={"senha": SENHA})
        assert r.status_code == 503, r.text
        r = novo.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": totp.now()})
        assert r.status_code == 503, r.text
        # Senha errada: 401 comum, sem sinal de que existe MFA (nem de que ele está ilegível).
        r = novo.post("/api/auth/login", json={"senha": "senha-errada-123!"})
        assert r.status_code == 401
        assert r.json()["detail"] == "E-mail ou senha incorretos"

    r = autenticado.get("/api/auth/mfa")
    assert r.status_code == 200 and r.json() == {"ativo": True}
    assert "ilegível" in caplog.text
    assert totp.secret not in caplog.text


def _roteiro(monkeypatch, resposta_2fa):
    senhas = iter([NOVA, NOVA])
    monkeypatch.setattr(setup_user.getpass, "getpass", lambda *a, **k: next(senhas))
    monkeypatch.setattr("builtins.input", lambda *a, **k: resposta_2fa)


def test_recuperacao_no_servidor_com_slot_ilegivel(cliente, monkeypatch, capsys):
    """O 503 do servidor aponta `setup_user`: 'n' apaga os slots e 'S' regrava com a chave atual."""
    _ativar_mfa_no_banco()
    db = connect()
    totp_segredo.gravar(db, PENDENTE, pendente=True)
    db.commit()
    db.close()
    chave_nova = Fernet.generate_key()
    monkeypatch.setattr(cripto, "chave_mestra", lambda: chave_nova)
    assert cliente.post("/api/auth/login", json={"senha": SENHA}).status_code == 503

    _roteiro(monkeypatch, "n")
    setup_user.main()

    r = cliente.post("/api/auth/login", json={"senha": NOVA})
    assert r.status_code == 200, r.text
    r = cliente.get("/api/auth/mfa", headers={"Authorization": f"Bearer {r.json()['token']}"})
    assert r.json() == {"ativo": False}

    # Mesmo cenário, agora regravando o 2FA com a chave atual.
    ilegivel = Fernet(Fernet.generate_key()).encrypt(b"x").decode()
    db = connect()
    db.execute("INSERT INTO config (chave, valor) VALUES (?, ?)", (totp_segredo.SLOT, ilegivel))
    db.commit()
    db.close()
    assert cliente.post("/api/auth/login", json={"senha": NOVA}).status_code == 503
    capsys.readouterr()
    _roteiro(monkeypatch, "S")
    setup_user.main()
    segredo = pyotp.TOTP(re.search(r"secret manual: ([A-Z2-7]+)", capsys.readouterr().out).group(1))
    r = cliente.post("/api/auth/login", json={"senha": NOVA})
    assert (r.status_code, r.json()["detail"]) == (401, "codigo_totp_necessario")
    r = cliente.post("/api/auth/login", json={"senha": NOVA, "codigo_totp": segredo.now()})
    assert r.status_code == 200, r.text


def test_chave_fernet_malformada_falha_alto_e_preserva_o_plano(banco_antigo, monkeypatch):
    _, copia = banco_antigo
    monkeypatch.setattr(cripto, "chave_mestra", lambda: b"nao-e-uma-chave-fernet")

    with pytest.raises(RuntimeError) as exc:
        inicializacao.inicializar()

    assert "FINCONTROL_FERNET_KEY" in str(exc.value)
    assert SEGREDO not in str(exc.value) and PENDENTE not in str(exc.value)
    assert _linhas_totp(copia) == {"totp_secret": SEGREDO, "totp_secret_pendente": PENDENTE}


def test_chave_que_nao_confere_na_releitura_preserva_o_plano(banco_antigo, monkeypatch):
    """A conferência pós-gravação é o que autoriza o DELETE: se o round trip não fecha, nada é apagado."""
    _, copia = banco_antigo
    monkeypatch.setattr(cripto, "descriptografar", lambda token: "outro-valor")

    with pytest.raises(RuntimeError):
        inicializacao.inicializar()

    assert _linhas_totp(copia) == {"totp_secret": SEGREDO, "totp_secret_pendente": PENDENTE}


# --- Migration 024: gatilhos que impedem recriar o TOTP em texto plano -------------------------------

_MSG_GATILHO = "TOTP em texto plano"
_UPSERT = (
    "INSERT INTO config (chave, valor) VALUES (?, ?) "
    "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor"
)


@pytest.mark.parametrize("chave", ["totp_secret", "totp_secret_pendente"])
def test_gatilhos_bloqueiam_texto_plano(chave):
    db = connect()
    try:
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute("INSERT INTO config (chave, valor) VALUES (?, 'X')", (chave,))
        db.rollback()
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute(_UPSERT, (chave, "X"))
        db.rollback()
        assert db.execute("SELECT COUNT(*) FROM config WHERE chave = ?", (chave,)).fetchone()[0] == 0
    finally:
        db.close()


def test_gatilho_bloqueia_update_para_texto_plano_inclusive_renomeando_a_chave():
    db = connect()
    try:
        db.execute("INSERT INTO config (chave, valor) VALUES ('totp_secret_enc', 'gAAAA-x')")
        db.commit()
        # UPDATE de uma linha plana que já exista só é possível com o gatilho fora; aqui a
        # rota de regressão é renomear o slot cifrado para o nome plano.
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute("UPDATE config SET chave = 'totp_secret' WHERE chave = 'totp_secret_enc'")
        db.rollback()
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute("UPDATE config SET chave = 'totp_secret_pendente' WHERE chave = 'totp_secret_enc'")
        db.rollback()
        assert db.execute("SELECT valor FROM config WHERE chave = 'totp_secret_enc'").fetchone()[0] == "gAAAA-x"
    finally:
        db.rollback()
        db.close()


def test_gatilhos_nao_atrapalham_outras_chaves_nem_delete():
    db = connect()
    try:
        db.execute(_UPSERT, ("totp_secret_enc", "gAAAA-1"))
        db.execute(_UPSERT, ("totp_secret_enc", "gAAAA-2"))
        db.execute(_UPSERT, ("totp_secret_pendente_enc", "gAAAA-3"))
        db.execute(_UPSERT, ("outra_chave", "v"))
        db.execute("UPDATE config SET valor = 'v2' WHERE chave = 'outra_chave'")
        db.execute("DELETE FROM config WHERE chave = 'totp_secret'")
        db.execute("DELETE FROM config")
        db.commit()
        assert db.execute("SELECT COUNT(*) FROM config").fetchone()[0] == 0
    finally:
        db.close()


def test_024_e_a_unica_migration_nova_e_idempotente(banco_antigo):
    _, copia = banco_antigo
    nomes = sorted(p.name for p in db_mod.MIGRATIONS_DIR.glob("*.sql"))
    assert nomes.index("024_totp_cifrado.sql") == 23
    assert nomes[-1] == "024_totp_cifrado.sql"

    db_mod.migrate()
    db_mod.migrate()

    conn = sqlite3.connect(copia)
    try:
        assert [r[0] for r in conn.execute("SELECT nome FROM schema_migrations ORDER BY nome")] == nomes
        gatilhos = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    finally:
        conn.close()
    assert {"totp_sem_texto_plano_ins", "totp_sem_texto_plano_upd"} <= gatilhos


def test_024_nao_toca_o_plano_existente_e_o_backfill_roda_com_os_gatilhos(banco_antigo):
    _, copia = banco_antigo
    db_mod.migrate()  # só a 024: cria os gatilhos DEPOIS de o plano já existir

    assert _linhas_totp(copia) == {"totp_secret": SEGREDO, "totp_secret_pendente": PENDENTE}
    inicializacao.inicializar()

    assert set(_linhas_totp(copia)) == {"totp_secret_enc", "totp_secret_pendente_enc"}


def test_gatilho_bloqueia_update_de_valor_numa_linha_plana_ja_existente():
    # Uma linha plana só existe num banco que o gatilho de INSERT não viu (banco antigo):
    # simula tirando o gatilho de INSERT dentro de uma transação desfeita ao fim.
    db = connect()
    try:
        db.execute("BEGIN")
        db.execute("DROP TRIGGER totp_sem_texto_plano_ins")
        db.execute("INSERT INTO config (chave, valor) VALUES ('totp_secret', 'X')")
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute("UPDATE config SET valor = 'Y' WHERE chave = 'totp_secret'")
        with pytest.raises(sqlite3.IntegrityError, match=_MSG_GATILHO):
            db.execute(_UPSERT, ("totp_secret", "Z"))
    finally:
        db.rollback()
        db.close()
    db = connect()
    try:
        assert db.execute("SELECT COUNT(*) FROM config WHERE chave = 'totp_secret'").fetchone()[0] == 0
        assert db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name = 'totp_sem_texto_plano_ins'"
        ).fetchone()[0] == 1
    finally:
        db.close()
