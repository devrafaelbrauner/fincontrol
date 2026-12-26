"""O teto contra força bruta de /auth/login existe de verdade.

`banco_limpo` desliga o limiter em todos os testes (senão 5 logins por minuto
inviabilizam qualquer teste de sessão), então sem este arquivo nada provaria que
o login tem teto: quem removesse o decorador não veria teste vermelho. Aqui o
limiter fica ligado e o 429 precisa vir no formato `detail` + `Retry-After` que
o front exibe.

O teto é só por IP (SEC-02): não há balde global de chave constante, porque ele
deixava 6 IPs esgotarem o limite e trancarem o dono fora. Risco residual aceito:
sem balde global, N IPs rotativos (um /64 IPv6, por exemplo) fazem N x 5
verificações Argon2 por minuto; um contador global só de falhas é ideia adiada.
O app ignora `X-Forwarded-For` (quem o interpreta é o uvicorn com
`--proxy-headers`), então os testes de multi-IP fixam o IP do cliente do
TestClient.
"""

from fastapi.testclient import TestClient

from app import auth
from app.main import app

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


def test_ip_esgotado_nao_tranca_o_dono_em_outro_ip(limiter_ligado):
    with TestClient(app, client=("10.0.0.1", 50000)) as atacante, \
            TestClient(app, client=("10.0.0.2", 50000)) as dono:
        status = [atacante.post("/api/auth/login", json=ERRADA).status_code for _ in range(5)]
        assert status == [401] * 5

        r = atacante.post("/api/auth/login", json=ERRADA)
        assert r.status_code == 429, r.text
        assert r.headers["Retry-After"] == "60"
        assert r.json() == {"detail": MENSAGEM}

        r = dono.post("/api/auth/login", json={"senha": SENHA})
        assert r.status_code == 200, r.text


def test_sem_teto_global_sete_ips_cinco_tentativas_nao_geram_429(limiter_ligado):
    status = []
    for i in range(7):
        with TestClient(app, client=(f"10.0.1.{i + 1}", 50000)) as c:
            status += [c.post("/api/auth/login", json=ERRADA).status_code for _ in range(5)]

    assert 429 not in status, status
    assert status == [401] * 35
