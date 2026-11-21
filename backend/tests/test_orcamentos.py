"""Orçamentos por categoria: CRUD, gasto do mês e os dois níveis de push
(chegando no limite aos 80%, estouro aos 100%)."""

from datetime import date

import pytest

from app import lembretes
from app.db import connect
from app.routers import push

from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('x', 'y', 'z')")
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def enviados(monkeypatch):
    capturados = []

    def falso_enviar(_db, titulo, corpo, url="/"):
        capturados.append({"titulo": titulo, "corpo": corpo, "url": url})
        return 1

    monkeypatch.setattr(push, "enviar", falso_enviar)
    return capturados


def cat(db, nome, tipo="variavel"):
    cur = db.execute("INSERT INTO categorias (nome, tipo) VALUES (?, ?)", (nome, tipo))
    db.commit()
    return cur.lastrowid


def gasto(db, categoria_id, cents, data="2026-08-10"):
    db.execute(
        "INSERT INTO lancamentos_variaveis (descricao, categoria_id, valor_cents, data) VALUES ('g', ?, ?, ?)",
        (categoria_id, cents, data),
    )
    db.commit()


HOJE = date(2026, 8, 15)  # longe do dia 1 (resumo mensal fora do caminho)


def test_definir_listar_e_remover(db, autenticado):
    mercado = cat(db, "Mercado orc")
    assert autenticado.put(f"/api/orcamentos/{mercado}", json={"limite_cents": 80_000}).status_code == 200
    gasto(db, mercado, 25_000)
    gasto(db, mercado, 10_000)
    gasto(db, mercado, 99_000, data="2026-07-05")  # outro mês não conta

    lista = autenticado.get("/api/orcamentos", params={"competencia": "2026-08"}).json()
    assert len(lista) == 1
    assert lista[0]["limite_cents"] == 80_000
    assert lista[0]["gasto_cents"] == 35_000

    # Upsert atualiza em vez de duplicar:
    autenticado.put(f"/api/orcamentos/{mercado}", json={"limite_cents": 90_000})
    lista = autenticado.get("/api/orcamentos", params={"competencia": "2026-08"}).json()
    assert [o["limite_cents"] for o in lista] == [90_000]

    assert autenticado.delete(f"/api/orcamentos/{mercado}").status_code == 200
    assert autenticado.get("/api/orcamentos").json() == []
    assert autenticado.delete(f"/api/orcamentos/{mercado}").status_code == 404


def test_validacoes(db, autenticado):
    fixa = cat(db, "Moradia orc", tipo="fixa")
    assert autenticado.put(f"/api/orcamentos/{fixa}", json={"limite_cents": 1000}).status_code == 400
    assert autenticado.put("/api/orcamentos/99999", json={"limite_cents": 1000}).status_code == 404
    v = cat(db, "Lazer orc")
    assert autenticado.put(f"/api/orcamentos/{v}", json={"limite_cents": 0}).status_code == 422
    assert autenticado.get("/api/orcamentos", params={"competencia": "2026-13"}).status_code == 400


def test_estouro_gera_push_uma_unica_vez(db, enviados):
    mercado = cat(db, "Mercado push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50_000)", (mercado,))
    db.commit()
    gasto(db, mercado, 60_000)

    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1
    assert enviados[0]["titulo"] == "Orçamento estourado"
    assert "Mercado push" in enviados[0]["corpo"]

    # Rodar de novo (restart, segundo gasto no mesmo mês): nada repete.
    gasto(db, mercado, 10_000)
    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1


def test_gasto_exatamente_no_limite_nao_diz_estourado(db, enviados):
    """Bater na régua notifica (o limite acabou), mas com o texto certo: o corpo
    diz "R$ 500,00 de R$ 500,00", que sob "estourado" soaria como erro de conta."""
    mercado = cat(db, "Régua push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50_000)", (mercado,))
    db.commit()
    gasto(db, mercado, 50_000)

    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1
    assert enviados[0]["titulo"] == "Orçamento no limite"
    assert "R$ 500,00 de R$ 500,00" in enviados[0]["corpo"]


def test_abaixo_do_aviso_nao_notifica_e_mes_novo_reavisa(db, enviados):
    lazer = cat(db, "Lazer push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 30_000)", (lazer,))
    db.commit()
    gasto(db, lazer, 20_000)  # 66% — abaixo do PCT_AVISO

    lembretes.enviar_lembretes(db, HOJE)
    assert enviados == []

    # No mês seguinte o contador zera e um novo estouro avisa de novo:
    gasto(db, lazer, 40_000, data="2026-09-03")
    lembretes.enviar_lembretes(db, date(2026, 9, 15))
    assert len(enviados) == 1


def test_estouro_da_virada_e_pego_no_comeco_do_mes_seguinte(db, enviados):
    # Gasto na noite do dia 31 (depois do job) ou lançado retroativamente:
    # o job do dia 1–5 ainda olha o mês anterior, com o mês no corpo do aviso.
    m = cat(db, "Virada push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 30_000)", (m,))
    db.commit()
    gasto(db, m, 40_000, data="2026-08-31")

    lembretes.enviar_lembretes(db, date(2026, 9, 2))

    # No dia 2 o job também manda o resumo mensal — aqui interessa só o orçamento:
    de_orcamento = [e for e in enviados if "Orçamento" in e["titulo"]]
    assert len(de_orcamento) == 1
    assert "Virada push" in de_orcamento[0]["corpo"]
    assert "(agosto)" in de_orcamento[0]["corpo"]

    # Depois da janela (dia 6+), o mês anterior não é mais consultado:
    db.execute("DELETE FROM lembretes_enviados")
    db.commit()
    gasto(db, m, 5_000, data="2026-08-01")
    lembretes.enviar_lembretes(db, date(2026, 9, 10))
    assert len([e for e in enviados if "Orçamento" in e["titulo"]]) == 1  # nada novo


def test_previa_inclui_orcamentos_estourados(db, autenticado):
    from app.util import hoje

    m = cat(db, "Prévia push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 10_000)", (m,))
    db.commit()
    gasto(db, m, 15_000, data=hoje().isoformat())

    r = autenticado.get("/api/push/lembretes")
    notifs = r.json()["notificacoes"]

    assert any("Prévia push" in n["corpo"] for n in notifs), notifs
    # Prévia não marca como enviado:
    assert autenticado.get("/api/push/lembretes").json()["notificacoes"] == notifs


def test_dois_estouros_viram_um_push_so(db, enviados):
    a = cat(db, "A push")
    b = cat(db, "B push")
    db.executemany("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 10_000)", [(a,), (b,)])
    db.commit()
    gasto(db, a, 12_000)
    gasto(db, b, 15_000)

    lembretes.enviar_lembretes(db, HOJE)

    assert len(enviados) == 1
    assert enviados[0]["titulo"] == "2 orçamentos estourados"
    assert "A push" in enviados[0]["corpo"] and "B push" in enviados[0]["corpo"]


# ---------- aviso em 80% ----------
#
# Dashboard e Análises já pintam a barra de âmbar em `pct >= 80`, mas o push só
# existia nos 100% — tarde demais para "mudar comportamento", que é o que a
# migration 009 diz que orçamento existe para fazer.


def test_aviso_aos_80_por_cento(db, enviados):
    m = cat(db, "Aviso push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 100_000)", (m,))
    db.commit()
    gasto(db, m, 80_000)

    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 1
    assert enviados[0]["titulo"] == "Orçamento chegando no limite"
    assert "R$ 800,00 de R$ 1.000,00" in enviados[0]["corpo"]


def test_aviso_e_depois_estouro_sao_dois_pushes_distintos(db, enviados):
    """Os dois níveis têm chave de dedup própria: passar dos 80% e depois
    estourar no mesmo mês avisa duas vezes — é o ponto de ter dois níveis."""
    m = cat(db, "Escalada push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 100_000)", (m,))
    db.commit()

    gasto(db, m, 85_000)
    lembretes.enviar_lembretes(db, HOJE)
    assert [e["titulo"] for e in enviados] == ["Orçamento chegando no limite"]

    gasto(db, m, 30_000)
    lembretes.enviar_lembretes(db, HOJE)
    assert [e["titulo"] for e in enviados] == ["Orçamento chegando no limite", "Orçamento estourado"]

    # E nada se repete numa terceira rodada.
    lembretes.enviar_lembretes(db, HOJE)
    assert len(enviados) == 2


def test_estouro_direto_nao_manda_o_aviso_junto(db, enviados):
    """Quem estoura de uma vez recebe só o push de estouro — o de 80% seria ruído."""
    m = cat(db, "Direto push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 10_000)", (m,))
    db.commit()
    gasto(db, m, 50_000)

    lembretes.enviar_lembretes(db, HOJE)
    assert [e["titulo"] for e in enviados] == ["Orçamento estourado"]


def test_niveis_diferentes_viram_notificacoes_separadas(db, enviados):
    a, b = cat(db, "A perto"), cat(db, "B passou")
    db.executemany("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 10_000)", [(a,), (b,)])
    db.commit()
    gasto(db, a, 9_000)   # 90% — aviso
    gasto(db, b, 12_000)  # 120% — estouro

    lembretes.enviar_lembretes(db, HOJE)

    # Estouro primeiro: é o que precisa ser lido antes.
    assert [e["titulo"] for e in enviados] == ["Orçamento estourado", "Orçamento chegando no limite"]
    assert "B passou" in enviados[0]["corpo"] and "A perto" not in enviados[0]["corpo"]
    assert "A perto" in enviados[1]["corpo"] and "B passou" not in enviados[1]["corpo"]


# ---------- parcela futura ----------


def test_push_ignora_parcela_que_ainda_nao_venceu(db, enviados, autenticado):
    """Compra em N× é gravada com a data do mês de cada parcela. A do mês
    corrente que vence DEPOIS de hoje não pode disparar "estourado" — o dinheiro
    ainda não saiu. Na barra da tela ela conta, que é outra pergunta."""
    m = cat(db, "Parcela push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50_000)", (m,))
    db.commit()
    gasto(db, m, 20_000, data="2026-08-10")  # já saiu (HOJE é 15/08)
    gasto(db, m, 40_000, data="2026-08-25")  # parcela que vence depois de hoje

    lembretes.enviar_lembretes(db, HOJE)
    assert enviados == []  # 20k de 50k realizados: nem o aviso de 80%

    # A listagem, ao contrário, conta o mês inteiro — comprometimento é 60k/50k:
    lista = autenticado.get("/api/orcamentos", params={"competencia": "2026-08"}).json()
    assert [o["gasto_cents"] for o in lista if o["categoria_id"] == m] == [60_000]


def test_push_dispara_quando_a_parcela_vence(db, enviados):
    m = cat(db, "Vence push")
    db.execute("INSERT INTO orcamentos (categoria_id, limite_cents) VALUES (?, 50_000)", (m,))
    db.commit()
    gasto(db, m, 60_000, data="2026-08-25")

    lembretes.enviar_lembretes(db, HOJE)  # 15/08 — ainda não
    assert enviados == []

    lembretes.enviar_lembretes(db, date(2026, 8, 25))
    assert [e["titulo"] for e in enviados] == ["Orçamento estourado"]


# ---------- rollover ----------
#
# Herdar sobra (migration 020): para categoria com rollover=1, o mês corrente
# ganha a sobra de cada mês ANTERIOR em que o orçamento já existia. Como o
# banco guarda UM limite válido todo mês (sem grade por mês), o que delimita
# "meses com orçamento" é o `criado_em` da linha — e o limite usado na conta
# é o atual, não o que vigorava lá atrás (decisão documentada em
# `sobras_acumuladas`).

def orcamento(db, categoria_id, limite, *, rollover=1, criado_em="2026-06-01 09:00:00"):
    """Insere direto para controlar `criado_em` — pelo PUT seria 'agora'."""
    db.execute(
        "INSERT INTO orcamentos (categoria_id, limite_cents, rollover, criado_em) VALUES (?, ?, ?, ?)",
        (categoria_id, limite, rollover, criado_em),
    )
    db.commit()


def item(autenticado, categoria_id, competencia):
    lista = autenticado.get("/api/orcamentos", params={"competencia": competencia}).json()
    (o,) = [x for x in lista if x["categoria_id"] == categoria_id]
    return o


def test_rollover_soma_a_sobra_dos_meses_anteriores(db, autenticado):
    """2 meses de história: junho sobrou 20k, julho sobrou 40k → 60k herdados.

    Agosto (a competência pedida) tem gasto próprio e ele NÃO entra na sobra:
    rollover olha só para trás; o mês corrente é o `gasto_cents` de sempre.
    """
    m = cat(db, "Mercado rol")
    orcamento(db, m, 50_000, criado_em="2026-06-01 09:00:00")
    gasto(db, m, 30_000, data="2026-06-10")
    gasto(db, m, 10_000, data="2026-07-20")
    gasto(db, m, 15_000, data="2026-08-05")

    o = item(autenticado, m, "2026-08")
    assert o["rollover"] == 1
    assert o["sobra_anterior_cents"] == 60_000
    assert o["limite_cents"] == 50_000
    assert o["disponivel_cents"] == 110_000
    assert o["gasto_cents"] == 15_000


def test_rollover_mes_antes_do_orcamento_nao_conta(db, autenticado):
    """Abril teve gasto de 40k SEM orçamento cadastrado: some da conta.

    O orçamento nasce em maio — e o mês do `criado_em` já conta, com gasto
    zero: sobra de maio é o limite inteiro. Na competência de criação a
    sobra ainda é zero (não há mês anterior orçado).
    """
    m = cat(db, "Lazer rol")
    orcamento(db, m, 50_000, criado_em="2026-05-10 08:00:00")
    gasto(db, m, 40_000, data="2026-04-15")  # antes de existir limite

    assert item(autenticado, m, "2026-05")["sobra_anterior_cents"] == 0
    o = item(autenticado, m, "2026-06")
    assert o["sobra_anterior_cents"] == 50_000  # maio inteiro, gasto zero
    assert o["disponivel_cents"] == 100_000


def test_rollover_carrega_sobra_negativa_e_disponivel_pode_ser_negativo(db, autenticado):
    """Estouro de junho (70k além do limite) vira buraco em julho.

    Disponível negativo é o comportamento do Actual, e é de propósito:
    clampar em zero esconderia exatamente o número que precisa ser visto.
    """
    m = cat(db, "Cartão rol")
    orcamento(db, m, 50_000, criado_em="2026-06-01 09:00:00")
    gasto(db, m, 120_000, data="2026-06-30")

    o = item(autenticado, m, "2026-07")
    assert o["sobra_anterior_cents"] == -70_000
    assert o["disponivel_cents"] == -20_000


def test_categoria_sem_rollover_e_imune_a_sobras(db, autenticado):
    """rollover=0: sobra 0 e disponível = limite, por pior que foi o mês anterior."""
    com_rol, sem_rol = cat(db, "Com rol"), cat(db, "Sem rol")
    orcamento(db, com_rol, 50_000, rollover=1)
    orcamento(db, sem_rol, 50_000, rollover=0)
    gasto(db, com_rol, 80_000, data="2026-06-15")
    gasto(db, sem_rol, 80_000, data="2026-06-15")

    a, b = item(autenticado, com_rol, "2026-07"), item(autenticado, sem_rol, "2026-07")
    assert (a["sobra_anterior_cents"], a["disponivel_cents"]) == (-30_000, 20_000)
    assert (b["rollover"], b["sobra_anterior_cents"], b["disponivel_cents"]) == (0, 0, 50_000)


def test_get_continua_com_os_campos_antigos(db, autenticado):
    """Retrocompatibilidade: campos novos, nada removido — cliente velho lê o de sempre."""
    m = cat(db, "Mercado compat")
    orcamento(db, m, 50_000, rollover=1)
    gasto(db, m, 10_000, data="2026-08-03")  # dentro da competência pedida

    o = item(autenticado, m, "2026-08")
    assert {"categoria_id", "nome", "cor", "limite_cents", "gasto_cents", "versao"} <= set(o)
    assert {"rollover", "sobra_anterior_cents", "disponivel_cents"} <= set(o)
    assert o["gasto_cents"] == 10_000  # contagem de gasto não mudou


def test_put_de_rollover_liga_desliga_e_omitido_preserva(db, autenticado):
    m = cat(db, "Mercado put rol")
    assert autenticado.put(f"/api/orcamentos/{m}", json={"limite_cents": 50_000, "rollover": True}).status_code == 200
    assert item(autenticado, m, "2026-08")["rollover"] == 1

    # PUT antigo (sem o campo) mexe só no limite e não desliga a herança:
    autenticado.put(f"/api/orcamentos/{m}", json={"limite_cents": 60_000})
    o = item(autenticado, m, "2026-08")
    assert (o["rollover"], o["limite_cents"], o["disponivel_cents"]) == (1, 60_000, 60_000)

    autenticado.put(f"/api/orcamentos/{m}", json={"limite_cents": 60_000, "rollover": False})
    assert item(autenticado, m, "2026-08")["rollover"] == 0
