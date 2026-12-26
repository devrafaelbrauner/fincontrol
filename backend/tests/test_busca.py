"""Busca global: filtros combinados sobre variáveis, entradas e fixas."""

import pytest

from app.db import connect
from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    # Massa mínima nas três fontes:
    conn.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data) VALUES ('Mercado Pão de Açúcar', 25_000, '2026-07-10')")
    conn.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data) VALUES ('Farmácia', 8_000, '2026-08-01')")
    conn.execute("INSERT INTO entradas (descricao, valor_cents, data) VALUES ('Salário mercado de trabalho', 900_000, '2026-08-05')")
    cur = conn.execute("INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents) VALUES ('Supermercado assinatura', 20, 15_000)")
    conn.execute("INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents) VALUES (?, '2026-08', 15_000)", (cur.lastrowid,))
    conn.commit()
    yield conn
    conn.close()


def buscar(autenticado, **params):
    r = autenticado.get("/api/busca", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_texto_encontra_nas_tres_fontes(db, autenticado):
    itens = buscar(autenticado, q="mercado")["itens"]

    tipos = {i["tipo"] for i in itens}
    assert tipos == {"variavel", "entrada", "fixa"}
    fixa = next(i for i in itens if i["tipo"] == "fixa")
    assert fixa["data"] == "2026-08-20"  # vencimento calculado da competência
    assert fixa["pago"] is False


def test_texto_e_case_insensitive_e_literal(db, autenticado):
    assert len(buscar(autenticado, q="MERCADO")["itens"]) == 3
    # Curingas do usuário não são curingas de LIKE:
    assert buscar(autenticado, q="merc%do")["itens"] == []
    assert buscar(autenticado, q="_ercado")["itens"] == []


def test_periodo_corta_pelo_vencimento_da_fixa(db, autenticado):
    # A fixa de agosto vence dia 20; um período que termina dia 15 não a inclui,
    # mesmo a competência (2026-08) estando dentro do intervalo.
    itens = buscar(autenticado, q="mercado", de="2026-08-01", ate="2026-08-15")["itens"]
    assert [i["tipo"] for i in itens] == ["entrada"]

    itens = buscar(autenticado, q="mercado", de="2026-08-16")["itens"]
    assert [i["tipo"] for i in itens] == ["fixa"]


def test_faixa_de_valor(db, autenticado):
    itens = buscar(autenticado, valor_min=10_000, valor_max=30_000)["itens"]
    assert sorted(i["descricao"] for i in itens) == ["Mercado Pão de Açúcar", "Supermercado assinatura"]


def test_periodo_sozinho_e_ordenacao(db, autenticado):
    itens = buscar(autenticado, de="2026-08-01", ate="2026-08-31")["itens"]
    assert [i["data"] for i in itens] == ["2026-08-20", "2026-08-05", "2026-08-01"]  # desc


def test_sem_criterio_nenhum_e_400(db, autenticado):
    assert autenticado.get("/api/busca").status_code == 400
    assert autenticado.get("/api/busca", params={"q": "   "}).status_code == 400


def test_datas_malformadas_sao_400(db, autenticado):
    assert autenticado.get("/api/busca", params={"de": "2026-99-99"}).status_code == 400
    assert autenticado.get("/api/busca", params={"q": "x", "ate": "ontem"}).status_code == 400


def test_limite_das_fixas_corta_depois_do_filtro_de_data(db, autenticado):
    # Regressão: 10 contas × 8 competências (80 linhas), todas vencendo dia 20.
    # Um período que exclui agosto (ate dia 15) casa 70 linhas — se o corte por
    # dia acontecer DEPOIS do LIMIT, as linhas de agosto (recentes, todas fora
    # do período) consomem o teto e meses antigos válidos somem em silêncio.
    for n in range(10):
        cur = db.execute(
            "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents) VALUES (?, 20, 1000)",
            (f"fixa lote {n}",),
        )
        db.executemany(
            "INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents) VALUES (?, ?, 1000)",
            [(cur.lastrowid, f"2026-{m:02d}") for m in range(1, 9)],
        )
    db.commit()

    r = buscar(autenticado, q="fixa lote", de="2026-01-01", ate="2026-08-15")

    assert len(r["itens"]) == 50
    assert r["truncado"] is True
    datas = [i["data"] for i in r["itens"]]
    assert "2026-08-20" not in datas          # agosto está fora do período
    assert datas[0] == "2026-07-20"           # os mais recentes DENTRO do período vêm primeiro
    assert all(d <= "2026-08-15" for d in datas)


def test_truncamento_no_limite(db, autenticado):
    db.executemany(
        "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data) VALUES (?, 100, '2026-06-01')",
        [(f"lote {n}",) for n in range(60)],
    )
    db.commit()

    r = buscar(autenticado, q="lote")
    assert len(r["itens"]) == 50
    assert r["truncado"] is True


# ---------- acento e caixa ----------
#
# O LIKE do SQLite só dobra caixa em ASCII: letra acentuada nunca casa com sua
# versão em outra caixa. Na prática 'água' não encontrava "Água mineral" e
# 'FARMÁCIA' não encontrava "Farmácia" — falhando em silêncio, com a tela
# dizendo "nenhum resultado". Numa base em português isso pega quase tudo.
# A correção normaliza os dois lados (util.normalizar_busca, exposta ao SQL
# como `norm()`), o que de quebra torna a busca insensível a acento.


@pytest.mark.parametrize(
    "termo",
    ["açúcar", "Açúcar", "AÇÚCAR", "acucar", "ACUCAR", "AçÚcAr", "pão", "PÃO", "pao"],
)
def test_acento_e_caixa_nao_mudam_o_resultado(db, autenticado, termo):
    itens = buscar(autenticado, q=termo)["itens"]
    assert [i["descricao"] for i in itens] == ["Mercado Pão de Açúcar"]


@pytest.mark.parametrize("termo", ["farmácia", "Farmácia", "FARMÁCIA", "farmacia", "FARMACIA"])
def test_acento_e_caixa_na_variavel_simples(db, autenticado, termo):
    itens = buscar(autenticado, q=termo)["itens"]
    assert [i["descricao"] for i in itens] == ["Farmácia"]


@pytest.mark.parametrize("termo", ["salário", "SALÁRIO", "salario"])
def test_acento_e_caixa_na_entrada(db, autenticado, termo):
    itens = buscar(autenticado, q=termo)["itens"]
    assert [i["tipo"] for i in itens] == ["entrada"]


def test_acento_e_caixa_tambem_na_conta_fixa(db, autenticado):
    """A conta fixa tem consulta própria (o vencimento é calculado no SQL);
    sem `norm()` nela, o acerto valeria só para duas das três fontes."""
    db.execute("UPDATE contas_fixas SET nome = 'Assinatura Água e Luz'")
    db.commit()

    for termo in ("água", "ÁGUA", "agua"):
        itens = buscar(autenticado, q=termo)["itens"]
        assert [i["tipo"] for i in itens] == ["fixa"], termo


# ---------- lembretes ----------


def _lembrete(db, titulo, nota=None, data=None, concluido_em=None):
    cur = db.execute(
        "INSERT INTO lembretes (titulo, nota, data, concluido_em) VALUES (?, ?, ?, ?)",
        (titulo, nota, data, concluido_em),
    )
    db.commit()
    return cur.lastrowid


@pytest.fixture
def agenda(db):
    db.execute("DELETE FROM lembretes")
    db.commit()
    return db


def lembretes(autenticado, **params):
    return [i for i in buscar(autenticado, **params)["itens"] if i["tipo"] == "lembrete"]


def test_lembrete_pelo_titulo_e_pela_nota(agenda, autenticado):
    pelo_titulo = _lembrete(agenda, "Reunião do condomínio", data="2026-08-10")
    pela_nota = _lembrete(agenda, "Ligar", nota="marcar REUNIÃO", concluido_em="2026-08-02T10:00:00")

    assert lembretes(autenticado, q="reuniao") == [
        {"tipo": "lembrete", "id": pelo_titulo, "descricao": "Reunião do condomínio",
         "valor_cents": None, "data": "2026-08-10", "concluido": False},
        {"tipo": "lembrete", "id": pela_nota, "descricao": "Ligar",
         "valor_cents": None, "data": None, "concluido": True},
    ]


def test_periodo_recorta_lembretes_e_exclui_os_sem_data(agenda, autenticado):
    _lembrete(agenda, "antes", data="2026-07-31")
    _lembrete(agenda, "dentro", data="2026-08-10")
    _lembrete(agenda, "depois", data="2026-09-01")
    _lembrete(agenda, "sem data")

    itens = lembretes(autenticado, de="2026-08-01", ate="2026-08-31")

    assert [i["descricao"] for i in itens] == ["dentro"]


@pytest.mark.parametrize("faixa", [{"valor_min": 0}, {"valor_max": 10_000_000}])
def test_filtro_de_valor_nao_devolve_lembretes(agenda, autenticado, faixa):
    _lembrete(agenda, "Mercado: comprar café", data="2026-08-10")

    itens = buscar(autenticado, q="mercado", **faixa)["itens"]

    assert itens and all(i["tipo"] != "lembrete" for i in itens)


def test_lembrete_sem_data_fica_por_ultimo(agenda, autenticado):
    _lembrete(agenda, "mercado sem data")
    _lembrete(agenda, "mercado datado", data="2020-01-01")

    itens = buscar(autenticado, q="mercado")["itens"]

    assert [i["descricao"] for i in itens[-2:]] == ["mercado datado", "mercado sem data"]


def test_lembretes_respeitam_o_limite(agenda, autenticado):
    for n in range(51):
        _lembrete(agenda, f"tarefa {n}")

    r = buscar(autenticado, q="tarefa")

    assert len(r["itens"]) == 50
    assert r["truncado"] is True


def test_modo_embutido_ignora_lembretes(agenda, autenticado, monkeypatch):
    _lembrete(agenda, "Mercado: comprar café", data="2026-08-10")
    monkeypatch.setattr("app.routers.busca.MODO_DESKTOP", True)

    assert lembretes(autenticado, q="mercado") == []
