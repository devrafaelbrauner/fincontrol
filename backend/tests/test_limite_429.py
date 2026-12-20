"""O 429 do rate limit fala português e no formato `detail` que o front exibe.

O handler padrão do slowapi devolvia `{"error": "Rate limit exceeded: ..."}`: sem
`detail`, a tela mostrava "Too Many Requests". O OpenRouter é falsificado (a IA
nunca é chamada); só importa a resposta do limiter.
"""

import pytest

from app import openrouter

MENSAGEM = "Muitas tentativas. Aguarde um minuto e tente de novo."


@pytest.fixture
def ia_sem_rede(monkeypatch, limiter_ligado):
    def sem_rede(*_a, **_k):
        raise openrouter.OpenRouterError("sem rede nos testes")

    monkeypatch.setattr(openrouter, "chamar", sem_rede)
    monkeypatch.setattr(openrouter, "chamar_json", sem_rede)


def test_429_traz_detail_em_portugues_e_retry_after(autenticado, ia_sem_rede):
    for _ in range(10):
        assert autenticado.post("/api/ia/categorizar", json={"descricao": "padaria"}).status_code != 429
    r = autenticado.post("/api/ia/categorizar", json={"descricao": "padaria"})

    assert r.status_code == 429
    assert r.json() == {"detail": MENSAGEM}
    assert r.headers["Retry-After"] == "60"  # limite de "10/minute": a janela inteira
