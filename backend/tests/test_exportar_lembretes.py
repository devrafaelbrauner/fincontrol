"""Exportação dos lembretes pessoais abertos: só leitura, 0600, teto de 500, exemplo dourado.

O banco é o de teste do conftest (pasta temporária); nenhum teste aponta para um banco real.
Todo texto é inventado e termina em "de teste".
"""

import json
import os
import re
import sqlite3
import stat
from pathlib import Path

import pytest

from app import db as app_db
from app import exportar_lembretes_pessoais as exp
from app.db import connect

from .conftest import limpar_movimento

OURO = Path(__file__).resolve().parents[2] / "docs" / "contratos" / "lembretes-pessoais-v1.json"
CRIADO = "2026-06-01 09:00:00"


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


def semear(db, *, id, titulo, nota=None, data=None, hora=None, repeticao="nenhuma", dia_ancora=None,
           concluido_em=None):
    db.execute(
        "INSERT INTO lembretes (id, titulo, nota, data, hora, repeticao, dia_ancora, concluido_em, criado_em) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id, titulo, nota, data, hora, repeticao, dia_ancora, concluido_em, CRIADO),
    )
    db.commit()


def tres_de_teste(db):
    semear(db, id=1, titulo="Regar as plantas de teste", nota="Usar a água da chuva de teste")
    semear(db, id=2, titulo="Pagar o boleto de teste", data="2026-06-20", hora="08:30", repeticao="semanal")
    semear(db, id=3, titulo="Lembrete concluído de teste", concluido_em="2026-06-10T10:00:00-03:00")


def rodar(capsys, *args):
    codigo = exp.main(list(args))
    saida = capsys.readouterr()
    return codigo, saida.out, saida.err


def lido(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def modo(caminho):
    return stat.S_IMODE(os.stat(caminho).st_mode)


def test_conteudo_abertos_e_so_a_contagem_dos_concluidos(db, tmp_path, capsys):
    tres_de_teste(db)
    saida = tmp_path / "l.json"

    codigo, out, _ = rodar(capsys, "--saida", str(saida))

    assert codigo == 0
    dados = lido(saida)
    assert dados["formato"] == "fincontrol-lembretes-pessoais" and dados["versao"] == 1
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", dados["gerado_em"])
    assert list(dados) == ["formato", "versao", "gerado_em", "abertos", "concluidos"]
    # Com data primeiro (por data e hora); sem data por último.
    assert [a["id"] for a in dados["abertos"]] == [2, 1]
    for a in dados["abertos"]:
        assert list(a) == ["id", "titulo", "nota", "data", "hora", "repeticao", "dia_ancora", "criado_em"]
    assert dados["concluidos"] == {"quantidade": 1}
    # O concluído não vaza nem por título nem por conteúdo.
    assert "Lembrete concluído de teste" not in saida.read_text(encoding="utf-8")
    # A saída do comando só tem contagens: nenhum título.
    assert "de teste" not in out
    assert "2 lembretes abertos" in out and "1 concluídos" in out


def test_ordem_e_igual_ao_exemplo_dourado(db, tmp_path, capsys):
    tres_de_teste(db)
    saida = tmp_path / "l.json"
    rodar(capsys, "--saida", str(saida))

    gerado = lido(saida)
    ouro = json.loads(OURO.read_text(encoding="utf-8"))
    gerado["gerado_em"] = ouro["gerado_em"] = "<gerado_em>"
    assert gerado == ouro


def test_o_exemplo_dourado_so_tem_dados_inventados():
    ouro = json.loads(OURO.read_text(encoding="utf-8"))
    for item in ouro["abertos"]:
        assert item["titulo"].endswith("de teste")
        assert item["nota"] is None or item["nota"].endswith("de teste")


def test_concluido_com_repeticao_nao_entra_nos_abertos(db, tmp_path, capsys):
    semear(db, id=1, titulo="Semanal concluído de teste", data="2026-06-20", repeticao="semanal",
           concluido_em="2026-06-20T08:00:00-03:00")
    semear(db, id=2, titulo="Semanal aberto de teste", data="2026-06-27", repeticao="semanal")
    saida = tmp_path / "l.json"

    rodar(capsys, "--saida", str(saida))

    dados = lido(saida)
    assert [a["id"] for a in dados["abertos"]] == [2]
    assert dados["concluidos"] == {"quantidade": 1}


def test_arquivo_nasce_0600_mesmo_com_umask_zero(db, tmp_path, capsys):
    tres_de_teste(db)
    saida = tmp_path / "l.json"
    antigo = os.umask(0)
    try:
        rodar(capsys, "--saida", str(saida))
    finally:
        os.umask(antigo)
    assert modo(saida) == 0o600


def test_nao_sobrescreve_sem_forcar_e_com_forcar_continua_0600(db, tmp_path, capsys):
    tres_de_teste(db)
    saida = tmp_path / "l.json"
    saida.write_text("conteúdo anterior de teste")
    saida.chmod(0o644)

    codigo, _, err = rodar(capsys, "--saida", str(saida))
    assert codigo != 0 and "--forcar" in err
    assert saida.read_text() == "conteúdo anterior de teste"

    codigo, _, _ = rodar(capsys, "--saida", str(saida), "--forcar")
    assert codigo == 0
    assert lido(saida)["formato"] == "fincontrol-lembretes-pessoais"
    assert modo(saida) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["l.json"]  # nenhum temporário sobrou


def test_nao_segue_link_simbolico_para_sobrescrever(db, tmp_path, capsys):
    alvo = tmp_path / "alvo-de-teste.txt"
    alvo.write_text("intacto")
    link = tmp_path / "l.json"
    link.symlink_to(alvo)

    codigo, _, _ = rodar(capsys, "--saida", str(link))

    assert codigo != 0
    assert alvo.read_text() == "intacto"


def test_com_forcar_o_link_e_trocado_e_o_alvo_do_link_fica_intacto(db, tmp_path, capsys):
    tres_de_teste(db)
    alvo = tmp_path / "alvo-de-teste.txt"
    alvo.write_text("intacto")
    link = tmp_path / "l.json"
    link.symlink_to(alvo)

    codigo, _, _ = rodar(capsys, "--saida", str(link), "--forcar")

    assert codigo == 0
    assert alvo.read_text() == "intacto"
    assert not link.is_symlink() and modo(link) == 0o600
    assert lido(link)["formato"] == "fincontrol-lembretes-pessoais"


def test_saida_traco_escreve_na_saida_padrao_e_nada_em_arquivo(db, tmp_path, capsys, monkeypatch):
    tres_de_teste(db)
    monkeypatch.chdir(tmp_path)

    codigo, out, err = rodar(capsys, "--saida", "-")

    assert codigo == 0
    assert json.loads(out)["concluidos"] == {"quantidade": 1}
    assert list(tmp_path.iterdir()) == []
    assert "de teste" not in err  # o resumo vai ao stderr e só tem contagens


def test_sem_lembretes_grava_lista_vazia(db, tmp_path, capsys):
    saida = tmp_path / "l.json"
    codigo, _, _ = rodar(capsys, "--saida", str(saida))
    assert codigo == 0
    dados = lido(saida)
    assert dados["abertos"] == [] and dados["concluidos"] == {"quantidade": 0}


def test_campos_ausentes_saem_nulos_sem_inventar_valor(db, tmp_path, capsys):
    semear(db, id=1, titulo="Só o título de teste")
    semear(db, id=2, titulo="Mensal de teste", data="2026-06-30", repeticao="mensal")
    saida = tmp_path / "l.json"

    rodar(capsys, "--saida", str(saida))

    a1, a2 = sorted(lido(saida)["abertos"], key=lambda a: a["id"])
    assert (a1["nota"], a1["data"], a1["hora"], a1["dia_ancora"]) == (None, None, None, None)
    assert a2["hora"] is None and a2["nota"] is None and a2["dia_ancora"] is None


def test_nota_longa_e_texto_com_acento_saem_inteiros(db, tmp_path, capsys):
    nota = ("Nota longa de teste ção. " * 400).strip()
    semear(db, id=1, titulo="Título com ação de teste", nota=nota)
    saida = tmp_path / "l.json"

    rodar(capsys, "--saida", str(saida))

    assert lido(saida)["abertos"][0]["nota"] == nota
    assert "ç" in saida.read_text(encoding="utf-8")  # ensure_ascii=False


def test_exatamente_500_abertos_gravam_e_501_recusam_sem_criar_arquivo(db, tmp_path, capsys):
    db.executemany(
        "INSERT INTO lembretes (id, titulo, criado_em) VALUES (?, 'Item de teste', ?)",
        [(i, CRIADO) for i in range(1, 502)],
    )
    db.commit()
    saida = tmp_path / "l.json"

    codigo, _, err = rodar(capsys, "--saida", str(saida))
    assert codigo != 0 and not saida.exists()
    assert "501" in err and "500" in err and "Nada foi gravado" in err

    db.execute("DELETE FROM lembretes WHERE id = 501")
    db.commit()
    codigo, _, _ = rodar(capsys, "--saida", str(saida))
    assert codigo == 0 and len(lido(saida)["abertos"]) == 500


def estado(db_path):
    """Bytes do banco e do WAL, versão do esquema e tabelas: o que não pode mudar."""
    caminho = Path(db_path)
    wal = Path(f"{caminho}-wal")
    conn = sqlite3.connect(f"{caminho.as_uri()}?mode=ro", uri=True)
    try:
        versao = conn.execute("PRAGMA user_version").fetchone()[0]
        tabelas = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master"))
    finally:
        conn.close()
    return (caminho.read_bytes(), wal.read_bytes() if wal.exists() else None, versao, tabelas,
            sorted(p.name for p in caminho.parent.iterdir() if not p.name.endswith("-shm")))


def test_exportar_nao_altera_o_banco_nem_com_wal_e_servidor_no_ar(db, tmp_path, capsys):
    tres_de_teste(db)  # commitado no WAL, ainda não checkpointado: o servidor está com a conexão aberta
    db.execute("BEGIN IMMEDIATE")  # e uma escrita em andamento, que não pode bloquear a leitura
    db.execute("INSERT INTO lembretes (id, titulo) VALUES (99, 'Não confirmado de teste')")
    antes = estado(app_db.DB_PATH)

    codigo, _, _ = rodar(capsys, "--saida", str(tmp_path / "l.json"))

    assert codigo == 0
    assert estado(app_db.DB_PATH) == antes
    # Viu o que estava confirmado no WAL e não viu o que não estava.
    assert sorted(a["id"] for a in lido(tmp_path / "l.json")["abertos"]) == [1, 2]
    db.rollback()


def test_a_conexao_do_exportador_recusa_toda_escrita(db):
    """A leitura só é segura porque a conexão não escreve: o teste cai se o modo somente leitura sair."""
    conn = exp._abrir_somente_leitura(Path(app_db.DB_PATH))
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO lembretes (id, titulo) VALUES (97, 'Escrita proibida de teste')")
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE intruso_de_teste (a)")
    finally:
        conn.close()


def test_o_comando_nao_chama_inicializar_nem_migrate_nem_connect_do_app(db, tmp_path, capsys, monkeypatch):
    tres_de_teste(db)
    from app import inicializacao

    def proibido(*_a, **_k):
        raise AssertionError("o exportador não pode migrar nem abrir o banco pelo app")

    monkeypatch.setattr(inicializacao, "inicializar", proibido)
    monkeypatch.setattr(app_db, "migrate", proibido)
    monkeypatch.setattr(app_db, "connect", proibido)
    monkeypatch.setattr(exp, "_db", app_db)

    assert exp.main(["--saida", str(tmp_path / "l.json")]) == 0
    capsys.readouterr()


def test_banco_anterior_a_migracao_025_recusa_sem_criar_a_tabela(tmp_path, capsys, monkeypatch):
    velho = tmp_path / "velho.db"
    c = sqlite3.connect(velho)
    c.execute("CREATE TABLE outra (id INTEGER)")
    c.commit()
    c.close()
    antes = velho.read_bytes()
    monkeypatch.setattr(app_db, "DB_PATH", velho)

    codigo, _, err = rodar(capsys, "--saida", str(tmp_path / "l.json"))

    assert codigo != 0 and "migração 025" in err
    assert velho.read_bytes() == antes
    assert not (tmp_path / "l.json").exists()


def test_banco_que_nao_existe_nao_e_criado(tmp_path, capsys, monkeypatch):
    ausente = tmp_path / "nao-existe.db"
    monkeypatch.setattr(app_db, "DB_PATH", ausente)

    codigo, _, err = rodar(capsys, "--saida", str(tmp_path / "l.json"))

    assert codigo != 0 and "Banco não encontrado" in err
    assert not ausente.exists()


def test_caminho_do_banco_com_espaco_e_interrogacao(tmp_path, capsys, monkeypatch):
    pasta = tmp_path / "dados com espaço e ? e #"
    pasta.mkdir()
    caminho = pasta / "fincontrol.db"
    c = sqlite3.connect(caminho)
    c.execute("CREATE TABLE lembretes (id INTEGER PRIMARY KEY, titulo TEXT, nota TEXT, data TEXT, hora TEXT, "
              "repeticao TEXT, dia_ancora INTEGER, criado_em TEXT, concluido_em TEXT)")
    c.execute("INSERT INTO lembretes (id, titulo, repeticao, criado_em) VALUES (1, 'Item de teste', 'nenhuma', 'x')")
    c.commit()
    c.close()
    monkeypatch.setattr(app_db, "DB_PATH", caminho)

    codigo, _, _ = rodar(capsys, "--saida", str(tmp_path / "l.json"))

    assert codigo == 0 and len(lido(tmp_path / "l.json")["abertos"]) == 1


def test_saida_que_e_pasta_recusa_com_mensagem(db, tmp_path, capsys):
    codigo, _, err = rodar(capsys, "--saida", str(tmp_path))
    assert codigo != 0 and "pasta" in err


def test_pela_linha_de_comando_de_verdade(db, tmp_path):
    """`python -m app.exportar_lembretes_pessoais` num processo à parte, com o banco aberto pelo app."""
    import subprocess
    import sys

    tres_de_teste(db)
    saida = tmp_path / "l.json"
    env = {**os.environ, "FINCONTROL_DATA": str(app_db.DB_PATH.parent), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run(
        [sys.executable, "-m", "app.exportar_lembretes_pessoais", "--saida", str(saida)],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True, text=True, timeout=30,
    )

    assert r.returncode == 0, r.stderr
    assert "de teste" not in r.stdout + r.stderr
    assert modo(saida) == 0o600
    assert [a["id"] for a in lido(saida)["abertos"]] == [2, 1]
