"""Contrato v1 da integração: os exemplos dourados de `docs/contratos/integracao-v1.json`
reproduzidos contra o app real.

O arquivo é o contrato (o cliente do Jarvis lê uma cópia idêntica). Aqui cada requisição
dele sai contra o app, com dados inventados e tokens e chaves gerados na hora, e a resposta
tem de ser a escrita no arquivo. Os dois lados falham juntos se divergirem.
"""

import json
import re
import secrets
from datetime import date
from pathlib import Path

import pytest

from app import token_integracao
from app.db import connect
from app.routers import integracao, push

from .conftest import limpar_movimento

ARQUIVO = Path(__file__).resolve().parents[2] / "docs" / "contratos" / "integracao-v1.json"
CONTRATO = json.loads(ARQUIVO.read_text(encoding="utf-8"))
FORMATO_GERADO_EM = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


# ---------- preparos: dados inventados, ids explícitos para o arquivo ser determinístico ----------

def _conta(db, valor=120000):
    db.execute(
        """INSERT INTO contas_fixas (id, nome, dia_vencimento, valor_estimado_cents, criado_em)
           VALUES (1, 'Aluguel de teste', 20, ?, '2025-01-01 12:00:00')""",
        (valor,),
    )


def nenhum(db, tokens, monkeypatch):
    pass


def nenhum_avisos_desligados(db, tokens, monkeypatch):
    monkeypatch.setenv("FINCONTROL_AVISOS_VENCIMENTO", "0")


def fixa_pendente(db, tokens, monkeypatch):
    _conta(db)


def fixa_paga(db, tokens, monkeypatch):
    _conta(db)
    db.execute(
        "INSERT INTO lancamentos_fixos (id, conta_fixa_id, competencia, valor_cents, data_pagamento)"
        " VALUES (1, 1, '2026-06', 120000, '2026-06-10')"
    )


def fixa_e_compromisso(db, tokens, monkeypatch):
    _conta(db)
    db.execute(
        """INSERT INTO compromissos (id, nome, credor, valor_total_cents, data_limite)
           VALUES (1, 'IPVA de teste', 'Governo de teste', 90000, '2026-06-25')"""
    )
    db.execute(
        "INSERT INTO lancamentos_variaveis (descricao, valor_cents, data, compromisso_id)"
        " VALUES ('IPVA de teste', 30000, '2026-06-01', 1)"
    )


def leitura_revogado(db, tokens, monkeypatch):
    assert token_integracao.revogar(db, "Leitor de teste")


def _compromisso(db, total=90000, limite="2026-06-25", pago=0):
    db.execute(
        """INSERT INTO compromissos (id, nome, credor, valor_total_cents, data_limite, forma_pagamento)
           VALUES (1, 'IPVA de teste', 'Governo de teste', ?, ?, 'pix')""",
        (total, limite),
    )
    if pago:  # id explícito: o lançamento do Jarvis é o seguinte, e o arquivo é determinístico
        db.execute(
            "INSERT INTO lancamentos_variaveis (id, descricao, valor_cents, data, compromisso_id)"
            " VALUES (1, 'IPVA de teste', ?, '2026-06-01', 1)",
            (pago,),
        )


def compromisso_aberto(db, tokens, monkeypatch):
    _compromisso(db)


def compromisso_parcial(db, tokens, monkeypatch):
    _compromisso(db, pago=30000)


def compromisso_quitado(db, tokens, monkeypatch):
    _compromisso(db, pago=90000)


def compromisso_sem_valor(db, tokens, monkeypatch):
    _compromisso(db, total=None)


def compromisso_atrasado(db, tokens, monkeypatch):
    _compromisso(db, limite="2026-05-06")  # há 40 dias: só o atraso_dias=60 alcança


PREPAROS = {f.__name__: f for f in (
    nenhum, nenhum_avisos_desligados, fixa_pendente, fixa_paga, fixa_e_compromisso, leitura_revogado,
    compromisso_aberto, compromisso_parcial, compromisso_quitado, compromisso_sem_valor, compromisso_atrasado,
)}


# ---------- reprodução ----------

@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


def _trocar_marcadores(cabecalhos: dict, marcadores: dict) -> dict:
    saida = {}
    for nome, valor in cabecalhos.items():
        for marcador, real in marcadores.items():
            valor = valor.replace(marcador, real)
        saida[nome] = valor
    return saida


def _sem_gerado_em(corpo):
    return {k: v for k, v in corpo.items() if k != "gerado_em"} if isinstance(corpo, dict) else corpo


@pytest.mark.parametrize("caso", CONTRATO["casos"], ids=lambda c: c["nome"])
def test_o_app_real_responde_o_que_o_contrato_escreve(caso, db, cliente, monkeypatch):
    monkeypatch.setattr(integracao, "hoje", lambda: date.fromisoformat(caso["hoje"]))
    # Push configurado, um aparelho inscrito e variável ausente: o FinControl envia os avisos, salvo se o
    # preparo desligar.
    db.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES ('aparelho-de-teste', 'y', 'z')")
    monkeypatch.setattr(push, "VAPID_PUBLIC", "pub-de-teste")
    monkeypatch.setattr(push, "vapid_privada", lambda: "priv-de-teste")
    monkeypatch.delenv("FINCONTROL_AGENDADOR", raising=False)
    monkeypatch.delenv("FINCONTROL_AVISOS_VENCIMENTO", raising=False)
    tokens = {
        "leitura": token_integracao.criar(db, "Leitor de teste", ["leitura"]),
        "pagamento": token_integracao.criar(db, "Pagador de teste", ["pagar"]),
    }
    PREPAROS[caso["preparo"]](db, tokens, monkeypatch)
    db.commit()
    marcadores = {
        "<token de leitura>": tokens["leitura"],
        "<token de pagamento>": tokens["pagamento"],
        "<chave-2>": "chave-2-" + secrets.token_hex(8),
        "<chave>": "chave-1-" + secrets.token_hex(8),
    }

    for n, passo in enumerate(caso["passos"], start=1):
        req, esperado = passo["requisicao"], passo["resposta"]
        r = cliente.request(
            req["metodo"], req["caminho"],
            headers=_trocar_marcadores(req["cabecalhos"], marcadores),
            **({"json": req["corpo"]} if "corpo" in req else {}),
        )
        onde = f"{caso['nome']}, passo {n}"
        assert r.status_code == esperado["status"], f"{onde}: {r.text}"
        if "corpo" in esperado:
            recebido = r.json()
            if "gerado_em" in esperado["corpo"]:
                assert FORMATO_GERADO_EM.match(recebido["gerado_em"]), onde
                assert FORMATO_GERADO_EM.match(esperado["corpo"]["gerado_em"]), onde
            assert _sem_gerado_em(recebido) == _sem_gerado_em(esperado["corpo"]), onde
        else:
            assert r.json()["detail"][0]["loc"] == esperado["erro_de_validacao"]["loc"], onde
        for nome, valor in esperado.get("cabecalhos", {}).items():
            assert r.headers.get(nome) == valor, f"{onde}: cabeçalho {nome}"
        for nome in esperado.get("cabecalhos_ausentes", []):
            assert nome not in r.headers, f"{onde}: cabeçalho {nome} não devia vir"


# ---------- o arquivo em si ----------

NOMES_EXIGIDOS = {
    "vencimentos_lista", "pagamento_fixa_pago", "pagamento_fixa_repetido", "pagamento_fixa_ja_paga",
    "pagamento_fixa_valor_mudou", "pagamento_fixa_sem_valor_esperado", "vencimentos_avisos_desligados",
    "sem_chave", "token_revogado", "escopo_insuficiente",
    "vencimentos_atraso", "pagamento_compromisso_pago", "pagamento_compromisso_repetido",
    "pagamento_compromisso_valor_mudou", "pagamento_compromisso_ja_quitado", "pagamento_compromisso_sem_valor",
    "item_inexistente", "chave_com_outro_corpo",
}


def test_o_contrato_tem_a_forma_e_os_casos_esperados():
    assert CONTRATO["versao"] == "v1"
    nomes = [c["nome"] for c in CONTRATO["casos"]]
    assert len(nomes) == len(set(nomes))
    assert NOMES_EXIGIDOS <= set(nomes)
    assert len(nomes) >= 15
    for caso in CONTRATO["casos"]:
        assert caso["preparo"] in PREPAROS, caso["nome"]
        date.fromisoformat(caso["hoje"])
        assert caso["passos"], caso["nome"]
        for passo in caso["passos"]:
            assert set(passo) == {"requisicao", "resposta"}
            assert passo["requisicao"]["metodo"] in ("GET", "POST")
            assert passo["requisicao"]["caminho"].startswith("/api/integracao/v1/")
            assert ("corpo" in passo["resposta"]) != ("erro_de_validacao" in passo["resposta"])
    repetido = next(c for c in CONTRATO["casos"] if c["nome"] == "pagamento_fixa_repetido")
    chaves = [p["requisicao"]["cabecalhos"]["Idempotency-Key"] for p in repetido["passos"]]
    assert chaves == ["<chave>", "<chave>"]
    assert repetido["passos"][1]["resposta"]["cabecalhos"] == {"Idempotency-Replayed": "true"}


def test_todo_corpo_de_pagamento_de_conta_fixa_leva_o_valor_esperado():
    pagamentos = [p["requisicao"]["corpo"] for c in CONTRATO["casos"] for p in c["passos"]
                  if p["requisicao"]["metodo"] == "POST" and c["nome"] != "pagamento_fixa_sem_valor_esperado"]
    assert pagamentos
    assert all(isinstance(c["valor_esperado_cents"], int) and c["valor_esperado_cents"] >= 0 for c in pagamentos)


def _percorrer(no, achados):
    if isinstance(no, dict):
        for chave, valor in no.items():
            if chave in ("nome", "credor") and isinstance(valor, str):
                achados.append(valor)
            _percorrer(valor, achados)
    elif isinstance(no, list):
        for item in no:
            _percorrer(item, achados)


def test_contrato_so_tem_dados_inventados():
    texto = ARQUIVO.read_text(encoding="utf-8")
    assert not re.search(r"fcint_[A-Za-z0-9_-]{43}", texto)
    assert not re.search(r"@|https?://|\b\d{11}\b|\bBearer (?!<)", texto)  # e-mail, endereço, CPF, token solto
    nomes: list[str] = []
    _percorrer([c["passos"] for c in CONTRATO["casos"]], nomes)  # o "nome" do caso não é dado
    assert nomes and all(n.endswith("de teste") for n in nomes)
