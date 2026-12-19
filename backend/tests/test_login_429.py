"""O teto contra força bruta de /auth/login existe de verdade.

`banco_limpo` desliga o limiter em todos os testes (senão 5 logins por minuto
inviabilizam qualquer teste de sessão), então sem este arquivo nada provaria que
o login tem teto: quem removesse o decorador não veria teste vermelho. Aqui o
limiter fica ligado e o 429 precisa vir no formato `detail` + `Retry-After` que
o front exibe. Não afirmamos qual decorador (por IP ou global) disparou: são
duas camadas e o SEC-02 (Fase 5) cuida de separá-las.
"""

MENSAGEM = "Muitas tentativas. Aguarde um minuto e tente de novo."
ERRADA = {"senha": "errada-12345!"}


def test_sexta_tentativa_de_login_no_minuto_e_429(cliente, limiter_ligado):
    status = [cliente.post("/api/auth/login", json=ERRADA).status_code for _ in range(5)]
    assert status == [401] * 5

    r = cliente.post("/api/auth/login", json=ERRADA)

    assert r.status_code == 429, r.text
    assert r.headers["Retry-After"] == "60"
    assert r.json() == {"detail": MENSAGEM}
