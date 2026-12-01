"""Endpoints de IA gastam dinheiro por chamada: todos têm teto de 10/minuto.

O OpenRouter é falsificado (levanta OpenRouterError → 502): o que se testa é que a
11ª chamada vira 429 sem nunca chegar ao modelo, não a resposta da IA. O limiter da
suíte fica desligado por padrão (conftest); aqui ele é ligado e zerado.
"""

import pytest

from app import auth, openrouter

ENDPOINTS = [
    "/api/ia/categorizar",
    "/api/ia/categorizar-lote",
    "/api/ia/estrategia-meta/999999",
    "/api/ia/planejar-meta/999999",
    "/api/ia/interpretar",
    "/api/ia/orientacao-compromisso/999999",
    "/api/ia/priorizar-compromissos",
    "/api/ia/plano-compromisso/999999",
]
CORPOS = {
    "/api/ia/categorizar": {"descricao": "padaria"},
    "/api/ia/interpretar": {"texto": "gastei 10 na padaria"},
}


@pytest.fixture
def limiter_ligado(monkeypatch):
    def sem_rede(*_a, **_k):
        raise openrouter.OpenRouterError("sem rede nos testes")

    monkeypatch.setattr(openrouter, "chamar", sem_rede)
    monkeypatch.setattr(openrouter, "chamar_json", sem_rede)
    auth.limiter.reset()
    auth.limiter.enabled = True
    yield
    auth.limiter.reset()
    auth.limiter.enabled = False  # o banco_limpo religa no teardown dele


@pytest.mark.parametrize("caminho", ENDPOINTS)
def test_decima_primeira_chamada_de_ia_no_minuto_e_429(autenticado, limiter_ligado, caminho):
    corpo = CORPOS.get(caminho)
    for i in range(10):
        r = autenticado.post(caminho, json=corpo)
        assert r.status_code != 429, f"chamada {i + 1} já limitada: {r.text}"
    assert autenticado.post(caminho, json=corpo).status_code == 429
