"""O 429 do rate limit fala português e no formato `detail` que o front exibe.

O handler padrão do slowapi devolvia `{"error": "Rate limit exceeded: ..."}`: sem
`detail`, a tela mostrava "Too Many Requests". O OpenRouter é falsificado (a IA
nunca é chamada); só importa a resposta do limiter.
"""

import pytest

from app import auth, openrouter

MENSAGEM = "Muitas tentativas. Aguarde um minuto e tente de novo."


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
    auth.limiter.enabled = False


def test_429_traz_detail_em_portugues_e_retry_after(autenticado, limiter_ligado):
    for _ in range(10):
        assert autenticado.post("/api/ia/categorizar", json={"descricao": "padaria"}).status_code != 429
    r = autenticado.post("/api/ia/categorizar", json={"descricao": "padaria"})

    assert r.status_code == 429
    assert r.json() == {"detail": MENSAGEM}
    assert r.headers["Retry-After"] == "60"  # limite de "10/minute": a janela inteira
