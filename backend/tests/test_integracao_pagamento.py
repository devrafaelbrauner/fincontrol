"""Pagamento pela integração com o Jarvis: idempotência, o que falta, concorrência, atomicidade e teto.

Pagar com o dinheiro do dono é o que mais machuca se errar: o compromisso só registra o que
ainda falta e só se for o que o dono viu; a conta fixa só marca paga se o valor for o que ele
viu; nenhum pedido paga duas vezes, nem em série, nem em paralelo, nem contra o próprio app.

Dados inventados (sufixo "de teste"); os tokens nascem na fixture. A concorrência usa threads
reais, `TestClient(app)` separados (uma conexão cada) e `threading.Barrier`; a falha no meio é
injetada por um gatilho SQL (nada é simulado).
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import token_integracao
from app.db import connect
from app.main import app

from .conftest import SENHA, limpar_movimento

HOJE = date(2026, 6, 15)
VENC = "/api/integracao/v1/vencimentos"
PAG = "/api/integracao/v1/pagamentos"
CORPO_VALIDO = {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 100}


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.execute("DELETE FROM categorias WHERE nome LIKE '% de teste'")  # as que estes testes criaram
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr("app.routers.integracao.hoje", lambda: HOJE)


@pytest.fixture
def tok(db):
    token = token_integracao.criar(db, "Jarvis de teste", ["leitura", "pagar"])
    db.commit()
    return token


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def cria_categoria(db, nome="Moradia de teste"):
    cur = db.execute("INSERT INTO categorias (nome, tipo) VALUES (?, 'variavel')", (nome,))
    db.commit()
    return cur.lastrowid


def cria_compromisso(db, nome="IPVA de teste", total=30000, pago=0, categoria=None, forma=None, ativo=1,
                     limite="2026-06-25"):
    cid = db.execute(
        """INSERT INTO compromissos (nome, credor, categoria_id, valor_total_cents, data_limite, forma_pagamento, ativo)
           VALUES (?, 'Governo de teste', ?, ?, ?, ?, ?)""",
        (nome, categoria, total, limite, forma, ativo),
    ).lastrowid
    if pago:
        db.execute(
            "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id) VALUES (?, ?, ?, ?)",
            (nome, pago, "2026-06-01", cid),
        )
    db.commit()
    return cid


def cria_conta(db, nome, dia=20, valor=10000):
    cur = db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em) VALUES (?, ?, ?, '2025-01-01 12:00:00')",
        (nome, dia, valor),
    )
    db.commit()
    return cur.lastrowid


def cria_lancamento(db, conta, valor, competencia="2026-06", data_pagamento=None):
    cur = db.execute(
        "INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento) VALUES (?, ?, ?, ?)",
        (conta, competencia, valor, data_pagamento),
    )
    db.commit()
    return cur.lastrowid


def pagamentos_de(db, cid):
    return db.execute("SELECT * FROM lancamentos_variaveis WHERE compromisso_id = ? ORDER BY id", (cid,)).fetchall()


def lancamento_fixo(db, conta, competencia="2026-06"):
    return db.execute(
        "SELECT * FROM lancamentos_fixos WHERE conta_fixa_id = ? AND competencia = ?", (conta, competencia)
    ).fetchone()


def contar(db, tabela):
    return db.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]


def pagar_comp(cliente, token, chave, cid, valor):
    corpo = {"tipo": "compromisso", "compromisso_id": cid, "valor_esperado_cents": valor}
    return cliente.post(PAG, json=corpo, headers={**bearer(token), "Idempotency-Key": chave})


def pagar_fixa(cliente, token, chave, conta, valor, competencia="2026-06"):
    corpo = {"tipo": "fixa", "conta_fixa_id": conta, "competencia": competencia, "valor_esperado_cents": valor}
    return cliente.post(PAG, json=corpo, headers={**bearer(token), "Idempotency-Key": chave})


def _juntas(*tarefas):
    """Roda as tarefas em threads, largando todas ao mesmo tempo."""
    barreira = threading.Barrier(len(tarefas))

    def largar(tarefa):
        barreira.wait(timeout=10)
        return tarefa()

    with ThreadPoolExecutor(len(tarefas)) as pool:
        return [f.result(timeout=30) for f in [pool.submit(largar, t) for t in tarefas]]


def _dono():
    """Cliente do dono (JWT), separado, para agir no app ao mesmo tempo que o Jarvis."""
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"senha": SENHA})
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return c


# ---------- compromisso: paga o que falta ----------

def test_paga_o_que_falta_com_a_categoria_e_a_forma_do_compromisso(db, cliente, tok):
    cat = cria_categoria(db)
    cid = cria_compromisso(db, total=30000, categoria=cat, forma="boleto")

    r = pagar_comp(cliente, tok, "chave-0001", cid, 30000)

    assert r.status_code == 200, r.text
    linhas = pagamentos_de(db, cid)
    assert len(linhas) == 1
    assert r.json() == {"resultado": "pago", "lancamento_id": linhas[0]["id"]}
    assert (linhas[0]["valor_cents"], linhas[0]["data"], linhas[0]["categoria_id"], linhas[0]["forma_pagamento"],
            linhas[0]["descricao"]) == (30000, "2026-06-15", cat, "boleto", "IPVA de teste")


def test_lancamento_e_igual_ao_que_o_proprio_app_cria_e_o_dono_o_desfaz_la(db, cliente, tok):
    """O dono tem de poder tratar o lançamento do Jarvis como qualquer outro: mesmas colunas."""
    cat = cria_categoria(db)
    pelo_app = cria_compromisso(db, "Acordo A de teste", 30000, pago=5000, categoria=cat, forma="pix")
    pelo_jarvis = cria_compromisso(db, "Acordo A de teste", 30000, pago=5000, categoria=cat, forma="pix")
    dono = _dono()
    r = dono.post(f"/api/compromissos/{pelo_app}/pagamentos", json={"valor_cents": 25000, "data": "2026-06-15"})
    assert r.status_code == 201, r.text

    assert pagar_comp(cliente, tok, "chave-0001", pelo_jarvis, 25000).json()["resultado"] == "pago"

    def forma(cid):  # a última linha do compromisso, sem o que muda por natureza
        linha = dict(pagamentos_de(db, cid)[-1])
        for campo in ("id", "compromisso_id", "criado_em", "atualizado_em"):
            linha.pop(campo)
        return linha

    assert forma(pelo_jarvis) == forma(pelo_app)

    # O dono desfaz no app (exclui o lançamento, com a versão que vê) e o item volta a faltar.
    ultimo = pagamentos_de(db, pelo_jarvis)[-1]
    d = dono.delete(f"/api/variaveis/{ultimo['id']}", headers={"If-Match": str(ultimo["versao"])})
    assert d.status_code == 200, d.text
    assert sum(p["valor_cents"] for p in pagamentos_de(db, pelo_jarvis)) == 5000
    itens = cliente.get(VENC, headers=bearer(tok)).json()["itens"]
    assert [i["valor_cents"] for i in itens if i["id"] == f"compromisso:{pelo_jarvis}"] == [25000]


def test_com_pagamento_anterior_paga_so_o_resto_e_recusa_o_valor_antigo(db, cliente, tok):
    cid = cria_compromisso(db, total=30000, pago=5000)

    velho = pagar_comp(cliente, tok, "chave-0001", cid, 30000)

    assert velho.status_code == 409
    assert (velho.json()["codigo"], velho.json()["falta_atual_cents"]) == ("valor_mudou", 25000)
    assert len(pagamentos_de(db, cid)) == 1 and contar(db, "integracao_operacoes") == 0

    certo = pagar_comp(cliente, tok, "chave-0001", cid, 25000)  # a MESMA chave, agora com o valor visto

    assert certo.json()["resultado"] == "pago"
    assert [p["valor_cents"] for p in pagamentos_de(db, cid)] == [5000, 25000]


@pytest.mark.parametrize("pago", [30000, 41000])  # falta zero e pago a mais (o app aceita o excedente)
def test_quitado_responde_ja_quitado_sem_inserir_qualquer_que_seja_o_valor_visto(db, cliente, tok, pago):
    cid = cria_compromisso(db, total=30000, pago=pago)

    for n, visto in enumerate((30000, 1, 41000)):
        r = pagar_comp(cliente, tok, f"chave-000{n}", cid, visto)
        assert (r.status_code, r.json()) == (200, {"resultado": "ja_quitado", "lancamento_id": None})
    assert len(pagamentos_de(db, cid)) == 1


def test_pagamento_parcial_entre_ver_e_pagar_nao_paga_o_valor_visto(db, cliente, tok):
    cid = cria_compromisso(db, total=30000)
    visto = cliente.get(VENC, headers=bearer(tok)).json()["itens"][0]["valor_cents"]
    assert visto == 30000
    # Entre ver e tocar, o dono paga 10 mil direto no app.
    _dono().post(f"/api/compromissos/{cid}/pagamentos", json={"valor_cents": 10000})

    r = pagar_comp(cliente, tok, "chave-0001", cid, visto)

    assert (r.status_code, r.json()["falta_atual_cents"]) == (409, 20000)
    assert [p["valor_cents"] for p in pagamentos_de(db, cid)] == [10000]


# ---------- compromisso: o que recusa sem escrever ----------

def test_sem_valor_total_e_422(db, cliente, tok):
    cid = cria_compromisso(db, total=None)

    r = pagar_comp(cliente, tok, "chave-0001", cid, 100)

    assert (r.status_code, r.json()["codigo"]) == (422, "sem_valor_total")
    assert pagamentos_de(db, cid) == [] and contar(db, "integracao_operacoes") == 0


def test_inexistente_ou_arquivado_ou_cancelado_e_404(db, cliente, tok):
    arquivado = cria_compromisso(db, ativo=0)

    for cid in (arquivado, 999999):
        r = pagar_comp(cliente, tok, "chave-0001", cid, 30000)
        assert (r.status_code, r.json()["codigo"]) == (404, "item_inexistente"), cid
    assert pagamentos_de(db, arquivado) == [] and contar(db, "integracao_operacoes") == 0


def test_forma_ausente_e_como_o_app_faz_forma_nula(db, cliente, tok):
    """Sem forma o app grava o lançamento sem forma (a tela manda `null`); o Jarvis idem."""
    cid = cria_compromisso(db, total=30000, forma=None)

    assert pagar_comp(cliente, tok, "chave-0001", cid, 30000).json()["resultado"] == "pago"
    assert pagamentos_de(db, cid)[0]["forma_pagamento"] is None


def test_categoria_apagada_recusa_sem_escrever_e_sem_gravar_a_chave(db, cliente, tok):
    cat = cria_categoria(db)
    cid = cria_compromisso(db, total=30000, categoria=cat, forma="pix")
    outra = connect()  # o app nunca apaga categoria em uso; aqui a referência é quebrada de propósito
    try:
        outra.execute("PRAGMA foreign_keys = OFF")
        outra.execute("UPDATE compromissos SET categoria_id = 987654 WHERE id = ?", (cid,))
        outra.commit()
    finally:
        outra.close()

    r = pagar_comp(cliente, tok, "chave-0001", cid, 30000)

    assert (r.status_code, r.json()["codigo"]) == (422, "categoria_inexistente")
    assert pagamentos_de(db, cid) == [] and contar(db, "integracao_operacoes") == 0


def test_compromisso_com_pagamentos_em_varias_parcelas_paga_so_a_ultima_parte(db, cliente, tok):
    cid = cria_compromisso(db, total=90000)
    for valor in (20000, 30000, 10000):
        db.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id) VALUES ('p', ?, '2026-06-01', ?)",
                   (valor, cid))
    db.commit()

    assert pagar_comp(cliente, tok, "chave-0001", cid, 30000).json()["resultado"] == "pago"
    assert sum(p["valor_cents"] for p in pagamentos_de(db, cid)) == 90000
    assert pagar_comp(cliente, tok, "chave-0002", cid, 30000).json()["resultado"] == "ja_quitado"


def test_conta_fixa_e_compromisso_recusam_valor_diferente_do_visto(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", valor=10000)
    cria_lancamento(db, conta, 10000)
    cid = cria_compromisso(db, total=30000)
    # Os dois veem o valor; outra pessoa muda; os dois pagam com o valor antigo.
    db.execute("UPDATE lancamentos_fixos SET valor_cents = 12000 WHERE conta_fixa_id = ?", (conta,))
    db.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id) VALUES ('p', 5000, '2026-06-02', ?)", (cid,))
    db.commit()

    f = pagar_fixa(cliente, tok, "chave-fixa-1", conta, 10000)
    c = pagar_comp(cliente, tok, "chave-comp-1", cid, 30000)

    assert (f.status_code, f.json()["codigo"], f.json()["falta_atual_cents"]) == (409, "valor_mudou", 12000)
    assert (c.status_code, c.json()["codigo"], c.json()["falta_atual_cents"]) == (409, "valor_mudou", 25000)
    assert lancamento_fixo(db, conta)["data_pagamento"] is None and len(pagamentos_de(db, cid)) == 1
    assert contar(db, "integracao_operacoes") == 0

    # A mesma chave paga quando o dono vê o valor novo.
    assert pagar_fixa(cliente, tok, "chave-fixa-1", conta, 12000).json() == {"resultado": "pago"}
    assert pagar_comp(cliente, tok, "chave-comp-1", cid, 25000).json()["resultado"] == "pago"


# ---------- idempotência ----------

def test_a_mesma_chave_devolve_a_resposta_guardada_e_nao_paga_de_novo(db, cliente, tok):
    cid = cria_compromisso(db, total=30000)

    r1 = pagar_comp(cliente, tok, "chave-0001", cid, 30000)
    r2 = pagar_comp(cliente, tok, "chave-0001", cid, 30000)

    assert r1.json() == r2.json() and r1.json()["resultado"] == "pago"
    assert "idempotency-replayed" not in r1.headers and r2.headers["Idempotency-Replayed"] == "true"
    assert len(pagamentos_de(db, cid)) == 1 and contar(db, "integracao_operacoes") == 1


def test_ja_quitado_tambem_fica_guardado_e_repete_igual(db, cliente, tok):
    cid = cria_compromisso(db, total=30000, pago=30000)

    r1 = pagar_comp(cliente, tok, "chave-0001", cid, 30000)
    r2 = pagar_comp(cliente, tok, "chave-0001", cid, 30000)

    assert r1.json() == r2.json() == {"resultado": "ja_quitado", "lancamento_id": None}
    assert r2.headers["Idempotency-Replayed"] == "true" and contar(db, "integracao_operacoes") == 1


def test_chave_repetida_com_corpo_diferente_e_422_sem_executar(db, cliente, tok):
    a = cria_compromisso(db, "IPVA A de teste", 30000)
    b = cria_compromisso(db, "IPVA B de teste", 30000)
    pagar_comp(cliente, tok, "chave-0001", a, 30000)

    for r in (pagar_comp(cliente, tok, "chave-0001", b, 30000), pagar_comp(cliente, tok, "chave-0001", a, 29999),
              pagar_fixa(cliente, tok, "chave-0001", 1, 30000)):
        assert (r.status_code, r.json()["codigo"]) == (422, "chave_reutilizada")
        assert "idempotency-replayed" not in r.headers
    assert pagamentos_de(db, b) == [] and len(pagamentos_de(db, a)) == 1 and contar(db, "integracao_operacoes") == 1


def test_erros_de_regra_nao_gravam_a_chave_e_a_mesma_chave_funciona_depois(db, cliente, tok):
    cid = cria_compromisso(db, total=None)
    assert pagar_comp(cliente, tok, "chave-0001", cid, 30000).status_code == 422
    assert pagar_comp(cliente, tok, "chave-0001", 999999, 30000).status_code == 404
    assert contar(db, "integracao_operacoes") == 0

    db.execute("UPDATE compromissos SET valor_total_cents = 30000 WHERE id = ?", (cid,))
    db.commit()

    assert pagar_comp(cliente, tok, "chave-0001", cid, 30000).json()["resultado"] == "pago"


# ---------- corpo ----------

@pytest.mark.parametrize("corpo", [
    {"tipo": "compromisso", "compromisso_id": 1},                                                   # sem valor visto
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 0},                        # zero
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": -5},                       # negativo
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": "300"},                    # texto
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 300.5},                    # decimal
    {"tipo": "compromisso", "compromisso_id": 0, "valor_esperado_cents": 300},                      # id zero
    {"tipo": "compromisso", "valor_esperado_cents": 300},                                           # sem id
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 300, "valor_cents": 1},    # valor livre
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 300, "data": "2020-01-01"},  # data livre
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 300, "competencia": "2026-06"},
    {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 300, "conta_fixa_id": 1},  # mistura de tipos
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 300, "compromisso_id": 1},
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-6", "valor_esperado_cents": 300},      # competência mal formada
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06"},                                 # fixa sem valor visto
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 300, "valor_cents": 1},
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 300, "data": "2020-01-01"},
])
def test_corpo_sem_valor_visto_ou_com_valor_livre_ou_campo_extra_e_422_sem_efeito(db, cliente, tok, corpo):
    conta = cria_conta(db, "Aluguel de teste", valor=300)
    cid = cria_compromisso(db, total=300)
    corpo = {**corpo, **({"conta_fixa_id": conta} if corpo.get("conta_fixa_id") == 1 else {}),
             **({"compromisso_id": cid} if corpo.get("compromisso_id") == 1 else {})}

    r = cliente.post(PAG, json=corpo, headers={**bearer(tok), "Idempotency-Key": "chave-0001"})

    assert r.status_code == 422, r.text
    assert pagamentos_de(db, cid) == [] and contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0


@pytest.mark.parametrize("chave", [None, "curta12", "x" * 129, "com espaco 123"])
def test_chave_ausente_ou_invalida_e_400_no_compromisso(db, cliente, tok, chave):
    cid = cria_compromisso(db, total=300)
    cabecalhos = bearer(tok) if chave is None else {**bearer(tok), "Idempotency-Key": chave}

    r = cliente.post(PAG, headers=cabecalhos, json={"tipo": "compromisso", "compromisso_id": cid, "valor_esperado_cents": 300})

    assert (r.status_code, r.json()["codigo"]) == (400, "chave_invalida")
    assert pagamentos_de(db, cid) == []


def test_competencia_fora_da_janela_e_422_e_nada_e_gerado(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste")

    for competencia in ("2020-01", "2026-04", "2026-09"):
        r = pagar_fixa(cliente, tok, "chave-0001", conta, 10000, competencia=competencia)
        assert (r.status_code, r.json()["codigo"]) == (422, "competencia_fora_da_janela"), competencia
    assert contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0
    # Os limites da janela (mês anterior e o segundo à frente) passam; o mês anterior, com o lançamento que o GET lista.
    cria_lancamento(db, conta, 10000, competencia="2026-05")
    assert pagar_fixa(cliente, tok, "chave-0002", conta, 10000, competencia="2026-05").json() == {"resultado": "pago"}
    assert pagar_fixa(cliente, tok, "chave-0003", conta, 10000, competencia="2026-08").json() == {"resultado": "pago"}


def test_competencia_com_quebra_de_linha_final_e_422_e_nao_grava_lancamento_fantasma(db, cliente, tok):
    """`$` casava antes do `\\n` final: a string passava, entrava na janela e gravava uma linha "paga"
    com a competência literal `2026-06\\n`, enquanto o item real seguia em aberto."""
    conta = cria_conta(db, "Aluguel de teste")

    for competencia in ("2026-06\n", "2026-06\n\n", " 2026-06"):
        r = pagar_fixa(cliente, tok, "chave-0001", conta, 10000, competencia=competencia)
        assert r.status_code == 422, competencia
    assert contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0


def test_o_post_nao_paga_competencia_que_o_get_esconde(db, cliente, tok):
    """Mês anterior sem lançamento, ou com vencimento anterior à criação da conta: o GET não os lista,
    então o POST recusa (404, como qualquer item que não existe) sem criar lançamento retroativo."""
    nova = db.execute(  # criada em 10/06 (dia 15, 12:00 UTC), vencimento dia 5
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em)"
        " VALUES ('Nova de teste', 5, 10000, '2026-06-10 12:00:00')").lastrowid
    antiga = cria_conta(db, "Antiga sem lançamento de teste", dia=5)
    com_lancamento = cria_conta(db, "Antiga com lançamento de teste", dia=5)
    cria_lancamento(db, com_lancamento, 10000, competencia="2026-05")
    nova_com_lancamento = db.execute(  # o app gerou o mês anterior para ela, mas vence antes de ela existir
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, criado_em)"
        " VALUES ('Nova gerada de teste', 5, 10000, '2026-06-10 12:00:00')").lastrowid
    cria_lancamento(db, nova_com_lancamento, 10000, competencia="2026-05")
    db.commit()
    listados = {i["id"] for i in cliente.get(f"{VENC}?atraso_dias=60", headers=bearer(tok)).json()["itens"]}

    for n, conta in enumerate((nova, antiga, nova_com_lancamento)):
        assert f"fixa:{conta}:2026-05" not in listados
        r = pagar_fixa(cliente, tok, f"chave-000{n}", conta, 10000, competencia="2026-05")
        assert (r.status_code, r.json()["codigo"]) == (404, "item_inexistente"), conta
    assert contar(db, "integracao_operacoes") == 0
    assert lancamento_fixo(db, nova, "2026-05") is None and lancamento_fixo(db, antiga, "2026-05") is None
    assert lancamento_fixo(db, nova_com_lancamento, "2026-05")["data_pagamento"] is None
    # O que o GET lista, o POST paga.
    assert f"fixa:{com_lancamento}:2026-05" in listados
    assert pagar_fixa(cliente, tok, "chave-0009", com_lancamento, 10000, competencia="2026-05").json() == {
        "resultado": "pago"}


@pytest.mark.parametrize("grande", [2**63, 10**30])
def test_id_acima_de_64_bits_e_422_e_nunca_500_nas_duas_rotas(db, cliente, tok, grande):
    """`sqlite3` levanta OverflowError para inteiro acima de 2^63-1; o teto fica no esquema."""
    for corpo in (
        {"tipo": "fixa", "conta_fixa_id": grande, "competencia": "2026-06", "valor_esperado_cents": 100},
        {"tipo": "compromisso", "compromisso_id": grande, "valor_esperado_cents": 100},
    ):
        r = cliente.post(PAG, json=corpo, headers={**bearer(tok), "Idempotency-Key": "chave-0001"})
        assert r.status_code == 422, corpo
    assert contar(db, "integracao_operacoes") == 0


def test_o_maior_id_de_64_bits_passa_o_esquema_e_e_404(db, cliente, tok):
    maximo = 2**63 - 1
    assert pagar_fixa(cliente, tok, "chave-0001", maximo, 100).status_code == 404
    assert pagar_comp(cliente, tok, "chave-0002", maximo, 100).status_code == 404


# ---------- relógio ----------

def test_hoje_e_lido_uma_vez_por_pedido_nos_dois_tipos(db, cliente, tok, monkeypatch):
    leituras = []
    dias = iter(date(2026, 6, 30 - n) if n < 5 else date(2026, 6, 1) for n in range(100))

    def hoje_que_anda():
        leituras.append(next(dias))
        return leituras[-1]

    monkeypatch.setattr("app.routers.integracao.hoje", hoje_que_anda)
    cid = cria_compromisso(db, total=30000)
    conta = cria_conta(db, "Aluguel de teste", dia=10)
    cria_lancamento(db, conta, 10000, competencia="2026-05")  # o mês fechado que a leitura lista

    assert pagar_comp(cliente, tok, "chave-0001", cid, 30000).json()["resultado"] == "pago"
    assert leituras == [date(2026, 6, 30)]
    assert pagamentos_de(db, cid)[0]["data"] == "2026-06-30"

    # A conta fixa: 2026-05 está na janela da primeira leitura (maio a agosto) e a data gravada é a mesma leitura.
    assert pagar_fixa(cliente, tok, "chave-0002", conta, 10000, competencia="2026-05").json() == {"resultado": "pago"}
    assert leituras == [date(2026, 6, 30), date(2026, 6, 29)]
    assert lancamento_fixo(db, conta, "2026-05")["data_pagamento"] == "2026-06-29"


# ---------- atomicidade: falha na gravação da chave depois do pagamento ----------

@pytest.mark.parametrize("tipo", ["fixa", "compromisso"])
def test_falha_ao_gravar_a_chave_nao_deixa_pagamento_pela_metade(db, tok, tipo):
    conta = cria_conta(db, "Aluguel de teste")
    cria_lancamento(db, conta, 10000)
    cid = cria_compromisso(db, total=30000)
    sem_excecao = TestClient(app, raise_server_exceptions=False)
    gancho = connect()
    gancho.execute(
        """CREATE TRIGGER falha_de_teste BEFORE INSERT ON integracao_operacoes
           BEGIN SELECT RAISE(ABORT, 'falha injetada'); END"""
    )
    gancho.commit()
    try:
        r = pagar_fixa(sem_excecao, tok, "chave-0001", conta, 10000) if tipo == "fixa" \
            else pagar_comp(sem_excecao, tok, "chave-0001", cid, 30000)
        assert r.status_code == 500
        assert lancamento_fixo(db, conta)["data_pagamento"] is None and lancamento_fixo(db, conta)["versao"] == 1
        assert pagamentos_de(db, cid) == [] and contar(db, "integracao_operacoes") == 0
    finally:
        gancho.execute("DROP TRIGGER IF EXISTS falha_de_teste")
        gancho.commit()
        gancho.close()

    # Sem o gatilho, a mesma chave paga uma vez só.
    r = pagar_fixa(sem_excecao, tok, "chave-0001", conta, 10000) if tipo == "fixa" \
        else pagar_comp(sem_excecao, tok, "chave-0001", cid, 30000)
    assert r.json()["resultado"] == "pago"
    assert len(pagamentos_de(db, cid)) == (0 if tipo == "fixa" else 1)


# ---------- concorrência (threads reais, conexões separadas) ----------

def test_a_mesma_chave_ao_mesmo_tempo_paga_o_compromisso_uma_vez_e_responde_igual(db, tok):
    for rodada in range(10):
        cid = cria_compromisso(db, f"IPVA {rodada} de teste", 30000)
        c1, c2 = TestClient(app), TestClient(app)
        chave = f"chave-{rodada:04d}"

        r1, r2 = _juntas(lambda: pagar_comp(c1, tok, chave, cid, 30000), lambda: pagar_comp(c2, tok, chave, cid, 30000))

        assert (r1.status_code, r2.status_code) == (200, 200), (r1.text, r2.text)
        assert r1.json() == r2.json()
        assert sorted(r.headers.get("Idempotency-Replayed", "") for r in (r1, r2)) == ["", "true"]
        assert len(pagamentos_de(db, cid)) == 1, rodada


def test_duas_chaves_no_mesmo_compromisso_pagam_uma_vez(db, tok):
    for rodada in range(20):
        cid = cria_compromisso(db, f"IPVA {rodada} de teste", 30000)
        c1, c2 = TestClient(app), TestClient(app)

        r1, r2 = _juntas(lambda: pagar_comp(c1, tok, f"chave-a-{rodada:03d}", cid, 30000),
                         lambda: pagar_comp(c2, tok, f"chave-b-{rodada:03d}", cid, 30000))

        assert sorted(r.json()["resultado"] for r in (r1, r2)) == ["ja_quitado", "pago"], rodada
        assert len(pagamentos_de(db, cid)) == 1, rodada


def test_duas_chaves_na_mesma_conta_fixa_e_competencia_pagam_uma_vez(db, tok):
    for rodada in range(20):
        conta = cria_conta(db, f"Conta {rodada} de teste")
        cria_lancamento(db, conta, 10000)
        c1, c2 = TestClient(app), TestClient(app)

        r1, r2 = _juntas(lambda: pagar_fixa(c1, tok, f"chave-a-{rodada:03d}", conta, 10000),
                         lambda: pagar_fixa(c2, tok, f"chave-b-{rodada:03d}", conta, 10000))

        assert sorted(r.json()["resultado"] for r in (r1, r2)) == ["ja_paga", "pago"], rodada
        pago = lancamento_fixo(db, conta)
        assert pago["data_pagamento"] == "2026-06-15" and pago["versao"] == 2, rodada


def test_o_dono_paga_no_app_no_mesmo_instante_o_compromisso_nunca_e_pago_com_o_valor_velho(db, tok):
    """O app não confere o que falta (aceita excedente por desenho): quem fecha a porta é o Jarvis.
    Se o dono entrou primeiro, o Jarvis recusa sem escrever; se o Jarvis entrou primeiro, o dono
    ainda paga o que quiser (a ação é dele), e o Jarvis pagou exatamente o que o dono viu."""
    dono = _dono()
    jarvis_primeiro = dono_primeiro = 0
    for rodada in range(20):
        cid = cria_compromisso(db, f"IPVA {rodada} de teste", 30000)
        cj = TestClient(app)

        rj, rd = _juntas(lambda: pagar_comp(cj, tok, f"chave-{rodada:04d}", cid, 30000),
                         lambda: dono.post(f"/api/compromissos/{cid}/pagamentos", json={"valor_cents": 10000}))

        assert rd.status_code == 201, rd.text
        linhas = pagamentos_de(db, cid)
        do_dono = next(p for p in linhas if p["valor_cents"] == 10000)
        do_jarvis = [p for p in linhas if p["valor_cents"] != 10000]
        if rj.status_code == 409:
            dono_primeiro += 1
            assert rj.json()["falta_atual_cents"] == 20000 and do_jarvis == [], rodada
        else:
            jarvis_primeiro += 1
            assert rj.json()["resultado"] == "pago" and len(do_jarvis) == 1, rodada
            assert do_jarvis[0]["valor_cents"] == 30000 and do_jarvis[0]["id"] < do_dono["id"], rodada
    assert jarvis_primeiro + dono_primeiro == 20


def test_o_dono_paga_a_conta_fixa_no_app_no_mesmo_instante_fica_uma_data_e_nada_estoura(db, tok):
    dono = _dono()
    for rodada in range(20):
        conta = cria_conta(db, f"Conta {rodada} de teste")
        lid = cria_lancamento(db, conta, 10000)
        cj = TestClient(app)

        rj, rd = _juntas(lambda: pagar_fixa(cj, tok, f"chave-{rodada:04d}", conta, 10000),
                         lambda: dono.post(f"/api/contas-fixas/lancamentos/{lid}/pagar", json={}))

        assert rd.status_code == 200, rd.text
        assert rj.status_code == 200 and rj.json()["resultado"] in ("pago", "ja_paga"), rj.text
        assert lancamento_fixo(db, conta)["data_pagamento"] is not None
        # O Jarvis marcou no máximo uma vez: depois do dono ele devolve `ja_paga`.
        assert lancamento_fixo(db, conta)["versao"] in (2, 3), rodada


@pytest.mark.parametrize("tipo", ["fixa", "compromisso"])
def test_valor_que_muda_na_hora_nunca_e_pago_sem_o_dono_ter_visto(db, tok, tipo):
    dono = _dono()
    for rodada in range(20):
        conta = cria_conta(db, f"Conta {rodada} de teste")  # sem lançamento: vale o valor estimado
        cid = cria_compromisso(db, f"IPVA {rodada} de teste", 30000)
        cj = TestClient(app)

        def mudar():
            if tipo == "fixa":
                return dono.patch(f"/api/contas-fixas/{conta}", json={"valor_estimado_cents": 12000})
            return dono.post(f"/api/compromissos/{cid}/pagamentos", json={"valor_cents": 5000})

        pagar = (lambda: pagar_fixa(cj, tok, f"chave-{rodada:04d}", conta, 10000)) if tipo == "fixa" \
            else (lambda: pagar_comp(cj, tok, f"chave-{rodada:04d}", cid, 30000))
        rj, rm = _juntas(pagar, mudar)

        assert rm.status_code in (200, 201), rm.text
        if tipo == "fixa":
            linha = lancamento_fixo(db, conta)
            if rj.status_code == 409:
                assert rj.json()["falta_atual_cents"] == 12000 and linha is None, rodada  # nada materializado
            else:  # pagou antes da mudança: o que ficou pago é o valor que o dono viu
                assert rj.json() == {"resultado": "pago"} and linha["data_pagamento"] == "2026-06-15", rodada
                assert linha["valor_cents"] == 10000, rodada
        else:
            jarvis = [p for p in pagamentos_de(db, cid) if p["valor_cents"] != 5000]
            if rj.status_code == 409:
                assert rj.json()["falta_atual_cents"] == 25000 and jarvis == [], rodada
            else:
                assert len(jarvis) == 1 and jarvis[0]["valor_cents"] == 30000, rodada


# ---------- teto de taxa ----------

def test_a_121a_requisicao_no_minuto_e_429_nas_duas_rotas(db, cliente, tok, limiter_ligado):
    for _ in range(120):
        assert cliente.get(VENC, headers=bearer(tok)).status_code == 200
    r = cliente.get(VENC, headers=bearer(tok))
    assert r.status_code == 429 and r.headers["Retry-After"] == "60"

    # Corpo válido e chave curta demais: o pedido chega ao handler (e conta) sem pagar nada.
    for _ in range(120):
        assert cliente.post(PAG, headers={**bearer(tok), "Idempotency-Key": "x"}, json=CORPO_VALIDO).status_code == 400
    assert cliente.post(PAG, headers={**bearer(tok), "Idempotency-Key": "x"}, json=CORPO_VALIDO).status_code == 429


def test_o_teto_da_integracao_nao_derruba_as_rotas_do_dono(db, tok, limiter_ligado):
    """Mesmo IP (o do dono é outro atrás do Caddy; aqui o pior caso, o mesmo): o balde é por rota."""
    jarvis = TestClient(app)
    dono = _dono()
    for _ in range(121):
        jarvis.get(VENC, headers=bearer(tok))
        jarvis.post(PAG, headers={**bearer(tok), "Idempotency-Key": "x"}, json=CORPO_VALIDO)
    assert jarvis.get(VENC, headers=bearer(tok)).status_code == 429
    assert jarvis.post(PAG, headers={**bearer(tok), "Idempotency-Key": "x"}, json=CORPO_VALIDO).status_code == 429

    assert dono.get("/api/vencimentos?dias=7").status_code == 200
    assert dono.get("/api/compromissos").status_code == 200
    assert TestClient(app).post("/api/auth/login", json={"senha": SENHA}).status_code == 200


def test_o_balde_e_por_endereco_de_quem_chama(db, tok, limiter_ligado):
    """Atrás do uvicorn com `--proxy-headers` o endereço do cliente é o que o Caddy repassa;
    o Jarvis chama por 127.0.0.1 e o dono chega de fora: baldes separados."""
    jarvis = TestClient(app, client=("127.0.0.1", 5000))
    fora = TestClient(app, client=("203.0.113.7", 5000))
    for _ in range(121):
        jarvis.get(VENC, headers=bearer(tok))
    assert jarvis.get(VENC, headers=bearer(tok)).status_code == 429
    assert fora.get(VENC, headers=bearer(tok)).status_code == 200
