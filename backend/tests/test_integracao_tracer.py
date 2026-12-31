"""Integração com o Jarvis, o caminho mais fino: token pela linha de comando, vencimentos com
id estável e uma conta fixa paga uma única vez.

Todos os dados são inventados (sufixo "de teste") e os tokens nascem na fixture: nenhum
literal de token neste arquivo. O que aqui é varredura ou corrida usa threads reais e
conexões separadas, nunca simulação.
"""

import hashlib
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from app import db as modulo_db
from app import lembretes, token_integracao
from app.db import connect
from app.main import app
from app.routers import integracao, push
from app.vencimentos import proximos_detalhados

from .conftest import limpar_movimento

HOJE = date(2026, 6, 15)
VENC = "/api/integracao/v1/vencimentos"
PAG = "/api/integracao/v1/pagamentos"
FORMATO_TOKEN = re.compile(r"^fcint_[A-Za-z0-9_-]{43}$")


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr(integracao, "hoje", lambda: HOJE)


def _novo_token(db, nome, escopos):
    token = token_integracao.criar(db, nome, escopos)
    db.commit()
    return token


@pytest.fixture
def tok(db):
    return _novo_token(db, "Jarvis de teste", ["leitura", "pagar"])


@pytest.fixture
def tok_ler(db):
    return _novo_token(db, "Leitor de teste", ["leitura"])


@pytest.fixture
def tok_pagar(db):
    return _novo_token(db, "Pagador de teste", ["pagar"])


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def cria_conta(db, nome, dia, valor=10000, ativa=1, criado_em="2025-01-01 12:00:00"):
    cur = db.execute(
        """INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, ativa, criado_em)
           VALUES (?, ?, ?, ?, ?)""",
        (nome, dia, valor, ativa, criado_em),
    )
    db.commit()
    return cur.lastrowid


def cria_lancamento(db, conta, competencia, valor, data_pagamento=None):
    cur = db.execute(
        "INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento) VALUES (?, ?, ?, ?)",
        (conta, competencia, valor, data_pagamento),
    )
    db.commit()
    return cur.lastrowid


def cria_compromisso(db, nome, credor, limite, total, pago=0):
    cid = db.execute(
        "INSERT INTO compromissos (nome, credor, valor_total_cents, data_limite) VALUES (?, ?, ?, ?)",
        (nome, credor, total, limite),
    ).lastrowid
    if pago:
        db.execute(
            "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id) VALUES (?, ?, ?, ?)",
            (nome, pago, "2026-06-01", cid),
        )
    db.commit()
    return cid


def lancamento(db, conta, competencia):
    return db.execute(
        "SELECT * FROM lancamentos_fixos WHERE conta_fixa_id = ? AND competencia = ?", (conta, competencia)
    ).fetchone()


def contar(db, tabela):
    return db.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]


def pagar(cliente, token, chave, conta, valor, competencia="2026-06", **extra):
    corpo = {"tipo": "fixa", "conta_fixa_id": conta, "competencia": competencia, "valor_esperado_cents": valor}
    return cliente.post(PAG, json={**corpo, **extra}, headers={**bearer(token), "Idempotency-Key": chave})


# ---------- token pela linha de comando ----------

def test_criar_grava_so_o_hash_o_prefixo_e_os_escopos(db):
    token = token_integracao.criar(db, "Jarvis de teste", ["pagar", "leitura"])
    db.commit()

    assert FORMATO_TOKEN.match(token)
    linha = db.execute("SELECT * FROM tokens_integracao").fetchone()
    assert linha["hash_sha256"] == hashlib.sha256(token.encode()).hexdigest()
    assert linha["prefixo"] == token[:10]
    assert linha["escopos"] == "leitura,pagar"
    assert all(token not in str(v) for v in tuple(linha))


def test_linha_de_comando_cria_lista_e_revoga(db, capsys):
    assert token_integracao.main(["criar", "--nome", "Jarvis de teste", "--escopos", "leitura,pagar"]) == 0
    saida = capsys.readouterr().out.splitlines()
    token = saida[-1]  # o token fica sozinho na última linha
    assert FORMATO_TOKEN.match(token)
    assert "não será mostrado de novo" in saida[0]

    assert token_integracao.main(["listar"]) == 0
    listagem = capsys.readouterr().out
    assert "Jarvis de teste" in listagem and "ativo" in listagem
    assert token not in listagem and hashlib.sha256(token.encode()).hexdigest() not in listagem

    assert token_integracao.main(["revogar", "--nome", "Jarvis de teste"]) == 0
    primeiro = db.execute("SELECT revogado_em FROM tokens_integracao").fetchone()[0]
    assert primeiro is not None
    # Revogar de novo é idempotente e não apaga o instante original.
    assert token_integracao.main(["revogar", "--nome", "Jarvis de teste"]) == 0
    assert db.execute("SELECT revogado_em FROM tokens_integracao").fetchone()[0] == primeiro
    assert token_integracao.main(["listar"]) == 0
    assert "revogado em" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["criar", "--nome", "Jarvis de teste", "--escopos", "apagar"],
    ["criar", "--nome", " ", "--escopos", "leitura"],
    ["criar", "--nome", "Jarvis de teste", "--escopos", ","],
    ["revogar", "--nome", "Não existe de teste"],
    ["revogar", "--id", "999999"],
])
def test_linha_de_comando_recusa_entrada_ruim_sem_gravar_token(db, capsys, argv):
    assert token_integracao.main(argv) == 1
    assert "Erro:" in capsys.readouterr().err
    assert contar(db, "tokens_integracao") == 0


def test_nome_repetido_e_recusado(db, capsys):
    assert token_integracao.main(["criar", "--nome", "Jarvis de teste", "--escopos", "leitura"]) == 0
    capsys.readouterr()
    assert token_integracao.main(["criar", "--nome", "Jarvis de teste", "--escopos", "leitura"]) == 1
    assert "Já existe" in capsys.readouterr().err
    assert contar(db, "tokens_integracao") == 1


# ---------- vencimentos ----------

def test_vencimentos_traz_ids_estaveis_e_nao_escreve(db, cliente, tok_ler):
    conta = cria_conta(db, "Aluguel de teste", 20, 120000)
    comp = cria_compromisso(db, "IPVA de teste", "Governo de teste", "2026-06-25", 90000, pago=30000)
    antes = (contar(db, "lancamentos_fixos"), contar(db, "lancamentos_variaveis"), contar(db, "integracao_operacoes"))

    r = cliente.get(f"{VENC}?dias=30&atraso_dias=30", headers=bearer(tok_ler))

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", corpo["gerado_em"])
    assert corpo["hoje"] == "2026-06-15"
    assert corpo["falta_pagar_mes_cents"] == 120000 + 60000
    assert corpo["itens"] == [
        {"id": f"fixa:{conta}:2026-06", "tipo": "fixa", "nome": "Aluguel de teste", "credor": None,
         "valor_cents": 120000, "valor_total_cents": None, "vencimento": "2026-06-20", "status": "pendente",
         "lembrete_dias_antes": 3, "parcial": False},
        {"id": f"compromisso:{comp}", "tipo": "compromisso", "nome": "IPVA de teste", "credor": "Governo de teste",
         "valor_cents": 60000, "valor_total_cents": 90000, "vencimento": "2026-06-25", "status": "pendente",
         "lembrete_dias_antes": 3, "parcial": True},
    ]
    assert (contar(db, "lancamentos_fixos"), contar(db, "lancamentos_variaveis"),
            contar(db, "integracao_operacoes")) == antes


def test_vencimentos_sem_parametros_usa_30_e_30(db, cliente, tok_ler):
    contas = {n: cria_conta(db, n, d) for n, d in
             (("Dentro-frente de teste", 15), ("Fora-frente de teste", 16),
              ("Dentro-atraso de teste", 16), ("Fora-atraso de teste", 15))}
    # Atraso: 15/05 está a 31 dias de 15/06; 16/05, a 30. A conta precisa ter lançamento do mês fechado.
    cria_lancamento(db, contas["Dentro-atraso de teste"], "2026-05", 10000)
    cria_lancamento(db, contas["Fora-atraso de teste"], "2026-05", 10000)

    ids = {i["id"] for i in cliente.get(VENC, headers=bearer(tok_ler)).json()["itens"]}

    assert f"fixa:{contas['Dentro-frente de teste']}:2026-07" in ids      # hoje + 30
    assert f"fixa:{contas['Fora-frente de teste']}:2026-07" not in ids    # hoje + 31
    assert f"fixa:{contas['Dentro-atraso de teste']}:2026-05" in ids      # há 30 dias
    assert f"fixa:{contas['Fora-atraso de teste']}:2026-05" not in ids    # há 31 dias


@pytest.fixture
def push_ligado(db, monkeypatch):
    """Push configurado e UM aparelho inscrito: o que o job diário precisa para avisar de fato."""
    db.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('aparelho-de-teste', 'y', 'z')")
    db.commit()
    monkeypatch.setattr(push, "VAPID_PUBLIC", "pub-de-teste")
    monkeypatch.setattr(push, "vapid_privada", lambda: "priv-de-teste")
    monkeypatch.delenv("FINCONTROL_AGENDADOR", raising=False)
    monkeypatch.delenv("FINCONTROL_AVISOS_VENCIMENTO", raising=False)


@pytest.mark.parametrize("avisos, agendador, com_push, esperado", [
    (None, None, True, True),
    ("1", None, True, True),
    ("", None, True, True),
    ("0", None, True, False),
    (None, "0", True, False),
    (None, None, False, False),
])
def test_vencimentos_diz_se_o_fincontrol_ainda_avisa(db, cliente, tok_ler, push_ligado, monkeypatch,
                                                      avisos, agendador, com_push, esperado):
    if avisos is not None:
        monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", avisos)
    if agendador is not None:
        monkeypatch.setenv("FINCONTROL_AGENDADOR", agendador)
    if not com_push:
        monkeypatch.setattr(push, "VAPID_PUBLIC", "")
        monkeypatch.setattr(push, "vapid_privada", lambda: None)

    r = cliente.get(VENC, headers=bearer(tok_ler))

    assert r.json()["avisos_vencimento_ativos"] is esperado


@pytest.mark.parametrize("avisos, agendador, com_push, esperado", [
    (None, None, True, True),
    ("1", None, True, True),
    ("", None, True, True),
    ("0", None, True, False),
    (None, "0", True, False),
    (None, None, False, False),
])
def test_previa_e_integracao_dizem_o_mesmo_em_avisos_vencimento_ativos(
        db, autenticado, tok_ler, push_ligado, monkeypatch, avisos, agendador, com_push, esperado):
    """O nome `avisos_vencimento_ativos` tem um significado só: o FinControl avisa de fato.

    A prévia (tela de configuração) e a rota de integração (o que o Jarvis lê) concordam em
    toda combinação; o que a prévia lista segue só a variável, e o estado dela vem em outro nome."""
    if avisos is not None:
        monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", avisos)
    if agendador is not None:
        monkeypatch.setenv("FINCONTROL_AGENDADOR", agendador)
    if not com_push:
        monkeypatch.setattr(push, "VAPID_PUBLIC", "")
        monkeypatch.setattr(push, "vapid_privada", lambda: None)
    cria_conta(db, "Conta da prévia de teste", HOJE.day)
    monkeypatch.setattr(lembretes, "hoje", lambda: HOJE)  # a prévia lê "hoje" do módulo e do util
    monkeypatch.setattr("app.util.hoje", lambda: HOJE)

    previa = autenticado.get("/api/push/lembretes").json()
    integ = autenticado.get(VENC, headers=bearer(tok_ler)).json()

    assert previa["avisos_vencimento_ativos"] is esperado
    assert integ["avisos_vencimento_ativos"] is esperado
    assert previa["variavel_avisos_vencimento_ligada"] is (avisos != "0")
    assert bool(previa["pendencias"]) is (avisos != "0")


def test_sem_aparelho_inscrito_o_campo_diz_falso_nos_dois_lugares(db, autenticado, cliente, tok_ler, push_ligado):
    """Variável ligada e agendador rodando, mas a tabela vazia: o job sai com "nenhum aparelho inscrito"
    e ninguém é avisado. O campo tem de dizer `false` para o Jarvis assumir, não `true`."""
    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is True
    db.execute("DELETE FROM push_subscriptions")
    db.commit()

    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is False
    assert autenticado.get("/api/push/lembretes").json()["avisos_vencimento_ativos"] is False
    assert lembretes.enviar_lembretes(db, HOJE)["motivo"] == "nenhum aparelho inscrito"


def test_aparelho_expirado_conta_ate_o_job_apagar_e_ai_o_campo_vira_falso(
        db, cliente, tok_ler, push_ligado, monkeypatch):
    """O job usa toda assinatura da tabela, sem filtrar por validade: a expirada só some quando o envio
    recebe 404/410. Até lá o job ainda tenta avisar (`true`); depois do envio a tabela esvazia (`false`)."""
    import pywebpush

    class Resposta:
        status_code = 410

    def webpush_expirado(**_):
        raise pywebpush.WebPushException("expirada", response=Resposta())

    monkeypatch.setattr(pywebpush, "webpush", webpush_expirado)
    cria_conta(db, "Aluguel de teste", HOJE.day)

    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is True
    r = lembretes.enviar_lembretes(db, HOJE)

    assert [n["dispositivos"] for n in r["notificacoes"]] == [0]
    assert contar(db, "push_subscriptions") == 0
    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is False


def test_o_campo_e_lido_a_cada_pedido(db, cliente, tok_ler, push_ligado, monkeypatch):
    antes = contar(db, "lancamentos_fixos")
    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is True
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is False
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "1")
    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["avisos_vencimento_ativos"] is True
    assert contar(db, "lancamentos_fixos") == antes


def test_o_campo_diz_a_verdade_do_job_diario(db, push_ligado, monkeypatch):
    """Quando o campo diz falso, o job (e o "Enviar agora") não avisa conta nem compromisso."""
    enviados = []
    monkeypatch.setattr(push, "enviar", lambda _db, titulo, corpo, url="/": enviados.append(titulo) or 1)
    db.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('x', 'y', 'z')")
    db.commit()
    cria_conta(db, "Aluguel de teste", HOJE.day)
    cria_compromisso(db, "IPVA de teste", None, "2026-06-16", 50000)

    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")
    assert lembretes.envia_avisos_de_vencimento(db) is False
    assert lembretes.enviar_lembretes(db, HOJE)["notificacoes"] == []
    assert lembretes.enviar_lembretes(db, HOJE, forcar=True)["notificacoes"] == []
    assert enviados == []

    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "1")
    assert lembretes.envia_avisos_de_vencimento(db) is True
    lembretes.enviar_lembretes(db, HOJE)
    assert sorted(enviados) == ["Compromisso vence amanhã", "Vence hoje"]


def test_rota_antiga_de_vencimentos_continua_com_o_mesmo_formato(db, autenticado, monkeypatch):
    monkeypatch.setattr("app.routers.vencimentos.hoje", lambda: HOJE)
    cria_conta(db, "Aluguel de teste", 20, 120000)
    cria_compromisso(db, "IPVA de teste", "Governo de teste", "2026-06-25", 90000, pago=30000)

    r = autenticado.get("/api/vencimentos?dias=14")

    assert r.status_code == 200
    assert set(r.json()) == {"itens", "falta_pagar_mes_cents"}
    assert r.json()["falta_pagar_mes_cents"] == 180000
    assert [i["nome"] for i in r.json()["itens"]] == ["Aluguel de teste", "IPVA de teste"]
    assert all(set(i) == {"tipo", "nome", "valor_cents", "vencimento", "status"} for i in r.json()["itens"])


# ---------- pagamento da conta fixa ----------

def test_paga_uma_vez_e_repetir_a_chave_devolve_a_resposta_guardada(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    cria_lancamento(db, conta, "2026-06", 10000)

    r1 = pagar(cliente, tok, "chave-0001", conta, 10000)

    assert (r1.status_code, r1.json()) == (200, {"resultado": "pago"})
    assert "idempotency-replayed" not in r1.headers
    pago = lancamento(db, conta, "2026-06")
    assert pago["data_pagamento"] == "2026-06-15" and pago["versao"] == 2
    # A atualização de `ultimo_uso_em` foi confirmada antes do BEGIN IMMEDIATE do pagamento.
    assert db.execute("SELECT ultimo_uso_em FROM tokens_integracao").fetchone()[0] is not None

    r2 = pagar(cliente, tok, "chave-0001", conta, 10000)

    assert (r2.status_code, r2.json()) == (200, {"resultado": "pago"})
    assert r2.headers["Idempotency-Replayed"] == "true"
    assert lancamento(db, conta, "2026-06")["versao"] == 2
    assert contar(db, "integracao_operacoes") == 1


def test_outra_chave_para_a_mesma_conta_e_periodo_devolve_ja_paga(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    cria_lancamento(db, conta, "2026-06", 10000)
    pagar(cliente, tok, "chave-0001", conta, 10000)
    versao = lancamento(db, conta, "2026-06")["versao"]

    r = pagar(cliente, tok, "chave-0002", conta, 10000)

    assert (r.status_code, r.json()) == (200, {"resultado": "ja_paga"})
    assert lancamento(db, conta, "2026-06")["versao"] == versao
    assert lancamento(db, conta, "2026-06")["data_pagamento"] == "2026-06-15"


def test_conta_sem_lancamento_e_paga_com_o_valor_estimado(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)

    r = pagar(cliente, tok, "chave-0001", conta, 10000)

    assert r.json() == {"resultado": "pago"}
    assert lancamento(db, conta, "2026-06")["valor_cents"] == 10000
    assert lancamento(db, conta, "2026-06")["data_pagamento"] == "2026-06-15"


def test_conta_com_valor_estimado_zero_paga_com_zero(db, cliente, tok):
    conta = cria_conta(db, "Isenta de teste", 20, 0)

    assert pagar(cliente, tok, "chave-0001", conta, 0).json() == {"resultado": "pago"}


def test_mesma_chave_com_outro_corpo_ou_outro_token_e_recusada_sem_efeito(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    cria_lancamento(db, conta, "2026-06", 10000)
    outro = _novo_token(db, "Outro de teste", ["pagar"])
    pagar(cliente, tok, "chave-0001", conta, 10000)
    versao = lancamento(db, conta, "2026-06")["versao"]

    corpo_outro = pagar(cliente, tok, "chave-0001", conta, 9999)
    token_outro = pagar(cliente, outro, "chave-0001", conta, 10000)

    for r in (corpo_outro, token_outro):
        assert r.status_code == 422 and r.json()["codigo"] == "chave_reutilizada"
        assert "idempotency-replayed" not in r.headers
    assert lancamento(db, conta, "2026-06")["versao"] == versao
    assert contar(db, "integracao_operacoes") == 1


def test_o_que_o_dono_desfaz_pode_ser_pago_de_novo_so_com_chave_nova(db, autenticado, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    lid = cria_lancamento(db, conta, "2026-06", 10000)
    assert pagar(autenticado, tok, "chave-0001", conta, 10000).json() == {"resultado": "pago"}
    assert autenticado.post(f"/api/contas-fixas/lancamentos/{lid}/desfazer-pagamento").status_code == 200
    assert lancamento(db, conta, "2026-06")["data_pagamento"] is None
    versao = lancamento(db, conta, "2026-06")["versao"]

    # A chave antiga devolve a resposta guardada e NÃO paga de novo.
    velha = pagar(autenticado, tok, "chave-0001", conta, 10000)
    assert velha.json() == {"resultado": "pago"} and velha.headers["Idempotency-Replayed"] == "true"
    assert lancamento(db, conta, "2026-06")["data_pagamento"] is None
    assert lancamento(db, conta, "2026-06")["versao"] == versao

    # Chave nova: paga.
    nova = pagar(autenticado, tok, "chave-0002", conta, 10000)
    assert nova.json() == {"resultado": "pago"} and "idempotency-replayed" not in nova.headers
    assert lancamento(db, conta, "2026-06")["data_pagamento"] == "2026-06-15"


def test_fixa_valor_mudou_nao_paga(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    # Sem lançamento: vale o valor estimado da conta, o mesmo que o GET mostra.
    db.execute("UPDATE contas_fixas SET valor_estimado_cents = 12000 WHERE id = ?", (conta,))
    db.commit()

    r = pagar(cliente, tok, "chave-0001", conta, 10000)

    assert r.status_code == 409
    assert (r.json()["codigo"], r.json()["falta_atual_cents"]) == ("valor_mudou", 12000)
    assert lancamento(db, conta, "2026-06") is None  # nada materializado
    assert contar(db, "integracao_operacoes") == 0   # a chave não foi gravada

    # O mesmo pedido com o valor visto agora paga, com a MESMA chave, e deixa o valor novo.
    r = pagar(cliente, tok, "chave-0001", conta, 12000)
    assert r.json() == {"resultado": "pago"}
    assert lancamento(db, conta, "2026-06")["valor_cents"] == 12000

    # Com o lançamento existente e editado, a conferência é contra o valor do lançamento.
    outra = cria_conta(db, "Luz de teste", 21, 10000)
    cria_lancamento(db, outra, "2026-06", 11000)
    r = pagar(cliente, tok, "chave-0002", outra, 10000)
    assert (r.status_code, r.json()["falta_atual_cents"]) == (409, 11000)
    assert lancamento(db, outra, "2026-06")["data_pagamento"] is None


def test_conta_ja_paga_responde_ja_paga_sem_conferir_o_valor(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)
    cria_lancamento(db, conta, "2026-06", 10000, data_pagamento="2026-06-10")

    r = pagar(cliente, tok, "chave-0001", conta, 777)

    assert (r.status_code, r.json()) == (200, {"resultado": "ja_paga"})
    assert lancamento(db, conta, "2026-06")["data_pagamento"] == "2026-06-10"


def test_pagar_uma_conta_nao_materializa_as_outras(db, cliente, tok):
    a = cria_conta(db, "Aluguel de teste", 20, 10000)
    b = cria_conta(db, "Luz de teste", 10, 7000)
    cria_lancamento(db, a, "2026-05", 10000)  # o mês fechado que a leitura lista; só `a` o tem

    assert pagar(cliente, tok, "chave-0001", a, 10000, competencia="2026-07").json() == {"resultado": "pago"}
    assert contar(db, "lancamentos_fixos") == 2
    assert pagar(cliente, tok, "chave-0002", a, 10000, competencia="2026-05").json() == {"resultado": "pago"}
    assert contar(db, "lancamentos_fixos") == 2
    assert lancamento(db, b, "2026-07") is None and lancamento(db, b, "2026-05") is None

    # Nada ficou congelado: o valor novo da outra conta aparece nos meses à frente.
    db.execute("UPDATE contas_fixas SET valor_estimado_cents = 8800 WHERE id = ?", (b,))
    db.commit()
    itens = proximos_detalhados(db, HOJE, 31)["itens"]
    assert [i["valor_cents"] for i in itens if i["id"] == f"fixa:{b}:2026-07"] == [8800]


def test_hoje_e_lido_uma_vez_por_pedido(db, cliente, tok, tok_ler, monkeypatch):
    leituras = []
    dias = iter([date(2026, 6, 30), date(2026, 7, 1), date(2026, 7, 2), date(2026, 7, 3)])

    def hoje_que_anda():
        leituras.append(next(dias))
        return leituras[-1]

    monkeypatch.setattr(integracao, "hoje", hoje_que_anda)
    conta = cria_conta(db, "Aluguel de teste", 10, 10000)
    cria_lancamento(db, conta, "2026-05", 10000)

    # 2026-05 está na janela da primeira leitura (maio a agosto) e fora da segunda (junho a setembro).
    r = pagar(cliente, tok, "chave-0001", conta, 10000, competencia="2026-05")

    assert r.json() == {"resultado": "pago"}, r.text
    assert lancamento(db, conta, "2026-05")["data_pagamento"] == "2026-06-30"
    assert leituras == [date(2026, 6, 30)]

    assert cliente.get(VENC, headers=bearer(tok_ler)).json()["hoje"] == "2026-07-01"
    assert len(leituras) == 2


def test_competencia_fora_da_janela_e_422_sem_gerar_nada(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 10000)

    for competencia in ("2020-01", "2026-04", "2026-09"):
        r = pagar(cliente, tok, "chave-0001", conta, 10000, competencia=competencia)
        assert (r.status_code, r.json()["codigo"]) == (422, "competencia_fora_da_janela"), competencia
    assert contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0


def test_conta_inexistente_ou_inativa_e_404(db, cliente, tok):
    inativa = cria_conta(db, "Velha de teste", 20, 10000, ativa=0)

    for conta in (inativa, 999999):
        r = pagar(cliente, tok, "chave-0001", conta, 10000)
        assert (r.status_code, r.json()["codigo"]) == (404, "item_inexistente")
    assert contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0


@pytest.mark.parametrize("corpo", [
    {"conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 100},                    # sem tipo
    {"tipo": "fixa", "competencia": "2026-06", "valor_esperado_cents": 100},                        # sem conta
    {"tipo": "fixa", "conta_fixa_id": 1, "valor_esperado_cents": 100},                              # sem competência
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06"},                                 # sem valor visto
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": "100"},  # texto
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 10.5},   # decimal
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": -1},     # negativo
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": True},   # booleano
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-13", "valor_esperado_cents": 100},    # mês inexistente
    {"tipo": "fixa", "conta_fixa_id": 0, "competencia": "2026-06", "valor_esperado_cents": 100},    # id zero
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 100,
     "valor_cents": 5},                                                                             # valor livre
    {"tipo": "fixa", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 100,
     "data_pagamento": "2026-01-01"},                                                               # data livre
    {"tipo": "boleto", "conta_fixa_id": 1, "competencia": "2026-06", "valor_esperado_cents": 100},  # tipo desconhecido
])
def test_corpo_incompleto_ou_com_campo_a_mais_e_422_sem_escrever(db, cliente, tok, corpo):
    conta = cria_conta(db, "Aluguel de teste", 20, 100)
    if corpo.get("conta_fixa_id") == 1:  # o 1 do parâmetro é "a conta que existe"
        corpo = {**corpo, "conta_fixa_id": conta}

    r = cliente.post(PAG, json=corpo, headers={**bearer(tok), "Idempotency-Key": "chave-0001"})

    assert r.status_code == 422, r.text
    assert contar(db, "lancamentos_fixos") == 0 and contar(db, "integracao_operacoes") == 0


@pytest.mark.parametrize("chave", [None, "curta12", "x" * 129, "com espaco 123", "barra/barra/1"])
def test_idempotency_key_ausente_ou_invalida_e_400(db, cliente, tok, chave):
    conta = cria_conta(db, "Aluguel de teste", 20, 100)
    cabecalhos = bearer(tok) if chave is None else {**bearer(tok), "Idempotency-Key": chave}

    r = cliente.post(PAG, headers=cabecalhos, json={
        "tipo": "fixa", "conta_fixa_id": conta, "competencia": "2026-06", "valor_esperado_cents": 100})

    assert (r.status_code, r.json()["codigo"]) == (400, "chave_invalida")
    assert contar(db, "lancamentos_fixos") == 0


# ---------- isolamento das credenciais ----------

@pytest.mark.parametrize("cabecalho", [
    None, "Basic abc", "Bearer", "Bearer fcint_curto", "Bearer " + "a" * 49, "bearer",
])
def test_token_ausente_ou_malformado_e_401_nas_duas_rotas(db, cliente, tok, cabecalho):
    h = {} if cabecalho is None else {"Authorization": cabecalho}
    assert cliente.get(VENC, headers=h).status_code == 401
    assert cliente.post(PAG, headers={**h, "Idempotency-Key": "chave-0001"}, json={}).status_code == 401


def test_token_desconhecido_ou_revogado_e_401_e_o_revogado_para_na_hora(db, cliente, tok):
    conta = cria_conta(db, "Aluguel de teste", 20, 100)
    desconhecido = token_integracao.gerar_token()  # formato certo, nunca gravado
    assert cliente.get(VENC, headers=bearer(desconhecido)).status_code == 401
    assert cliente.get(VENC, headers=bearer(tok)).status_code == 200

    assert token_integracao.revogar(db, "Jarvis de teste")
    db.commit()

    for r in (cliente.get(VENC, headers=bearer(tok)), pagar(cliente, tok, "chave-0001", conta, 100)):
        assert r.status_code == 401 and r.json()["detail"] == "Token inválido ou revogado"
    assert lancamento(db, conta, "2026-06") is None


def test_escopo_insuficiente_e_403(db, cliente, tok_ler, tok_pagar):
    conta = cria_conta(db, "Aluguel de teste", 20, 100)

    assert pagar(cliente, tok_ler, "chave-0001", conta, 100).status_code == 403
    assert cliente.get(VENC, headers=bearer(tok_pagar)).status_code == 403
    assert lancamento(db, conta, "2026-06") is None


def test_jwt_do_dono_nao_vale_nas_rotas_novas_e_o_token_nao_vale_nas_do_dono(db, autenticado, tok):
    assert autenticado.get(VENC).status_code == 401  # o cliente já leva o JWT do dono
    assert autenticado.post(PAG, headers={"Idempotency-Key": "chave-0001"}, json={}).status_code == 401
    assert autenticado.get("/api/vencimentos?dias=7").status_code == 200

    com_token = bearer(tok)
    assert autenticado.get("/api/vencimentos?dias=7", headers=com_token).status_code == 401
    assert autenticado.get("/api/contas-fixas", headers=com_token).status_code == 401


# ---------- proibições verificáveis ----------

def test_nenhuma_rota_http_emite_credencial():
    rotas = [(c.path, m) for c in iter_route_contexts(app.routes) for m in (c.methods or ())]
    assert any(p == VENC for p, _ in rotas)  # sanidade: a varredura enxerga o router incluído
    assert [p for p, _ in rotas if "token" in p.lower() and "integracao" in p] == []
    sob_integracao = sorted((p, m) for p, m in rotas if p.startswith("/api/integracao"))
    assert sob_integracao == [(PAG, "POST"), (VENC, "GET")]
    fonte = Path(integracao.__file__).read_text(encoding="utf-8")
    codigo = "\n".join(linha for linha in fonte.splitlines() if not linha.lstrip().startswith("#"))
    assert "token_integracao.criar" not in codigo and "token_integracao.revogar" not in codigo


def test_token_em_claro_nunca_sai_do_criar(db, cliente, tok, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    conta = cria_conta(db, "Aluguel de teste", 20, 100)
    cria_lancamento(db, conta, "2026-06", 100)
    corpos = []
    adulterado = tok[:-1] + ("A" if tok[-1] != "A" else "B")
    corpos.append(cliente.get(VENC, headers=bearer(adulterado)).text)                       # 401
    corpos.append(cliente.get(VENC, headers=bearer(tok)).text)                              # 200
    corpos.append(pagar(cliente, tok, "x", conta, 100).text)                                # 400
    corpos.append(cliente.post(PAG, headers={**bearer(tok), "Idempotency-Key": "chave-0001"}, json={}).text)  # 422
    corpos.append(pagar(cliente, tok, "chave-0001", conta, 100).text)                       # 200
    token_integracao.main(["listar"])
    corpos.append(capsys.readouterr().out)

    colunas = [str(v) for tabela in ("tokens_integracao", "integracao_operacoes")
               for linha in db.execute(f"SELECT * FROM {tabela}") for v in tuple(linha)]
    todo_texto = "\n".join(corpos + colunas + [caplog.text])
    assert tok not in todo_texto and tok[6:] not in todo_texto
    assert hashlib.sha256(tok.encode()).hexdigest() not in "\n".join(corpos + [caplog.text])


# ---------- concorrência (threads reais, conexões separadas) ----------

def _juntas(*tarefas):
    """Roda as tarefas em threads, largando todas ao mesmo tempo."""
    barreira = threading.Barrier(len(tarefas))

    def largar(tarefa):
        barreira.wait(timeout=10)
        return tarefa()

    with ThreadPoolExecutor(len(tarefas)) as pool:
        return [f.result(timeout=30) for f in [pool.submit(largar, t) for t in tarefas]]


def test_duas_chaves_na_mesma_conta_e_competencia_pagam_uma_vez(db, tok):
    for rodada in range(10):
        conta = cria_conta(db, f"Conta {rodada} de teste", 20, 10000)
        cria_lancamento(db, conta, "2026-06", 10000)
        c1, c2 = TestClient(app), TestClient(app)

        r1, r2 = _juntas(lambda: pagar(c1, tok, f"chave-a-{rodada:03d}", conta, 10000),
                         lambda: pagar(c2, tok, f"chave-b-{rodada:03d}", conta, 10000))

        assert sorted(r.json()["resultado"] for r in (r1, r2)) == ["ja_paga", "pago"], rodada
        pago = lancamento(db, conta, "2026-06")
        assert pago["data_pagamento"] == "2026-06-15" and pago["versao"] == 2


def test_a_mesma_chave_ao_mesmo_tempo_paga_uma_vez_e_responde_igual(db, tok):
    for rodada in range(10):
        conta = cria_conta(db, f"Conta {rodada} de teste", 20, 10000)
        c1, c2 = TestClient(app), TestClient(app)
        chave = f"chave-{rodada:04d}"

        r1, r2 = _juntas(lambda: pagar(c1, tok, chave, conta, 10000), lambda: pagar(c2, tok, chave, conta, 10000))

        assert (r1.status_code, r2.status_code) == (200, 200), (r1.text, r2.text)
        assert r1.json() == r2.json() == {"resultado": "pago"}
        assert sorted(r.headers.get("Idempotency-Replayed", "") for r in (r1, r2)) == ["", "true"]
        assert lancamento(db, conta, "2026-06")["versao"] == 2


@pytest.mark.parametrize("com_lancamento", [False, True])
def test_valor_que_muda_na_hora_nunca_e_pago_sem_o_dono_ter_visto(db, tok, com_lancamento):
    for rodada in range(15):
        conta = cria_conta(db, f"Conta {rodada} de teste", 20, 10000)
        if com_lancamento:
            cria_lancamento(db, conta, "2026-06", 10000)
        cliente = TestClient(app)

        def mudar():
            outro = connect()
            try:
                if com_lancamento:
                    outro.execute("UPDATE lancamentos_fixos SET valor_cents = 12000 WHERE conta_fixa_id = ?", (conta,))
                else:
                    outro.execute("UPDATE contas_fixas SET valor_estimado_cents = 12000 WHERE id = ?", (conta,))
                outro.commit()
            finally:
                outro.close()

        r, _ = _juntas(lambda: pagar(cliente, tok, f"chave-{rodada:04d}", conta, 10000), mudar)

        linha = lancamento(db, conta, "2026-06")
        if r.status_code == 409:
            assert r.json()["falta_atual_cents"] == 12000
            assert linha is None or linha["data_pagamento"] is None
        else:
            # Pagou antes da mudança: o que ficou pago é o valor que o dono viu.
            assert r.json() == {"resultado": "pago"} and linha["data_pagamento"] == "2026-06-15"
            if not com_lancamento:
                assert linha["valor_cents"] == 10000


# ---------- migração 026 sobre banco com dados ----------

def _fotografia(conn):
    tabelas = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2")] for t in tabelas}


def test_migracao_026_e_aditiva_sobre_banco_com_dados(tmp_path, monkeypatch):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    origem = Path(modulo_db.MIGRATIONS_DIR)
    for arquivo in sorted(origem.glob("0*.sql")):
        if arquivo.name < "026":
            (migrations / arquivo.name).write_text(arquivo.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(modulo_db, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(modulo_db, "DB_PATH", tmp_path / "data" / "fincontrol.db")
    monkeypatch.setattr(modulo_db, "MIGRATIONS_DIR", migrations)
    modulo_db.migrate()
    conn = modulo_db.connect()
    conta = conn.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents) VALUES ('Aluguel de teste', 5, 100)"
    ).lastrowid
    conn.execute("INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento)"
                 " VALUES (?, '2026-06', 100, '2026-06-05')", (conta,))
    conn.execute("INSERT INTO compromissos (nome, valor_total_cents, data_limite) VALUES ('IPVA de teste', 500, '2026-07-01')")
    conn.commit()
    antes = _fotografia(conn)
    assert "tokens_integracao" not in antes
    conn.close()

    (migrations / "026_tokens_integracao.sql").write_text(
        (origem / "026_tokens_integracao.sql").read_text(encoding="utf-8"), encoding="utf-8")
    modulo_db.migrate()
    modulo_db.migrate()  # reaplicar não faz nada nem falha

    conn = modulo_db.connect()
    depois = _fotografia(conn)
    assert {t: linhas for t, linhas in depois.items() if t in antes and t != "schema_migrations"} == \
           {t: linhas for t, linhas in antes.items() if t != "schema_migrations"}
    assert set(depois) - set(antes) == {"tokens_integracao", "integracao_operacoes"}
    assert depois["tokens_integracao"] == [] and depois["integracao_operacoes"] == []
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE nome LIKE '026%'").fetchone()[0] == 1
    conn.close()
    sql = (origem / "026_tokens_integracao.sql").read_text(encoding="utf-8")
    sem_comentarios = re.sub(r"--[^\n]*", "", sql)
    assert not re.search(r"\b(ALTER|DROP|UPDATE|DELETE|INSERT|BEGIN|COMMIT)\b", sem_comentarios, re.I)
