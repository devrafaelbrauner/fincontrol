"""Vencimentos da integração nos limites da janela, e o id estável da conta fixa.

`dias` e `atraso_dias` são fechados nas duas pontas (o dia do limite entra, um a mais não);
`dias=31` e `atraso_dias=60` são os tetos, e um a mais é 422 (a mesma regra de `/api/vencimentos`).
Ler nunca escreve: o lançamento do mês só nasce quando o app o gera, e o id não muda quando isso
acontece. Dados inventados; relógio fixado em 2026-06-15.
"""

from datetime import date

import pytest

from app import token_integracao
from app.db import connect

from .conftest import limpar_movimento

HOJE = date(2026, 6, 15)
VENC = "/api/integracao/v1/vencimentos"


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr("app.routers.integracao.hoje", lambda: HOJE)


@pytest.fixture
def tok(db):
    token = token_integracao.criar(db, "Leitor de teste", ["leitura"])
    db.commit()
    return token


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def cria_compromisso(db, nome, limite, total=90000, pago=0):
    cid = db.execute(
        "INSERT INTO compromissos (nome, credor, valor_total_cents, data_limite) VALUES (?, 'Governo de teste', ?, ?)",
        (nome, total, limite),
    ).lastrowid
    if pago:
        db.execute(
            "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id) VALUES (?, ?, '2026-06-01', ?)",
            (nome, pago, cid),
        )
    db.commit()
    return cid


def ids(cliente, tok, consulta=""):
    r = cliente.get(f"{VENC}{consulta}", headers=bearer(tok))
    assert r.status_code == 200, r.text
    return {i["id"] for i in r.json()["itens"]}


def test_atraso_dias_deixa_de_fora_o_item_vencido_ha_31_dias_e_o_60_inclui(db, cliente, tok):
    antigo = cria_compromisso(db, "Vencido ha 31 de teste", "2026-05-15")  # 31 dias antes de 15/06
    limite = cria_compromisso(db, "Vencido ha 30 de teste", "2026-05-16")

    assert ids(cliente, tok, "?atraso_dias=30") == {f"compromisso:{limite}"}
    assert ids(cliente, tok, "?atraso_dias=31") == {f"compromisso:{limite}", f"compromisso:{antigo}"}
    assert ids(cliente, tok, "?atraso_dias=60") == {f"compromisso:{limite}", f"compromisso:{antigo}"}
    assert ids(cliente, tok) == {f"compromisso:{limite}"}  # o padrão é 30


def test_dias_31_inclui_hoje_mais_31_e_32_e_422(db, cliente, tok):
    hoje = cria_compromisso(db, "Hoje de teste", "2026-06-15")
    limite = cria_compromisso(db, "Daqui a 31 de teste", "2026-07-16")  # hoje + 31
    cria_compromisso(db, "Daqui a 32 de teste", "2026-07-17")

    assert ids(cliente, tok, "?dias=31") == {f"compromisso:{hoje}", f"compromisso:{limite}"}
    assert ids(cliente, tok, "?dias=30") == {f"compromisso:{hoje}"}
    assert ids(cliente, tok, "?dias=0") == {f"compromisso:{hoje}"}
    assert cliente.get(f"{VENC}?dias=32", headers=bearer(tok)).status_code == 422
    assert cliente.get(f"{VENC}?atraso_dias=61", headers=bearer(tok)).status_code == 422
    assert cliente.get(f"{VENC}?dias=-1", headers=bearer(tok)).status_code == 422
    assert cliente.get(f"{VENC}?atraso_dias=-1", headers=bearer(tok)).status_code == 422


def test_conta_fixa_respeita_os_mesmos_limites(db, cliente, tok):
    for nome, dia, comp in (("Dentro-atraso de teste", 16, "2026-05"), ("Fora-atraso de teste", 15, "2026-05")):
        conta = db.execute(
            "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em)"
            " VALUES (?, ?, 5000, '2025-01-01 12:00:00')", (nome, dia),
        ).lastrowid
        db.execute("INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents) VALUES (?, ?, 5000)",
                   (conta, comp))
    db.commit()

    nomes = {i["nome"] for i in cliente.get(f"{VENC}?atraso_dias=30&dias=0", headers=bearer(tok)).json()["itens"]
             if i["vencimento"].startswith("2026-05")}
    assert nomes == {"Dentro-atraso de teste"}
    nomes = {i["nome"] for i in cliente.get(f"{VENC}?atraso_dias=31&dias=0", headers=bearer(tok)).json()["itens"]
             if i["vencimento"].startswith("2026-05")}
    assert nomes == {"Dentro-atraso de teste", "Fora-atraso de teste"}


def test_compromisso_sem_valor_tem_valor_nulo_e_parcial_mostra_o_que_falta(db, cliente, tok):
    sem = cria_compromisso(db, "Sem valor de teste", "2026-06-20", total=None)
    parcial = cria_compromisso(db, "Parcial de teste", "2026-06-21", total=90000, pago=30000)
    intacto = cria_compromisso(db, "Intacto de teste", "2026-06-22", total=90000)

    itens = {i["id"]: i for i in cliente.get(VENC, headers=bearer(tok)).json()["itens"]}

    assert (itens[f"compromisso:{sem}"]["valor_cents"], itens[f"compromisso:{sem}"]["valor_total_cents"],
            itens[f"compromisso:{sem}"]["parcial"]) == (None, None, False)
    assert (itens[f"compromisso:{parcial}"]["valor_cents"], itens[f"compromisso:{parcial}"]["parcial"]) == (60000, True)
    assert (itens[f"compromisso:{intacto}"]["valor_cents"], itens[f"compromisso:{intacto}"]["parcial"]) == (90000, False)


def test_quitado_ou_arquivado_nao_aparece(db, cliente, tok):
    cria_compromisso(db, "Quitado de teste", "2026-06-20", total=90000, pago=90000)
    arquivado = cria_compromisso(db, "Arquivado de teste", "2026-06-21")
    db.execute("UPDATE compromissos SET ativo = 0 WHERE id = ?", (arquivado,))
    db.commit()

    assert ids(cliente, tok) == set()


def test_o_id_da_conta_fixa_e_o_mesmo_antes_e_depois_de_o_app_gerar_o_mes(db, autenticado, tok):
    conta = db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em)"
        " VALUES ('Aluguel de teste', 20, 120000, '2025-01-01 12:00:00')"
    ).lastrowid
    db.commit()
    esperado = f"fixa:{conta}:2026-06"

    antes = autenticado.get(VENC, headers=bearer(tok)).json()["itens"]
    assert [i["id"] for i in antes] == [esperado]
    assert db.execute("SELECT COUNT(*) FROM lancamentos_fixos").fetchone()[0] == 0  # ler não gera nada

    # O app gera os lançamentos do mês quando o dono abre a tela de contas.
    r = autenticado.get("/api/contas-fixas/lancamentos/2026-06")
    assert r.status_code == 200 and db.execute("SELECT COUNT(*) FROM lancamentos_fixos").fetchone()[0] == 1

    depois = autenticado.get(VENC, headers=bearer(tok)).json()["itens"]
    assert [i["id"] for i in depois] == [esperado]
    assert depois == antes  # o mesmo item, no mesmo valor
    assert db.execute("SELECT COUNT(*) FROM lancamentos_fixos").fetchone()[0] == 1  # e ler de novo não duplica


def test_ler_nunca_escreve_movimento(db, cliente, tok):
    cria_compromisso(db, "IPVA de teste", "2026-06-20", pago=1000)
    db.execute("INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em)"
               " VALUES ('Aluguel de teste', 20, 5000, '2025-01-01 12:00:00')")
    db.commit()
    def fotografia():
        # Linhas e versões do movimento do dono (a leitura só atualiza `ultimo_uso_em` do token).
        return {t: tuple(db.execute(f"SELECT COUNT(*), COALESCE(SUM(versao), 0) FROM {t}").fetchone())
                for t in ("lancamentos_fixos", "lancamentos_variaveis", "compromissos", "contas_fixas")} | {
            "integracao_operacoes": db.execute("SELECT COUNT(*) FROM integracao_operacoes").fetchone()[0]}

    antes = fotografia()

    for consulta in ("", "?dias=31&atraso_dias=60", "?dias=0&atraso_dias=0"):
        assert cliente.get(f"{VENC}{consulta}", headers=bearer(tok)).status_code == 200

    assert fotografia() == antes
