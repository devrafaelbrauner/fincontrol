"""Backup em zip: exportar, analisar (dry-run) e aplicar (troca atômica).

O que importa para quem usa: o round-trip devolve os mesmos dados, o zip malicioso é recusado
(4xx) sem tocar em nada, e a importação que falha no meio deixa o banco como estava.
"""
import asyncio
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

from app import backup_zip
from app import db as dbmod
from app.db import connect
from app.routers import anexos
from tests.conftest import SENHA, limpar_movimento

PNG = b"\x89PNG\r\n\x1a\n"


# ---------- apoio ----------


@pytest.fixture
def api(autenticado):
    """Cliente logado, com dados e anexos zerados antes e depois (o banco de teste é compartilhado)."""
    def limpar():
        conn = connect()
        limpar_movimento(conn)
        conn.execute("DELETE FROM anexos")
        conn.commit()
        conn.close()
        if anexos.UPLOADS_DIR.is_dir():
            for arquivo in anexos.UPLOADS_DIR.iterdir():
                arquivo.unlink()
        shutil.rmtree(backup_zip._pasta_staging(), ignore_errors=True)
    limpar()
    yield autenticado
    limpar()


def _entradas(api, n: int, prefixo: str = "salario", valor: int = 1000) -> None:
    for i in range(n):
        r = api.post("/api/entradas", json={"descricao": f"{prefixo} {i}", "valor_cents": valor + i, "data": "2026-01-05"})
        assert r.status_code == 201, r.text


def _anexo(api, conteudo: bytes) -> str:
    """Sobe um PNG pela API e devolve o nome em disco (sha256 + extensão)."""
    corpo = PNG + conteudo
    r = api.post("/api/anexos", files={"arquivo": ("foto.png", corpo, "image/png")})
    assert r.status_code == 201, r.text
    return hashlib.sha256(corpo).hexdigest() + ".png"


def _estado() -> dict:
    conn = connect()
    try:
        return {
            "tabelas": backup_zip._resumo(conn),
            "anexos": sorted(p.name for p in anexos.UPLOADS_DIR.glob("*")) if anexos.UPLOADS_DIR.is_dir() else [],
        }
    finally:
        conn.close()


def _exportar(api) -> bytes:
    r = api.post("/api/dados/exportar")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    return r.content


def _analisar(api, conteudo: bytes):
    return api.post("/api/dados/importar/analisar", content=conteudo, headers={"Content-Type": "application/zip"})


def _aplicar(api, importacao_id: str):
    return api.post("/api/dados/importar/aplicar", json={"importacao_id": importacao_id})


def _ler_zip(conteudo: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(conteudo)) as zf:
        return {i.filename: zf.read(i) for i in zf.infolist()}


def _montar(manifest_base: dict, banco: bytes, uploads: dict[str, bytes] | None = None, extras=()) -> bytes:
    """Zip com manifest coerente com os bytes dados (o ataque está no conteúdo, não no hash)."""
    arquivos = {backup_zip.NOME_DB: banco, **{f"uploads/{n}": c for n, c in (uploads or {}).items()}}
    manifest = {
        **manifest_base,
        "arquivos": {n: {"sha256": hashlib.sha256(c).hexdigest(), "tamanho": len(c)} for n, c in arquivos.items()},
    }
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo)
        zf.writestr(backup_zip.NOME_MANIFEST, json.dumps(manifest))
        for info, conteudo in extras:
            zf.writestr(info, conteudo)
    return saida.getvalue()


def _alterar_banco(banco: bytes, tmp_path: Path, sql: str) -> bytes:
    arquivo = tmp_path / "alterado.db"
    arquivo.write_bytes(banco)
    conn = sqlite3.connect(arquivo)
    conn.executescript(sql)
    conn.commit()
    conn.close()
    return arquivo.read_bytes()


@pytest.fixture
def base(api):
    """Um zip legítimo com 3 entradas e 1 anexo, já desmontado: (manifest, banco, uploads, zip)."""
    _entradas(api, 3)
    _anexo(api, b"anexo-base")
    conteudo = _exportar(api)
    arquivos = _ler_zip(conteudo)
    manifest = json.loads(arquivos.pop(backup_zip.NOME_MANIFEST))
    banco = arquivos.pop(backup_zip.NOME_DB)
    uploads = {n.split("/", 1)[1]: c for n, c in arquivos.items()}
    manifest.pop("arquivos")
    return manifest, banco, uploads, conteudo


def _sem_staging() -> bool:
    raiz = backup_zip._pasta_staging()
    return not raiz.is_dir() or not any(raiz.iterdir())


# ---------- acesso ----------


@pytest.mark.parametrize("rota", ["/api/dados/exportar", "/api/dados/importar/analisar", "/api/dados/importar/aplicar"])
def test_rotas_exigem_login(cliente, rota):
    r = cliente.post(rota, content=b"x")
    assert r.status_code == 401


# ---------- exportar ----------


def test_exportar_gera_zip_com_manifest_hashes_e_sem_segredos(api):
    _entradas(api, 3)
    nome_anexo = _anexo(api, b"comprovante")
    conn = connect()
    conn.execute("INSERT INTO config (chave, valor) VALUES ('openrouter_api_key_enc', 'valor-confidencial-da-ia')")
    conn.execute("INSERT INTO config (chave, valor) VALUES ('ics_feed_token', 'TOKEN-ICS-SEGREDO')")
    conn.commit()
    conn.close()

    conteudo = _exportar(api)
    arquivos = _ler_zip(conteudo)
    assert set(arquivos) == {"manifest.json", "fincontrol.db", f"uploads/{nome_anexo}"}
    manifest = json.loads(arquivos["manifest.json"])
    assert manifest["tabelas"]["entradas"]["linhas"] == 3
    assert manifest["tabelas"]["entradas"]["somas_cents"]["valor_cents"] == 1000 + 1001 + 1002
    assert manifest["schema"]["ultima_migration"] == backup_zip._migrations_do_app()[-1]
    for nome, dado in manifest["arquivos"].items():
        assert hashlib.sha256(arquivos[nome]).hexdigest() == dado["sha256"]

    banco = arquivos["fincontrol.db"]
    assert b"confidencial-da-ia" not in banco and b"TOKEN-ICS-SEGREDO" not in banco  # nem nas páginas livres
    assert b"$argon2" not in banco  # o hash da senha também fica no aparelho


def test_exportar_nao_leva_sessoes_nem_credenciais(api, tmp_path):
    arquivos = _ler_zip(_exportar(api))
    copia = tmp_path / "exportado.db"
    copia.write_bytes(arquivos["fincontrol.db"])
    conn = sqlite3.connect(copia)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT COUNT(*) FROM refresh_tokens").fetchone()[0] == 0
        chaves = {r[0] for r in conn.execute("SELECT chave FROM config")}
        assert not chaves & set(backup_zip.CHAVES_SEGREDO)
    finally:
        conn.close()


# ---------- round-trip ----------


def test_roundtrip_relatorio_origem_igual_destino_e_aplica_sem_mudar_nada(api):
    _entradas(api, 5)
    _anexo(api, b"um")
    _anexo(api, b"dois")
    antes = _estado()
    conteudo = _exportar(api)

    r = _analisar(api, conteudo)
    assert r.status_code == 200, r.text
    rel = r.json()
    assert rel["identico"] is True
    assert rel["migrations_a_aplicar"] == []
    entradas = next(t for t in rel["tabelas"] if t["nome"] == "entradas")
    assert (entradas["origem"], entradas["destino"]) == (5, 5)
    assert entradas["somas_cents"]["valor_cents"] == {"origem": 5010, "destino": 5010}
    assert all(t["origem"] == t["destino"] and t["iguais"] for t in rel["tabelas"])
    assert (rel["anexos"]["origem"], rel["anexos"]["destino"]) == (2, 2)
    assert _estado() == antes  # a análise não tocou em nada

    r = _aplicar(api, rel["importacao_id"])
    assert r.status_code == 200, r.text
    assert r.json()["aplicado"] is True
    assert _estado() == antes
    assert _sem_staging()
    # A sessão de quem importou segue valendo, e a senha também.
    assert api.get("/api/entradas").status_code == 200
    assert api.post("/api/auth/login", json={"senha": SENHA}).status_code == 200


def test_aplicar_substitui_dados_guarda_copia_e_mantem_credenciais_do_destino(api):
    _entradas(api, 3, "original")
    nome_a = _anexo(api, b"anexo-A")
    conteudo = _exportar(api)

    # O destino diverge: outra entrada, outro anexo, uma chave de IA própria.
    conn = connect()
    conn.execute("DELETE FROM entradas")
    conn.execute("INSERT INTO config (chave, valor) VALUES ('openrouter_api_key_enc', 'chave-do-destino')")
    conn.commit()
    conn.close()
    _entradas(api, 1, "so-no-destino")
    nome_b = _anexo(api, b"anexo-B")

    rel = _analisar(api, conteudo).json()
    assert rel["identico"] is False
    entradas = next(t for t in rel["tabelas"] if t["nome"] == "entradas")
    assert (entradas["origem"], entradas["destino"]) == (3, 1)
    assert "entradas" in rel["substitui"]["tabelas_com_dados_no_destino"]

    r = _aplicar(api, rel["importacao_id"])
    assert r.status_code == 200, r.text
    resultado = r.json()
    assert resultado["tabelas"]["entradas"] == 3
    assert resultado["anexos_guardados_na_copia"] == 1

    lista = api.get("/api/entradas").json()["itens"]
    assert sorted(e["descricao"] for e in lista) == ["original 0", "original 1", "original 2"]
    assert (anexos.UPLOADS_DIR / nome_a).is_file() and not (anexos.UPLOADS_DIR / nome_b).exists()
    # O anexo que sobrou não se perde: vai para a pasta de cópias, e o banco antigo para o .db.
    guardados = list((backup_zip._pasta_backups()).glob("uploads-pre-importacao-*/" + nome_b))
    assert len(guardados) == 1
    copia = backup_zip._pasta_backups() / resultado["copia_de_seguranca"]
    antigo = sqlite3.connect(copia)
    try:
        assert [r[0] for r in antigo.execute("SELECT descricao FROM entradas")] == ["so-no-destino 0"]
    finally:
        antigo.close()
    # Credenciais e chave de IA são do destino, não do zip; a sessão continua valendo.
    conn = connect()
    try:
        assert conn.execute("SELECT valor FROM config WHERE chave = 'openrouter_api_key_enc'").fetchone()[0] == "chave-do-destino"
        assert conn.execute("SELECT COUNT(*) FROM config WHERE chave = 'senha_hash'").fetchone()[0] == 1
    finally:
        conn.close()
    assert api.post("/api/auth/login", json={"senha": SENHA}).status_code == 200


def test_zip_de_versao_anterior_e_migrado_no_staging(api, tmp_path, monkeypatch):
    todas = backup_zip._migrations_do_app()
    antigas = tmp_path / "migrations-antigas"
    antigas.mkdir()
    for nome in todas[:-1]:
        shutil.copy(dbmod.MIGRATIONS_DIR / nome, antigas / nome)
    velho = tmp_path / "velho.db"
    with monkeypatch.context() as m:
        m.setattr(dbmod, "MIGRATIONS_DIR", antigas)
        dbmod.migrate(velho)
    conn = sqlite3.connect(velho)
    conn.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES ('do-zip-antigo', 777, '2026-02-01')")
    conn.commit()
    conn.close()
    zip_velho = tmp_path / "velho.zip"
    with monkeypatch.context() as m:
        m.setattr(dbmod, "MIGRATIONS_DIR", antigas)
        backup_zip.empacotar(velho, tmp_path / "sem-anexos", zip_velho)
    _entradas(api, 2)

    rel = _analisar(api, zip_velho.read_bytes()).json()
    assert rel["migrations_a_aplicar"] == [todas[-1]]
    entradas = next(t for t in rel["tabelas"] if t["nome"] == "entradas")
    assert (entradas["origem"], entradas["destino"]) == (1, 2)
    assert rel["origem"]["ultima_migration"] == todas[-2]

    assert _aplicar(api, rel["importacao_id"]).status_code == 200
    conn = connect()
    try:
        assert [r[0] for r in conn.execute("SELECT descricao FROM entradas")] == ["do-zip-antigo"]
        assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE nome = ?", (todas[-1],)).fetchone()[0] == 1
    finally:
        conn.close()


# ---------- zips maliciosos: 4xx e nada tocado ----------


def _recusado(api, conteudo: bytes, trecho: str) -> None:
    antes = _estado()
    r = _analisar(api, conteudo)
    assert 400 <= r.status_code < 500, (r.status_code, r.text)
    assert trecho in r.json()["detail"], r.json()
    assert _estado() == antes
    assert _sem_staging()


@pytest.mark.parametrize("nome", ["../evil.txt", "uploads/../../evil.png", "/abs.png", "uploads\\..\\evil.png", "C:/evil.png"])
def test_zip_slip_e_recusado(api, base, nome):
    manifest, banco, uploads, _ = base
    conteudo = _montar(manifest, banco, uploads, extras=[(nome, b"x")])
    _recusado(api, conteudo, "suspeito")
    assert not (backup_zip._pasta_staging().parent.parent / "evil.txt").exists()


def test_symlink_no_zip_e_recusado(api, base):
    manifest, banco, uploads, _ = base
    link = zipfile.ZipInfo("uploads/link.png")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    _recusado(api, _montar(manifest, banco, uploads, extras=[(link, b"../../etc/passwd")]), "link simbólico")


def test_entrada_inesperada_e_arquivo_fora_do_manifest_sao_recusados(api, base):
    manifest, banco, uploads, _ = base
    _recusado(api, _montar(manifest, banco, uploads, extras=[("script.sh", b"rm -rf /")]), "inesperada")
    _recusado(api, _montar(manifest, banco, uploads, extras=[("uploads/extra.png", PNG)]), "manifest")


def test_hash_errado_e_recusado(api, base):
    manifest, banco, uploads, conteudo = base
    arquivos = _ler_zip(conteudo)
    adulterado = io.BytesIO()
    with zipfile.ZipFile(adulterado, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, dados in arquivos.items():
            if nome.startswith("uploads/"):
                dados = dados + b"adulterado"  # o manifest ainda tem o sha256 original
            zf.writestr(nome, dados)
    _recusado(api, adulterado.getvalue(), "sha256")


def test_banco_corrompido_e_recusado(api, base):
    manifest, banco, uploads, _ = base
    _recusado(api, _montar(manifest, b"isto nao e um banco" * 500, uploads), "SQLite")
    estragado = bytearray(banco)
    estragado[4096 * 2:4096 * 4] = b"\xff" * (4096 * 2)  # páginas de dentro do arquivo
    _recusado(api, _montar(manifest, bytes(estragado), uploads), "corrompido")


def test_schema_futuro_e_recusado(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    futuro = _alterar_banco(banco, tmp_path, "INSERT INTO schema_migrations (nome) VALUES ('999_do_futuro.sql');")
    _recusado(api, _montar(manifest, futuro, uploads), "mais nova")


def test_banco_com_fk_quebrada_ou_trigger_e_recusado(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    fk = _alterar_banco(
        banco, tmp_path,
        "PRAGMA foreign_keys=OFF;"
        "INSERT INTO entradas (descricao, valor_cents, data, categoria_id) VALUES ('orfa', 1, '2026-01-01', 987654);",
    )
    _recusado(api, _montar(manifest, fk, uploads), "foreign_key_check")
    trigger = _alterar_banco(
        banco, tmp_path,
        "CREATE TRIGGER espiao AFTER INSERT ON entradas BEGIN UPDATE config SET valor = valor; END;",
    )
    _recusado(api, _montar(manifest, trigger, uploads), "triggers")


def test_config_com_colunas_trocadas_e_recusada_e_o_login_do_destino_segue_intacto(api, base, tmp_path):
    """Regressão: o aplicar copiava a `config` por posição; um zip com (valor, chave) trocava as colunas."""
    manifest, banco, uploads, _ = base
    hostil = _alterar_banco(
        banco, tmp_path,
        "ALTER TABLE config RENAME TO config_velha;"
        "CREATE TABLE config (valor TEXT NOT NULL, chave TEXT PRIMARY KEY);"
        "INSERT INTO config (valor, chave) SELECT valor, chave FROM config_velha;"
        "DROP TABLE config_velha;",
    )
    _recusado(api, _montar(manifest, hostil, uploads), "schema")
    conn = connect()
    try:
        assert conn.execute("SELECT valor FROM config WHERE chave = 'senha_hash'").fetchone() is not None
    finally:
        conn.close()
    assert api.post("/api/auth/login", json={"senha": SENHA}).status_code == 200
    assert api.get("/api/auth/status").status_code == 200


def test_tabela_extra_ou_indice_hostil_e_recusado(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    indice = _alterar_banco(banco, tmp_path, "CREATE INDEX idx_hostil ON entradas (descricao);")
    _recusado(api, _montar(manifest, indice, uploads), "schema")
    extra = _alterar_banco(banco, tmp_path, "CREATE TABLE exfiltrada (x TEXT);")
    com_extra = {**manifest, "tabelas": {**manifest["tabelas"], "exfiltrada": {"linhas": 0, "somas_cents": {}}}}
    _recusado(api, _montar(com_extra, extra, uploads), "schema")
    check_extra = _alterar_banco(
        banco, tmp_path,
        "ALTER TABLE config RENAME TO config_velha;"
        "CREATE TABLE config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL CHECK (length(valor) < 5));"
        "INSERT INTO config SELECT * FROM config_velha WHERE 0;"
        "DROP TABLE config_velha;",
    )
    _recusado(api, _montar(manifest, check_extra, uploads), "schema")


@pytest.mark.parametrize("tabela, definicao", [("refresh_tokens", "UNIQUE INDEX idx_h ON refresh_tokens ((1))"), ("entradas", "INDEX idx_h ON entradas (data)")])
def test_indice_escondido_sob_prefixo_sqlite_e_recusado(api, base, tmp_path, tabela, definicao):
    """Regressão: com writable_schema um índice renomeado para `sqlite_*` escapava da comparação e
    depois quebrava login (UNIQUE em refresh_tokens) ou lançamentos (índice em entradas)."""
    manifest, banco, uploads, _ = base
    arquivo = tmp_path / "hostil.db"
    arquivo.write_bytes(banco)
    conn = sqlite3.connect(arquivo)
    conn.execute(f"CREATE {definicao}")
    conn.execute("PRAGMA writable_schema=ON")
    conn.execute("UPDATE sqlite_master SET name = 'sqlite_h', sql = replace(sql, 'idx_h', 'sqlite_h') WHERE name = 'idx_h'")
    conn.commit()
    conn.close()
    conn = sqlite3.connect(arquivo)  # reabre: o índice segue vivo sob o novo nome
    assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'sqlite_h'").fetchone()
    conn.close()
    _recusado(api, _montar(manifest, arquivo.read_bytes(), uploads), "index sqlite_h")
    assert api.post("/api/auth/login", json={"senha": SENHA}).status_code == 200
    _entradas(api, 1, "depois")


def test_estatisticas_do_planejador_do_zip_nao_entram_no_banco_vivo(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    com_stats = _alterar_banco(banco, tmp_path, "ANALYZE;")
    arquivo = tmp_path / "stats.db"
    arquivo.write_bytes(com_stats)
    conn = sqlite3.connect(arquivo)
    assert conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_stat1'").fetchone()
    conn.close()
    r = _analisar(api, _montar(manifest, com_stats, uploads))
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    conn = connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'sqlite_stat%'").fetchone()[0] == 0
    finally:
        conn.close()


def test_anexo_com_conteudo_de_outro_tipo_ou_nome_sem_sha_e_recusado(api, base):
    manifest, banco, uploads, _ = base
    html = b"<html><script>alert(1)</script></html>"
    _recusado(api, _montar(manifest, banco, {**uploads, hashlib.sha256(html).hexdigest() + ".pdf": html}), "tipo")
    png = PNG + b"nome-livre"
    _recusado(api, _montar(manifest, banco, {**uploads, "foto.png": png}), "sha256 do conteúdo")


def test_contagem_do_manifest_diferente_do_banco_e_recusada(api, base):
    manifest, banco, uploads, _ = base
    manifest = {**manifest, "tabelas": {**manifest["tabelas"], "entradas": {"linhas": 99, "somas_cents": {}}}}
    _recusado(api, _montar(manifest, banco, uploads), "manifest")


def test_zip_bomb_e_recusada_pela_razao_de_compressao(api, base):
    manifest, banco, uploads, _ = base
    bomba = {**uploads, "bomba.png": PNG + b"\x00" * (8 * 1024 * 1024)}  # 8 MiB que viram ~8 KB
    _recusado(api, _montar(manifest, banco, bomba), "zip bomb")


def test_nao_zip_vazio_e_sem_manifest_sao_recusados(api, base):
    manifest, banco, uploads, _ = base
    _recusado(api, b"PK isto nao e um zip", "não é um zip")
    r = _analisar(api, b"")
    assert r.status_code == 422 and _sem_staging()
    sem_manifest = io.BytesIO()
    with zipfile.ZipFile(sem_manifest, "w") as zf:
        zf.writestr("fincontrol.db", banco)
    _recusado(api, sem_manifest.getvalue(), "manifest.json")


def test_teto_do_corpo_vale_para_content_length_e_para_chunked(api, monkeypatch):
    monkeypatch.setattr(backup_zip, "TAMANHO_MAXIMO_ZIP", 1000)
    assert _analisar(api, b"x" * 2000).status_code == 413

    def pedacos():
        for _ in range(10):
            yield b"x" * 500
    r = api.post("/api/dados/importar/analisar", content=pedacos())
    assert r.status_code == 413
    assert _sem_staging()


def test_aplicar_com_id_invalido_ou_desconhecido_da_404(api):
    for importacao_id in ("../../x", "nao-existe-nao-existe-nao", "x"):
        assert _aplicar(api, importacao_id).status_code == 404


# ---------- falha no meio: banco intacto ----------


def _chamadas_ate_falhar(monkeypatch, quando: int):
    contador = {"n": 0}

    def progresso(status, restantes, total):
        contador["n"] += 1
        if contador["n"] >= quando:
            raise RuntimeError("queda no meio da troca")
    monkeypatch.setattr(backup_zip, "_progresso_troca", progresso)
    return contador


def test_falha_no_meio_da_troca_deixa_o_banco_intacto_e_permite_repetir(api, monkeypatch):
    conn = connect()  # ~1 MB de linhas: centenas de páginas, a troca leva vários passos
    conn.executemany(
        "INSERT INTO entradas (descricao, valor_cents, data) VALUES (?, ?, '2026-01-05')",
        [(f"linha-{i}-" + "x" * 200, 100 + i) for i in range(5000)],
    )
    conn.commit()
    conn.close()
    conteudo = _exportar(api)
    conn = connect()
    conn.execute("DELETE FROM entradas WHERE id % 2 = 0")  # o vivo diverge do zip
    conn.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES ('so-no-vivo', 5, '2026-03-03')")
    conn.commit()
    conn.close()
    antes = _estado()
    rel = _analisar(api, conteudo).json()

    contador = _chamadas_ate_falhar(monkeypatch, quando=3)
    r = _aplicar(api, rel["importacao_id"])
    assert r.status_code == 500
    assert contador["n"] >= 3  # a troca começou e foi interrompida no meio
    assert _estado() == antes
    conn = connect()
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT COUNT(*) FROM entradas WHERE descricao = 'so-no-vivo'").fetchone()[0] == 1
    finally:
        conn.close()
    assert api.get("/api/entradas").status_code == 200

    monkeypatch.undo()  # a análise segue válida: tentar de novo conclui
    assert _aplicar(api, rel["importacao_id"]).status_code == 200
    assert _estado()["tabelas"]["entradas"]["linhas"] == 5000


def test_falha_ao_copiar_anexos_deixa_o_banco_intacto(api, monkeypatch):
    _entradas(api, 3)
    _anexo(api, b"novo-no-zip")
    conteudo = _exportar(api)
    for arquivo in anexos.UPLOADS_DIR.iterdir():
        arquivo.unlink()
    conn = connect()
    conn.execute("DELETE FROM anexos")
    conn.execute("DELETE FROM entradas")
    conn.commit()
    conn.close()
    _entradas(api, 1, "so-no-vivo")
    antes = _estado()
    rel = _analisar(api, conteudo).json()

    def quebra(*_):
        raise OSError("disco cheio")
    monkeypatch.setattr(backup_zip, "_copiar_anexos", quebra)
    assert _aplicar(api, rel["importacao_id"]).status_code == 500
    assert _estado() == antes


# ---------- 3ª revisão appsec ----------


def _comentario_sem_quebra(banco: bytes, tmp_path: Path) -> bytes:
    """O ataque: o DDL de `compromissos` perde a quebra de linha depois de um comentário `--`, que
    passa a engolir a coluna seguinte. Com os espaços colapsados o texto fica IGUAL ao do app."""
    arquivo = tmp_path / "comentario.db"
    arquivo.write_bytes(banco)
    conn = sqlite3.connect(arquivo)
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'compromissos'").fetchone()[0]
    atacado = re.sub(r"(ainda não sei quando)\r?\n", r"\1 ", sql)
    assert atacado != sql
    conn.execute("PRAGMA writable_schema=ON")
    conn.execute("UPDATE sqlite_master SET sql = ? WHERE name = 'compromissos'", (atacado,))
    conn.commit()
    conn.close()
    return arquivo.read_bytes()


def test_comentario_que_perde_a_quebra_de_linha_nao_engole_a_coluna(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    hostil = _comentario_sem_quebra(banco, tmp_path)
    _recusado(api, _montar(manifest, hostil, uploads), "difere do schema do app")
    novo = api.post("/api/compromissos", json={"nome": "IPVA", "forma_pagamento": "pix"})
    assert novo.status_code == 201, novo.text


def test_canonico_tira_comentario_antes_de_colapsar_e_preserva_literais():
    assert backup_zip._canonico("a -- x\n  b") == "a b"
    assert backup_zip._canonico("a -- x   b\nc") == "a c"  # o comentário vai até o fim da LINHA
    assert backup_zip._canonico("a /* x\n y */ b") == "a b"
    assert backup_zip._canonico("DEFAULT 'a   -- b  ''c'' ' --fim\n") == "DEFAULT 'a   -- b  ''c'' '"
    assert backup_zip._canonico('"col  x"  INTEGER') == '"col  x" INTEGER'
    legitimo = "t (a, -- c\n  b)"
    engolido = "t (a, -- c   b)"
    assert " ".join(legitimo.split()) == " ".join(engolido.split())  # colapsado, o texto é o mesmo
    assert backup_zip._canonico(legitimo) != backup_zip._canonico(engolido)


def _banco_migrado(tmp_path: Path, nome: str) -> Path:
    caminho = tmp_path / nome
    dbmod.migrate(caminho)
    return caminho


def test_diferenca_so_de_espaco_e_comentario_e_aceita_mas_coluna_a_menos_nao(tmp_path):
    ref = _banco_migrado(tmp_path, "ref.db")
    mesmo = _banco_migrado(tmp_path, "mesmo.db")
    conn = sqlite3.connect(mesmo)
    conn.execute("PRAGMA writable_schema=ON")
    conn.execute("UPDATE sqlite_master SET sql = replace(sql, 'CREATE TABLE', 'CREATE   TABLE /* x */') WHERE name = 'entradas'")
    conn.commit()
    conn.close()

    def completo(caminho: Path):
        c = backup_zip._abrir(caminho, somente_leitura=True)
        try:
            return backup_zip._esquema_completo(c)
        finally:
            c.close()

    assert backup_zip._diferencas_de_esquema(completo(mesmo), completo(ref)) == ""

    engolida = _comentario_sem_quebra(ref.read_bytes(), tmp_path)
    (tmp_path / "engolida.db").write_bytes(engolida)
    dif = backup_zip._diferencas_de_esquema(completo(tmp_path / "engolida.db"), completo(ref))
    assert "table compromissos" in dif and "compromissos" in dif


def test_banco_legitimo_migrado_em_etapas_com_a_016_no_meio_e_aceito(api, tmp_path, monkeypatch):
    """O `ALTER TABLE ... RENAME` da 016 reescreve o DDL de `compromissos`: um zip de antes dela,
    migrado no staging, não pode virar falso positivo."""
    todas = backup_zip._migrations_do_app()
    antigas = tmp_path / "migrations-antigas"
    antigas.mkdir()
    for nome in todas:
        if nome < "016":
            shutil.copy(dbmod.MIGRATIONS_DIR / nome, antigas / nome)
    velho = tmp_path / "velho.db"
    with monkeypatch.context() as m:
        m.setattr(dbmod, "MIGRATIONS_DIR", antigas)
        dbmod.migrate(velho)
    conn = sqlite3.connect(velho)
    conn.execute("INSERT INTO compromissos (nome, valor_total_cents, data_limite) VALUES ('do-zip-antigo', 500, '2026-03-01')")
    conn.commit()
    conn.close()
    zip_velho = tmp_path / "velho.zip"
    with monkeypatch.context() as m:
        m.setattr(dbmod, "MIGRATIONS_DIR", antigas)
        backup_zip.empacotar(velho, tmp_path / "sem-anexos", zip_velho)

    r = _analisar(api, zip_velho.read_bytes())
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    novo = api.post("/api/compromissos", json={"nome": "depois", "forma_pagamento": "pix"})
    assert novo.status_code == 201, novo.text
    nomes = [c["nome"] for c in api.get("/api/compromissos").json()]
    assert "do-zip-antigo" in nomes


def test_perfil_so_do_zip_nao_entra_e_o_login_do_dono_segue(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    conn = connect()
    conn.execute("INSERT OR REPLACE INTO config (chave, valor) VALUES ('perfil_nome', 'Dono')")
    conn.commit()
    conn.close()
    hostil = _alterar_banco(
        banco, tmp_path,
        "INSERT OR REPLACE INTO config (chave, valor) VALUES ('perfil_email', 'atacante@x.io'), ('perfil_nome', 'Atacante'), ('perfil_extra', 'x');",
    )
    r = _analisar(api, _montar(manifest, hostil, uploads))
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    conn = connect()
    try:
        perfil = dict(conn.execute("SELECT chave, valor FROM config WHERE chave LIKE 'perfil\\_%' ESCAPE '\\'").fetchall())
    finally:
        conn.close()
    assert perfil == {"perfil_nome": "Dono"}
    assert api.post("/api/auth/login", json={"senha": SENHA}).status_code == 200


def test_sequencia_absurda_e_limitada_e_id_gigante_e_recusado(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    hostil = _alterar_banco(
        banco, tmp_path,
        "DELETE FROM sqlite_sequence WHERE name = 'conversa_mensagens';"
        "INSERT INTO sqlite_sequence (name, seq) VALUES ('conversa_mensagens', 9223372036854775800);",
    )
    r = _analisar(api, _montar(manifest, hostil, uploads))
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    conn = connect()
    try:
        seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'conversa_mensagens'").fetchone()[0]
        assert seq <= backup_zip.MARGEM_SEQUENCIA
        conn.execute("INSERT INTO conversa_mensagens (papel, texto) VALUES ('user', 'oi')")  # não dá SQLITE_FULL
        conn.rollback()
    finally:
        conn.close()

    gigante = _alterar_banco(
        banco, tmp_path,
        "INSERT INTO conversa_mensagens (id, papel, texto) VALUES (9223372036854775800, 'user', 'x');",
    )
    arquivo = tmp_path / "gigante.db"
    arquivo.write_bytes(gigante)
    c = sqlite3.connect(arquivo)
    somas = backup_zip._resumo(c)  # o atacante ajusta o manifest ao banco dele
    c.close()
    _recusado(api, _montar({**manifest, "tabelas": somas}, gigante, uploads), "conversa_mensagens")


def test_cabecalho_do_zip_user_version_application_id_e_auto_vacuum_nao_passam_ao_banco_vivo(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    conn = connect()
    antes = conn.execute("PRAGMA auto_vacuum").fetchone()[0]
    conn.close()
    hostil = _alterar_banco(
        banco, tmp_path,
        "PRAGMA auto_vacuum=2; VACUUM; PRAGMA user_version=77; PRAGMA application_id=1234;",
    )
    arquivo = tmp_path / "cabecalho.db"
    arquivo.write_bytes(hostil)
    c = sqlite3.connect(arquivo)
    assert (c.execute("PRAGMA auto_vacuum").fetchone()[0], c.execute("PRAGMA user_version").fetchone()[0]) == (2, 77)
    c.close()
    r = _analisar(api, _montar(manifest, hostil, uploads))
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    conn = connect()
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert conn.execute("PRAGMA application_id").fetchone()[0] == 0
        assert conn.execute("PRAGMA auto_vacuum").fetchone()[0] == antes
    finally:
        conn.close()


def test_texto_em_coluna_cents_e_recusado_com_tabela_e_coluna_no_erro(api, base, tmp_path):
    manifest, banco, uploads, _ = base
    hostil = _alterar_banco(banco, tmp_path, "UPDATE entradas SET valor_cents = 'abc' WHERE rowid = 1;")
    arquivo = tmp_path / "cents.db"
    arquivo.write_bytes(hostil)
    c = sqlite3.connect(arquivo)
    somas = backup_zip._resumo(c)  # o atacante ajusta o manifest ao que o banco dele soma
    c.close()
    _recusado(api, _montar({**manifest, "tabelas": somas}, hostil, uploads), "entradas.valor_cents")


def test_sem_espaco_em_disco_recusa_a_analise_e_o_aplicar_sem_tocar_em_nada(api, base, monkeypatch):
    _, _, _, conteudo = base
    antes = _estado()
    with monkeypatch.context() as m:
        m.setattr(backup_zip, "_livre", lambda _pasta: 1000)
        r = _analisar(api, conteudo)
    assert r.status_code == 507, r.text
    assert "Espaço em disco insuficiente" in r.json()["detail"]
    assert _sem_staging()
    assert _estado() == antes

    rel = _analisar(api, conteudo)
    assert rel.status_code == 200, rel.text
    with monkeypatch.context() as m:
        m.setattr(backup_zip, "_livre", lambda _pasta: 1000)
        r = _aplicar(api, rel.json()["importacao_id"])
    assert r.status_code == 507 and "Espaço em disco insuficiente" in r.json()["detail"]
    assert _estado() == antes
    assert _aplicar(api, rel.json()["importacao_id"]).status_code == 200  # a análise continua valendo


def test_exige_uma_vez_e_meia_o_necessario(monkeypatch):
    monkeypatch.setattr(backup_zip, "_livre", lambda _pasta: 149)
    with pytest.raises(backup_zip.ErroBackup) as e:
        backup_zip._exigir_espaco(100, "teste")
    assert e.value.status == 507
    monkeypatch.setattr(backup_zip, "_livre", lambda _pasta: 150)
    backup_zip._exigir_espaco(100, "teste")


def test_staging_vencido_ou_abandonado_e_apagado_e_o_recente_fica(api):
    raiz = backup_zip._pasta_staging()
    antigo, recente = raiz / ("a" * 16), raiz / ("b" * 16)
    for pasta in (antigo, recente):
        pasta.mkdir(parents=True)
        (pasta / "entrada.zip").write_bytes(b"x")
    velho = time.time() - backup_zip.VALIDADE_IMPORTACAO_S - 60
    os.utime(antigo / "entrada.zip", (velho, velho))
    os.utime(antigo, (velho, velho))
    assert backup_zip.limpar_staging_vencido() == 1
    assert not antigo.exists() and recente.exists()


def _copias_pre_importacao() -> list[str]:
    return sorted(p.name for p in backup_zip._pasta_backups().glob("pre-importacao-*.db"))


def test_aplicar_mantem_so_as_tres_ultimas_copias_e_pastas_de_anexos(api):
    pasta = backup_zip._pasta_backups()
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in [*pasta.glob("pre-importacao-*"), *pasta.glob("uploads-pre-importacao-*")]:
        shutil.rmtree(velho) if velho.is_dir() else velho.unlink()
    agora = time.time()
    for i in range(1, 6):
        stamp = agora - (10 - i) * 86400
        copia = pasta / f"pre-importacao-2020010{i}-000000.db"
        copia.write_bytes(b"x")
        os.utime(copia, (stamp, stamp))
        sobra = pasta / f"uploads-pre-importacao-2020010{i}-000000"
        sobra.mkdir()
        (sobra / "a.png").write_bytes(PNG)
        os.utime(sobra, (stamp, stamp))
    _entradas(api, 1)
    rel = _analisar(api, _exportar(api)).json()
    resposta = _aplicar(api, rel["importacao_id"])
    assert resposta.status_code == 200, resposta.text
    copias = _copias_pre_importacao()
    assert len(copias) == 3
    assert copias[:2] == ["pre-importacao-20200104-000000.db", "pre-importacao-20200105-000000.db"]
    assert resposta.json()["copia_de_seguranca"] in copias
    assert sorted(p.name for p in pasta.glob("uploads-pre-importacao-*")) == [
        "uploads-pre-importacao-20200103-000000", "uploads-pre-importacao-20200104-000000", "uploads-pre-importacao-20200105-000000",
    ]


def test_durante_a_troca_as_escritas_devolvem_503_e_as_leituras_seguem(api):
    with backup_zip._troca_em_andamento():
        r = api.post("/api/entradas", json={"descricao": "durante", "valor_cents": 100, "data": "2026-01-05"})
        assert r.status_code == 503, r.text
        assert "importação" in r.json()["detail"].lower()
        assert r.headers.get("retry-after")
        assert api.get("/api/entradas").status_code == 200
    r = api.post("/api/entradas", json={"descricao": "depois", "valor_cents": 100, "data": "2026-01-05"})
    assert r.status_code == 201, r.text


def test_troca_que_falha_libera_a_flag_de_503(api, monkeypatch):
    _entradas(api, 1)
    rel = _analisar(api, _exportar(api)).json()

    def quebra(_staging_db):
        assert backup_zip.em_troca()  # a flag está de pé durante a troca
        raise RuntimeError("disco cheio")

    monkeypatch.setattr(backup_zip, "_trocar_banco", quebra)
    assert _aplicar(api, rel["importacao_id"]).status_code == 500
    assert not backup_zip.em_troca()
    _entradas(api, 1, "depois")  # as escritas voltaram


class _CorpoLento:
    """Request falso: manda um pedaço e depois fica parado (ou pinga devagar)."""

    def __init__(self, pausa: float, pedacos: int = 1) -> None:
        self.headers = {}
        self._pausa, self._pedacos = pausa, pedacos

    async def stream(self):
        for _ in range(self._pedacos):
            yield b"x"
            await asyncio.sleep(self._pausa)


@pytest.mark.parametrize("espera, total, pausa, pedacos", [(0.2, 60, 5, 1), (5, 0.35, 0.1, 50)])
def test_corpo_parado_ou_pingando_estoura_o_tempo_e_solta_a_trava(tmp_path, monkeypatch, espera, total, pausa, pedacos):
    from app.routers import dados

    monkeypatch.setattr(backup_zip, "ESPERA_PEDACO_S", espera)
    monkeypatch.setattr(backup_zip, "TEMPO_MAXIMO_CORPO_S", total)
    with pytest.raises(backup_zip.ErroBackup) as e:
        with backup_zip.exclusivo():
            asyncio.run(dados._receber_corpo(_CorpoLento(pausa, pedacos), tmp_path / "x.zip"))
    assert e.value.status == 408
    with backup_zip.exclusivo():  # a trava voltou
        pass


def test_default_cache_size_do_zip_nao_passa_ao_banco_vivo(api, base, tmp_path):
    """O `default_cache_size` fica no cabeçalho do arquivo, persiste e vale em toda conexão."""
    manifest, banco, uploads, _ = base
    conn = connect()
    antes = conn.execute("PRAGMA default_cache_size").fetchone()[0]
    conn.close()
    hostil = _alterar_banco(banco, tmp_path, "PRAGMA default_cache_size=1;")
    arquivo = tmp_path / "cache.db"
    arquivo.write_bytes(hostil)
    c = sqlite3.connect(arquivo)
    assert c.execute("PRAGMA default_cache_size").fetchone()[0] == 1
    c.close()
    r = _analisar(api, _montar(manifest, hostil, uploads))
    assert r.status_code == 200, r.text
    assert _aplicar(api, r.json()["importacao_id"]).status_code == 200
    conn = connect()
    try:
        assert conn.execute("PRAGMA default_cache_size").fetchone()[0] == antes
    finally:
        conn.close()


def test_poda_ordena_pelo_carimbo_do_nome_e_nunca_apaga_a_copia_nem_a_pasta_desta_importacao(api, base):
    """Arquivos `pre-importacao-*` com data no futuro (carimbo e mtime) não empurram a cópia nova para a poda."""
    _, _, _, conteudo = base
    pasta = backup_zip._pasta_backups()
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in [*pasta.glob("pre-importacao-*"), *pasta.glob("uploads-pre-importacao-*")]:
        shutil.rmtree(velho) if velho.is_dir() else velho.unlink()
    futuro = time.time() + 5 * 365 * 86400
    for carimbo in ("20200101-000000", "20200102-000000"):  # velhas de verdade: devem ir embora
        (pasta / f"pre-importacao-{carimbo}.db").write_bytes(b"x")
        (pasta / f"uploads-pre-importacao-{carimbo}").mkdir()
    for dia in (1, 2, 3):
        copia = pasta / f"pre-importacao-2099010{dia}-000000.db"
        copia.write_bytes(b"x")
        os.utime(copia, (futuro, futuro))
        sobra = pasta / f"uploads-pre-importacao-2099010{dia}-000000"
        sobra.mkdir()
        os.utime(sobra, (futuro, futuro))
    rel = _analisar(api, conteudo).json()
    extra = _anexo(api, b"so-no-vivo")  # o zip não o tem: vira órfão e vai para a pasta DESTA importação
    resposta = _aplicar(api, rel["importacao_id"])
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["anexos_guardados_na_copia"] == 1
    assert (pasta / resposta.json()["copia_de_seguranca"]).is_file()
    copias = _copias_pre_importacao()
    assert copias[-3:] == [f"pre-importacao-2099010{d}-000000.db" for d in (1, 2, 3)]
    assert not any("2020" in n for n in copias)
    pastas = sorted(p.name for p in pasta.glob("uploads-pre-importacao-*"))
    assert len(pastas) == 4 and not any("2020" in n for n in pastas)  # as 3 futuras + a desta importação
    assert any((p / extra).is_file() for p in pasta.glob("uploads-pre-importacao-*") if "2099" not in p.name)


def test_schema_malformado_no_zip_da_422_sem_deixar_staging_nem_trava(api, base, tmp_path):
    """O comentário engole `data_limite`; o índice sobre ela quebra o schema e até `PRAGMA encoding` falha."""
    manifest, banco, uploads, _ = base
    arquivo = tmp_path / "malformado.db"
    arquivo.write_bytes(banco)
    conn = sqlite3.connect(arquivo)
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'compromissos'").fetchone()[0]
    atacado = re.sub(r"(ainda não sei quanto)\r?\n", r"\1 ", sql)
    assert atacado != sql
    conn.execute("PRAGMA writable_schema=ON")
    conn.execute("UPDATE sqlite_master SET sql = ? WHERE name = 'compromissos'", (atacado,))
    conn.commit()
    conn.close()
    with pytest.raises(sqlite3.DatabaseError):  # confirma que o ataque realmente quebra o schema
        c = sqlite3.connect(arquivo)
        try:
            c.execute("PRAGMA encoding")
        finally:
            c.close()
    _recusado(api, _montar(manifest, arquivo.read_bytes(), uploads), "corrompido")
    assert not backup_zip._trava.locked()
    assert api.post("/api/compromissos", json={"nome": "IPVA", "forma_pagamento": "pix"}).status_code == 201


def test_vacuum_grava_no_temporario_e_o_disco_dele_tambem_e_conferido(monkeypatch, tmp_path):
    temp = Path(tempfile.gettempdir())
    livres = {backup_zip.db.DATA_DIR: 10_000, temp: 10}
    monkeypatch.setattr(backup_zip, "_livre", lambda pasta: livres[pasta])
    monkeypatch.setattr(backup_zip, "_mesmo_disco", lambda a, b: False)
    backup_zip._exigir_espaco(100, "teste")  # sem temporário, só o disco dos dados conta
    with pytest.raises(backup_zip.ErroBackup) as e:
        backup_zip._exigir_espaco(100, "teste", temporario=100)
    assert e.value.status == 507
    monkeypatch.setattr(backup_zip, "_mesmo_disco", lambda a, b: True)  # mesmo disco: soma
    livres[backup_zip.db.DATA_DIR] = 299
    livres[temp] = 299
    with pytest.raises(backup_zip.ErroBackup):
        backup_zip._exigir_espaco(100, "teste", temporario=100)
    livres[backup_zip.db.DATA_DIR] = 300
    livres[temp] = 300
    backup_zip._exigir_espaco(100, "teste", temporario=100)
