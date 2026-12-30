"""FINCONTROL_AVISOS_VENCIMENTO=0: só os avisos de conta fixa e de compromisso param.

Orçamento e resumo do mês seguem (é o que FINCONTROL_AGENDADOR=0 não permitiria), no job
diário, no "Enviar agora" e na prévia. O padrão (variável ausente) não muda nada.
"""

import logging
from datetime import date

import pytest

from app import lembretes
from app.db import connect
from app.routers import push
from app.util import competencia_de, hoje, somar_meses

from .conftest import limpar_movimento

HOJE = date(2026, 8, 15)  # longe do dia 1: o resumo do mês fica fora do caminho


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('x', 'y', 'z')")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def sem_variavel(monkeypatch):
    monkeypatch.delenv("FINCONTROL_AVISOS_VENCIMENTO", raising=False)
    monkeypatch.delenv("FINCONTROL_AGENDADOR", raising=False)


@pytest.fixture
def enviados(monkeypatch):
    capturados = []

    def falso_enviar(_db, titulo, corpo, url="/"):
        capturados.append({"titulo": titulo, "corpo": corpo, "url": url})
        return 1

    monkeypatch.setattr(push, "enviar", falso_enviar)
    return capturados


def conta_fixa(db, dia, nome="Conta de teste"):
    db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, lembrete_dias_antes) "
        "VALUES (?, ?, 10000, 3)", (nome, dia))
    db.commit()


def compromisso(db, data_limite, nome="Compromisso de teste"):
    db.execute(
        "INSERT INTO compromissos (nome, valor_total_cents, data_limite, lembrete_dias_antes) "
        "VALUES (?, 50000, ?, 3)", (nome, data_limite))
    db.commit()


def categoria(db):
    # categorias não entram em limpar_movimento: reaproveita a de outro teste.
    db.execute("INSERT OR IGNORE INTO categorias (nome, tipo) VALUES ('Mercado de teste', 'variavel')")
    return db.execute("SELECT id FROM categorias WHERE nome = 'Mercado de teste' AND tipo = 'variavel'").fetchone()["id"]


def orcamento_estourado(db):
    cat = categoria(db)
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50000)", (cat,))
    db.execute("INSERT INTO lancamentos_variaveis (descricao, categoria_id, valor_cents, data) "
               "VALUES ('g', ?, 60000, ?)", (cat, f"{competencia_de(HOJE)}-10"))
    db.commit()


def titulos(enviados):
    return [e["titulo"] for e in enviados]


def chaves(db):
    return {r["chave"] for r in db.execute("SELECT chave FROM lembretes_enviados")}


def test_padrao_avisa_conta_e_compromisso_como_antes(db, enviados):
    conta_fixa(db, HOJE.day)
    compromisso(db, HOJE.isoformat())

    lembretes.enviar_lembretes(db, HOJE)

    assert "Vence hoje" in titulos(enviados)
    assert any("Compromisso" in t for t in titulos(enviados))


def test_com_zero_nada_de_conta_nem_compromisso_nem_com_forcar(db, enviados, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    conta_fixa(db, HOJE.day)
    compromisso(db, HOJE.isoformat())

    assert lembretes.enviar_lembretes(db, HOJE)["notificacoes"] == []
    assert lembretes.enviar_lembretes(db, HOJE, forcar=True)["notificacoes"] == []
    assert enviados == []
    # E não queimou nenhuma chave: religar depois ainda avisa o que está pendente.
    assert chaves(db) == set()


def test_orcamento_e_resumo_continuam_com_a_variavel_em_zero(db, enviados, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    conta_fixa(db, 1)
    compromisso(db, "2026-08-01")
    orcamento_estourado(db)
    db.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES ('Salário de teste', 800000, '2026-07-05')")
    db.commit()

    lembretes.enviar_lembretes(db, date(2026, 8, 15))
    assert titulos(enviados) == ["Orçamento estourado"]

    # Dia 1, com movimento no mês anterior: o resumo ainda sai (sem IA configurada).
    del enviados[:]
    lembretes.enviar_lembretes(db, date(2026, 8, 1))
    assert any(t.startswith("Resumo") for t in titulos(enviados))
    assert not any(t == "Vence hoje" or "Compromisso" in t for t in titulos(enviados))


@pytest.mark.parametrize("valor", ["1", "", "sim", "00", " 0", "false"])
def test_so_o_texto_exato_zero_desliga(db, enviados, monkeypatch, valor):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", valor)
    conta_fixa(db, HOJE.day)

    lembretes.enviar_lembretes(db, HOJE)

    assert "Vence hoje" in titulos(enviados)


def test_com_zero_e_sem_aparelho_nenhuma_chave_e_gravada(db, enviados, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    db.execute("DELETE FROM push_subscriptions")
    conta_fixa(db, HOJE.day)
    orcamento_estourado(db)

    r = lembretes.enviar_lembretes(db, HOJE)

    assert r["notificacoes"] == [] and r["motivo"] == "nenhum aparelho inscrito"
    assert chaves(db) == set()
    assert enviados == []


def test_o_log_diz_que_os_avisos_estao_desligados_sem_dado_do_dono(db, enviados, monkeypatch, caplog):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    conta_fixa(db, HOJE.day, nome="Nome privado de teste")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        lembretes.enviar_lembretes(db, HOJE)

    achados = [r.getMessage() for r in caplog.records if "avisos_vencimento_desligados" in r.getMessage()]
    assert len(achados) == 1
    assert "Nome privado" not in achados[0]


def test_previa_com_zero_nao_traz_conta_nem_compromisso_e_diz_que_esta_desligada(
        autenticado, db, monkeypatch):
    monkeypatch.setattr(push, "VAPID_PUBLIC", "pub-de-teste")
    monkeypatch.setattr(push, "vapid_privada", lambda: "priv-de-teste")
    h = hoje()
    conta_fixa(db, h.day)
    compromisso(db, h.isoformat())
    com = autenticado.get("/api/push/lembretes").json()
    assert com["avisos_vencimento_ativos"] is True
    assert com["variavel_avisos_vencimento_ligada"] is True
    assert com["pendencias"] and any(n["titulo"] == "Vence hoje" for n in com["notificacoes"])

    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    sem = autenticado.get("/api/push/lembretes").json()

    assert sem["avisos_vencimento_ativos"] is False
    assert sem["variavel_avisos_vencimento_ligada"] is False
    assert sem["pendencias"] == []
    assert not any(n["titulo"] == "Vence hoje" or "Compromisso" in n["titulo"] for n in sem["notificacoes"])


def test_previa_com_zero_ainda_mostra_orcamento_e_resumo(autenticado, db, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    h = hoje()
    cat = categoria(db)
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50000)", (cat,))
    db.execute("INSERT INTO lancamentos_variaveis (descricao, categoria_id, valor_cents, data) "
               "VALUES ('g', ?, 60000, ?)", (cat, f"{competencia_de(h)}-01"))
    if h.day <= lembretes.DIA_LIMITE_RESUMO:
        db.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES ('Salário de teste', 800000, ?)",
                   (f"{somar_meses(competencia_de(h), -1)}-05",))
    db.commit()

    notif = autenticado.get("/api/push/lembretes").json()["notificacoes"]

    assert any(n["titulo"] == "Orçamento estourado" for n in notif)
    if h.day <= lembretes.DIA_LIMITE_RESUMO:
        assert any(n["titulo"].startswith("Resumo") for n in notif)


def test_enviar_agora_do_config_respeita_a_variavel(autenticado, db, enviados, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    conta_fixa(db, hoje().day)

    r = autenticado.post("/api/push/lembretes?forcar=1")

    assert r.status_code == 200
    assert not any(t == "Vence hoje" for t in titulos(enviados))
