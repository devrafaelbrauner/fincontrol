"""Erros do provedor de IA nunca chegam ao cliente: o 502 traz mensagem fixa por rota.

O texto da exceção do provedor (corpo de erro, fragmento de chave, resposta do
modelo) só pode aparecer no log do servidor. O provedor é falsificado com uma
sentinela: se ela surgir em `r.text`, a rota repassou a exceção.
"""

import ast
import logging
import secrets
from datetime import timedelta
from pathlib import Path

import pytest

from app import openrouter
from app.db import connect
from app.routers import anexos, ia
from app.util import hoje
from .conftest import limpar_movimento

SENTINELA = "SENTINELA-INTERNA detalhe do provedor"


@pytest.fixture
def provedor_falho(monkeypatch):
    def falha(*_a, **_k):
        raise openrouter.OpenRouterError(SENTINELA)

    monkeypatch.setattr(openrouter, "chamar", falha)
    monkeypatch.setattr(openrouter, "chamar_json", falha)
    # `openrouter.categorizar` engole OpenRouterError de propósito (sugestão
    # opcional → None), então a falha precisa ser injetada nele para alcançar o handler.
    monkeypatch.setattr(openrouter, "categorizar", falha)


@pytest.fixture
def categoria_variavel():
    """`categorizar` devolve 200 sem chamar o provedor quando não há categoria variável."""
    db = connect()
    cur = db.execute("INSERT INTO categorias (nome, tipo) VALUES ('Erros IA', 'variavel')")
    db.commit()
    yield cur.lastrowid
    db.execute("DELETE FROM categorias WHERE id = ?", (cur.lastrowid,))
    db.commit()
    db.close()


def test_categorizar_502_tem_mensagem_fixa_e_detalhe_so_no_log(autenticado, categoria_variavel, provedor_falho, caplog):
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = autenticado.post("/api/ia/categorizar", json={"descricao": "DESCRICAO-PRIVADA-XYZ"})

    assert r.status_code == 502
    assert r.json()["detail"] == ia._MENSAGENS_IA["categorizar"]
    assert "SENTINELA-INTERNA" not in r.text
    assert "SENTINELA-INTERNA" in caplog.text
    assert "DESCRICAO-PRIVADA-XYZ" not in caplog.text


# ---------- as 12 rotas, por HTTP ----------

COMPETENCIA = "2026-07"


def _em(dias: int) -> str:
    return (hoje() + timedelta(days=dias)).isoformat()


@pytest.fixture
def semeado():
    """Linhas reais para cada rota alcançar a chamada ao provedor (404/400 não contam)."""
    db = connect()
    limpar_movimento(db)  # parte de um banco sem movimento de outros testes
    anexos.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    arquivo = anexos.UPLOADS_DIR / f"{secrets.token_hex(8)}.pdf"
    arquivo.write_bytes(b"%PDF-1.4")
    anexo_id = db.execute(
        "INSERT INTO anexos (tipo, caminho_arquivo, nome_original, tamanho_bytes) VALUES ('pdf', ?, 'nota.pdf', 8)",
        (arquivo.name,),
    ).lastrowid
    cat_id = db.execute("INSERT INTO categorias (nome, tipo) VALUES ('Erros IA', 'variavel')").lastrowid
    db.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data) VALUES ('sem categoria', 1000, ?)",
               (_em(0),))
    meta_id = db.execute(
        "INSERT INTO metas (nome, valor_total_cents, prazo) VALUES ('Viagem', 500000, ?)", (_em(365),)
    ).lastrowid
    comps = [
        db.execute(
            "INSERT INTO compromissos (nome, valor_total_cents, data_limite) VALUES (?, 120000, ?)",
            (nome, _em(dias)),
        ).lastrowid
        for nome, dias in (("IPVA", 30), ("Seguro", 60))
    ]
    db.commit()
    yield {"anexo": anexo_id, "meta": meta_id, "comp": comps[0]}
    try:
        db.rollback()  # nunca deixa transação aberta se o teste morreu no meio de uma escrita
        limpar_movimento(db)  # filhas antes das mães: não depende de quem mais referencia compromissos
        db.execute("DELETE FROM categorias WHERE id = ?", (cat_id,))
        db.execute("DELETE FROM anexos WHERE id = ?", (anexo_id,))
        db.commit()
    finally:
        db.close()
        arquivo.unlink(missing_ok=True)


# chave -> (método, caminho a partir dos ids semeados, corpo)
ROTAS = {
    "extrair": ("post", lambda s: f"/api/ia/extrair/{s['anexo']}", None),
    "extrair_itens": ("post", lambda s: f"/api/ia/extrair-itens/{s['anexo']}", None),
    "insights": ("post", lambda s: f"/api/ia/insights/{COMPETENCIA}", None),
    "categorizar": ("post", lambda s: "/api/ia/categorizar", {"descricao": "padaria"}),
    "categorizar_lote": ("post", lambda s: "/api/ia/categorizar-lote", None),
    "estrategia_meta": ("post", lambda s: f"/api/ia/estrategia-meta/{s['meta']}", None),
    "planejar_meta": ("post", lambda s: f"/api/ia/planejar-meta/{s['meta']}", None),
    "interpretar": ("post", lambda s: "/api/ia/interpretar", {"texto": "gastei 10 na padaria"}),
    "perguntar": ("post", lambda s: "/api/ia/perguntar", {"pergunta": "Quanto gastei?"}),
    "orientacao_compromisso": ("post", lambda s: f"/api/ia/orientacao-compromisso/{s['comp']}", None),
    "priorizar_compromissos": ("post", lambda s: "/api/ia/priorizar-compromissos", None),
    "plano_compromisso": ("post", lambda s: f"/api/ia/plano-compromisso/{s['comp']}", None),
}


def test_a_tabela_de_rotas_cobre_todas_as_mensagens():
    assert set(ROTAS) == set(ia._MENSAGENS_IA)


@pytest.mark.parametrize("rota", sorted(ROTAS))
def test_502_de_cada_rota_tem_mensagem_fixa_e_detalhe_so_no_log(autenticado, semeado, provedor_falho, caplog, rota):
    metodo, caminho, corpo = ROTAS[rota]
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = getattr(autenticado, metodo)(caminho(semeado), json=corpo)

    assert r.status_code == 502, r.text
    assert r.json()["detail"] == ia._MENSAGENS_IA[rota]
    assert "SENTINELA-INTERNA" not in r.text
    assert "SENTINELA-INTERNA" in caplog.text


def test_todo_handler_de_openrouter_error_usa_falha_ia_com_chave_existente():
    arvore = ast.parse(Path(ia.__file__).read_text(encoding="utf-8"))
    handlers = [
        n for n in ast.walk(arvore)
        if isinstance(n, ast.ExceptHandler) and isinstance(n.type, ast.Name) and n.type.id == "OpenRouterError"
    ]
    assert len(handlers) == 12  # sem isso, uma rota nova sem teste passaria batida

    for h in handlers:
        levantadas = [n for n in ast.walk(h) if isinstance(n, ast.Raise)]
        assert levantadas, f"handler da linha {h.lineno} não levanta nada"
        for r in levantadas:
            chamada = r.exc
            assert (
                isinstance(chamada, ast.Call)
                and isinstance(chamada.func, ast.Name)
                and chamada.func.id == "_falha_ia"
            ), f"handler da linha {h.lineno} não usa _falha_ia"
            chave = chamada.args[0]
            assert isinstance(chave, ast.Constant) and chave.value in ia._MENSAGENS_IA


# ---------- sanitização na origem (openrouter.py) ----------

CHAVE = "sk-or-v1-SEGREDOCHAVE123"


class _Resposta:
    def __init__(self, status, corpo=None, texto=""):
        self.status_code = status
        self._corpo = corpo
        self.text = texto

    def json(self):
        return self._corpo


@pytest.fixture
def com_chave(monkeypatch):
    monkeypatch.setattr(openrouter, "api_key", lambda _db: CHAVE)
    monkeypatch.setattr(openrouter.time, "sleep", lambda *_: None)


def _chamar_com(monkeypatch, post):
    monkeypatch.setattr(openrouter.httpx, "post", post)
    db = connect()
    try:
        with pytest.raises(openrouter.OpenRouterError) as erro:
            openrouter.chamar(db, [{"role": "user", "content": "oi"}])
    finally:
        db.close()
    return str(erro.value)


def test_corpo_de_erro_do_provedor_perde_a_chave_e_mantem_o_detalhe(com_chave, monkeypatch):
    texto = f"invalid key {CHAVE} SENTINELA-CORPO"
    msg = _chamar_com(monkeypatch, lambda *_a, **_k: _Resposta(401, texto=texto))

    assert "SEGREDOCHAVE123" not in msg
    assert "SENTINELA-CORPO" in msg


def test_erro_de_rede_perde_a_chave(com_chave, monkeypatch):
    def cai(*_a, **_k):
        raise openrouter.httpx.ConnectError(f"falhou com {CHAVE}")

    msg = _chamar_com(monkeypatch, cai)

    assert "SEGREDOCHAVE123" not in msg
    assert "***" in msg


def test_chave_exata_fora_do_formato_sk_tambem_e_redigida(monkeypatch):
    monkeypatch.setattr(openrouter, "api_key", lambda _db: "token-sem-prefixo-ABCDEF")
    monkeypatch.setattr(openrouter.time, "sleep", lambda *_: None)

    msg = _chamar_com(monkeypatch, lambda *_a, **_k: _Resposta(400, texto="eco token-sem-prefixo-ABCDEF fim"))

    assert "ABCDEF" not in msg
    assert "***" in msg


def test_resposta_200_sem_choices_nao_carrega_o_dicionario_inteiro(com_chave, monkeypatch):
    dados = {"id": "x", "conteudo_privado": "DICIONARIO-SENTINELA", "error": {"message": "cota esgotada"}}
    msg = _chamar_com(monkeypatch, lambda *_a, **_k: _Resposta(200, corpo=dados))

    assert "DICIONARIO-SENTINELA" not in msg
    assert "cota esgotada" in msg


def test_resposta_200_sem_choices_nem_erro_resume_so_as_chaves_de_topo(com_chave, monkeypatch):
    dados = {"outro": [{"message": {"content": "CONTEUDO-PRIVADO"}}]}
    msg = _chamar_com(monkeypatch, lambda *_a, **_k: _Resposta(200, corpo=dados))

    assert "CONTEUDO-PRIVADO" not in msg
    assert "outro" in msg


def test_extrair_json_nao_devolve_fragmento_de_chave_do_texto_do_modelo():
    with pytest.raises(openrouter.OpenRouterError) as erro:
        openrouter.extrair_json("nao e json sk-or-v1-OUTRACHAVE9 fim")

    assert "OUTRACHAVE9" not in str(erro.value)


def test_sem_chave_a_rota_devolve_texto_acionavel_e_loga(autenticado, monkeypatch, caplog):
    monkeypatch.setattr(openrouter, "api_key", lambda _db: None)

    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = autenticado.post("/api/ia/interpretar", json={"texto": "gastei 10 na padaria"})

    assert r.status_code == 502
    assert r.json()["detail"] == "Configure a chave de IA em Configurações."
    assert "Chave de IA não configurada" in caplog.text


def test_chave_nao_aparece_no_log_da_rota(autenticado, com_chave, monkeypatch, caplog):
    monkeypatch.setattr(openrouter.httpx, "post", lambda *_a, **_k: _Resposta(401, texto=f"erro {CHAVE}"))

    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = autenticado.post("/api/ia/interpretar", json={"texto": "gastei 10 na padaria"})

    assert r.status_code == 502
    assert "SEGREDOCHAVE123" not in r.text + caplog.text
    assert "401" in caplog.text
