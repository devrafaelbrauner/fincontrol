"""O teto contra força bruta de /auth/login existe de verdade.

`banco_limpo` desliga o limiter em todos os testes (senão 5 logins por minuto
inviabilizam qualquer teste de sessão), então sem este arquivo nada provaria que
o login tem teto: quem removesse o decorador não veria teste vermelho. Aqui o
limiter fica ligado e o 429 precisa vir no formato `detail` + `Retry-After` que
o front exibe. Não afirmamos qual decorador (por IP ou global) disparou: são
duas camadas e o SEC-02 (Fase 5) cuida de separá-las.
"""

from app import auth

from .conftest import SENHA

MENSAGEM = "Muitas tentativas. Aguarde um minuto e tente de novo."
ERRADA = {"senha": "errada-12345!"}


def test_sexta_tentativa_de_login_no_minuto_e_429(cliente, limiter_ligado):
    status = [cliente.post("/api/auth/login", json=ERRADA).status_code for _ in range(5)]
    assert status == [401] * 5

    r = cliente.post("/api/auth/login", json=ERRADA)

    assert r.status_code == 429, r.text
    assert r.headers["Retry-After"] == "60"
    assert r.json() == {"detail": MENSAGEM}


def test_o_limite_conta_tentativas_e_nao_so_falhas(cliente, limiter_ligado):
    """Senha certa na 6ª tentativa também é 429: o teto vale para quem acerta de sorte."""
    for _ in range(5):
        assert cliente.post("/api/auth/login", json=ERRADA).status_code == 401

    r = cliente.post("/api/auth/login", json={"senha": SENHA})

    assert r.status_code == 429, r.text


def test_o_login_volta_depois_que_o_contador_zera(cliente, limiter_ligado):
    for _ in range(5):
        cliente.post("/api/auth/login", json=ERRADA)
    assert cliente.post("/api/auth/login", json=ERRADA).status_code == 429

    auth.limiter.reset()
    r = cliente.post("/api/auth/login", json={"senha": SENHA})

    assert r.status_code == 200, r.text
    assert r.json()["token"]


def test_uma_tentativa_certa_dentro_do_limite_passa_sem_retry_after(cliente, limiter_ligado):
    r = cliente.post("/api/auth/login", json={"senha": SENHA})

    assert r.status_code == 200, r.text
    assert "Retry-After" not in r.headers
