"""Access token revogável: a sessão encerrada não vale mais 30 minutos depois.

O JWT de acesso carrega a versão de sessão (`ver`, a mesma dos refresh tokens).
Quem revoga as sessões — logout global, reuso de refresh, troca de 2FA — precisa
derrubar também os access já emitidos, senão o aparelho perdido segue entrando.
"""
import time

import jwt
import pyotp

from app import auth, segredos
from app.db import connect

from .conftest import SENHA

NATIVO = {"X-Client": "native", "Origin": "capacitor://localhost"}


def _login(c, **corpo):
    r = c.post("/api/auth/login", json={"senha": SENHA, **corpo}, headers=NATIVO)
    assert r.status_code == 200, r.text
    c.cookies.clear()
    return r.json()["token"], r.json()["refresh_token"]


def _get(c, access):
    c.cookies.clear()
    return c.get("/api/auth/mfa", headers={"Authorization": f"Bearer {access}"})


def _refresh(c, refresh):
    c.cookies.clear()
    return c.post("/api/auth/refresh", headers={**NATIVO, "X-Refresh-Token": refresh})


def test_access_vale_enquanto_a_sessao_vale(cliente):
    access, refresh = _login(cliente)
    assert _get(cliente, access).status_code == 200
    # O ciclo normal (refresh rotaciona) emite um access que também funciona,
    # e o anterior segue valendo: renovar não revoga nada.
    r = _refresh(cliente, refresh)
    assert r.status_code == 200
    assert _get(cliente, r.json()["token"]).status_code == 200
    assert _get(cliente, access).status_code == 200


def test_logout_todos_derruba_o_access_ja_emitido(cliente):
    """Aparelho perdido: o access de 30 min não pode sobreviver ao `?todos=1`."""
    access_perdido, _ = _login(cliente)
    _, refresh_atual = _login(cliente)
    assert _get(cliente, access_perdido).status_code == 200

    cliente.cookies.clear()
    r = cliente.post("/api/auth/logout?todos=1", headers={**NATIVO, "X-Refresh-Token": refresh_atual})
    assert r.status_code == 200

    assert _get(cliente, access_perdido).status_code == 401


def test_logout_deste_aparelho_nao_derruba_o_access_dos_outros(cliente):
    iphone_access, _ = _login(cliente)
    _, web_refresh = _login(cliente)
    cliente.cookies.clear()
    cliente.post("/api/auth/logout", headers={**NATIVO, "X-Refresh-Token": web_refresh})
    assert _get(cliente, iphone_access).status_code == 200


def test_reuso_de_refresh_vazado_derruba_o_access(cliente):
    """Reuso fora da graça revoga a família: os access dela também caem."""
    access, vazado = _login(cliente)
    _refresh(cliente, vazado)  # rotaciona: `vazado` passa a ser token gasto
    db = connect()
    db.execute("UPDATE refresh_tokens SET rotacionado_em = rotacionado_em - 3600 "
               "WHERE rotacionado_em IS NOT NULL")
    db.commit()
    db.close()
    assert _refresh(cliente, vazado).status_code == 401
    assert _get(cliente, access).status_code == 401


def test_access_sem_claim_de_versao_e_recusado_e_o_refresh_resolve(cliente):
    """Token emitido antes desta checagem (sem `ver`): 401, e o /refresh do cliente
    devolve um access novo — a atualização não desloga ninguém."""
    _, refresh = _login(cliente)
    antigo = jwt.encode({"sub": "dono", "type": "access", "exp": int(time.time()) + 600},
                        segredos.secret_key(), algorithm="HS256")
    assert _get(cliente, antigo).status_code == 401
    novo = _refresh(cliente, refresh).json()["token"]
    assert _get(cliente, novo).status_code == 200


def _ativar(cliente, H):
    """Primeira ativação do 2FA; devolve o secret."""
    secret = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H).json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now(), "senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    return secret, r.json()


def test_primeira_ativacao_do_2fa_nao_derruba_nem_reemite(cliente):
    access, refresh = _login(cliente)
    H = {"Authorization": f"Bearer {access}"}
    _, corpo = _ativar(cliente, H)
    assert corpo == {"ativo": True}  # nada a reemitir: ninguém foi derrubado
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 200
    assert _refresh(cliente, refresh).status_code == 200


def _com_sessao(access, refresh):
    """Pedido nativo de uma sessão viva: access + o refresh DELA."""
    return {"Authorization": f"Bearer {access}", **NATIVO, "X-Refresh-Token": refresh}


def test_trocar_o_autenticador_derruba_as_outras_sessoes_e_reemite_a_atual(cliente):
    access, refresh = _login(cliente)
    outro_access, outro_refresh = _login(cliente)  # outro aparelho
    H = {"Authorization": f"Bearer {access}"}
    _ativar(cliente, H)

    # Troca: exige o código vigente e encerra as sessões abertas.
    r = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    novo = r.json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar",
                     json={"codigo": pyotp.TOTP(novo).now(), "senha": SENHA},
                     headers=_com_sessao(access, refresh))
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ativo"] is True and corpo["sessoes_encerradas"] is True

    # Tudo o que existia antes caiu, inclusive a sessão de quem trocou...
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 401
    assert _get(cliente, outro_access).status_code == 401
    assert _refresh(cliente, refresh).status_code == 401
    assert _refresh(cliente, outro_refresh).status_code == 401
    # ...mas a resposta trouxe uma sessão nova para este aparelho.
    assert _get(cliente, corpo["token"]).status_code == 200
    r = _refresh(cliente, corpo["refresh_token"])
    assert r.status_code == 200, r.text
    assert _get(cliente, r.json()["token"]).status_code == 200


def test_desativar_o_2fa_derruba_as_outras_sessoes_e_reemite_a_atual(cliente):
    """Pela interface a troca de autenticador é desativar + reativar: o access
    emitido antes não pode seguir valendo, mas quem desativou continua logado."""
    access, refresh = _login(cliente)
    outro_access, outro_refresh = _login(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret, _ = _ativar(cliente, H)
    # Primeira ativação não derruba: o access ainda vale.
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 200

    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30), "senha": SENHA},
                     headers=_com_sessao(access, refresh))
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ativo"] is False and corpo["sessoes_encerradas"] is True

    assert cliente.get("/api/auth/mfa", headers=H).status_code == 401
    assert _get(cliente, outro_access).status_code == 401
    assert _refresh(cliente, refresh).status_code == 401
    assert _refresh(cliente, outro_refresh).status_code == 401
    assert _get(cliente, corpo["token"]).status_code == 200
    assert _refresh(cliente, corpo["refresh_token"]).status_code == 200


def test_access_roubado_sem_o_refresh_da_sessao_nao_ganha_sessao_nova(cliente):
    """Access + código TOTP não bastam para ficar dono da conta: sem o refresh da
    sessão atual a resposta não leva token algum — mesmo com Origin nativa forjada —
    e todas as sessões, a do atacante inclusive, ficam revogadas."""
    access, refresh = _login(cliente)
    secret, _ = _ativar(cliente, {"Authorization": f"Bearer {access}"})

    # NATIVO forjado (Origin capacitor://localhost), mas sem X-Refresh-Token.
    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30), "senha": SENHA},
                     headers={"Authorization": f"Bearer {access}", **NATIVO})
    assert r.status_code == 200, r.text
    assert r.json() == {"ativo": False, "sessoes_encerradas": True}
    assert "set-cookie" not in r.headers

    assert _get(cliente, access).status_code == 401
    assert _refresh(cliente, refresh).status_code == 401


def test_refresh_forjado_ou_de_sessao_revogada_nao_vale_como_prova(cliente):
    access, refresh = _login(cliente)
    secret, _ = _ativar(cliente, {"Authorization": f"Bearer {access}"})
    # Refresh assinado com a chave certa, mas de um jti que nunca existiu.
    forjado = jwt.encode({"sub": "dono", "type": "refresh", "ver": 0, "jti": "x" * 32,
                          "exp": int(time.time()) + 600}, segredos.secret_key(), algorithm="HS256")

    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30), "senha": SENHA},
                     headers=_com_sessao(access, forjado))
    assert r.status_code == 200, r.text
    assert "token" not in r.json()


def test_codigo_totp_repetido_em_desativar_e_recusado(cliente):
    """O mesmo anti-replay do login: um código já gasto (aqui, no login) não vale
    para desativar o 2FA dentro da janela."""
    access, refresh = _login(cliente)
    secret, _ = _ativar(cliente, {"Authorization": f"Bearer {access}"})
    codigo = pyotp.TOTP(secret).at(time.time() + 30)
    r = cliente.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": codigo}, headers=NATIVO)
    assert r.status_code == 200, r.text

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": codigo, "senha": SENHA},
                     headers=_com_sessao(access, refresh))
    assert r.status_code == 400
    assert cliente.get("/api/auth/mfa", headers={"Authorization": f"Bearer {access}"}).json()["ativo"] is True


def test_sexta_tentativa_de_desativar_no_minuto_e_429(cliente):
    """Adivinhar o código de 6 dígitos com um access roubado precisa de limite de taxa."""
    access, _ = _login(cliente)
    H = {"Authorization": f"Bearer {access}"}
    _ativar(cliente, H)
    auth.limiter.reset()
    auth.limiter.enabled = True
    try:
        codigos = [cliente.post("/api/auth/mfa/desativar", json={"codigo": "000000", "senha": SENHA}, headers=H).status_code
                   for _ in range(6)]
    finally:
        auth.limiter.reset()
        auth.limiter.enabled = False
    assert codigos == [400] * 5 + [429]


def test_reemissao_na_web_usa_so_o_cookie_httponly(cliente):
    """Sem origem nativa o refresh não vai no JSON: só no cookie, como no login."""
    r = cliente.post("/api/auth/login", json={"senha": SENHA})
    assert r.status_code == 200, r.text
    H = {"Authorization": f"Bearer {r.json()['token']}"}
    secret, _ = _ativar(cliente, H)
    antigo = cliente.cookies.get(auth.COOKIE_NOME)

    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30), "senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    assert "refresh_token" not in r.json()
    assert "httponly" in r.headers["set-cookie"].lower()
    novo = cliente.cookies.get(auth.COOKIE_NOME)
    assert novo and novo != antigo
    # O cookie novo renova a sessão sem login (o `_get` limpa os cookies: vem depois).
    r2 = cliente.post("/api/auth/refresh")
    assert r2.status_code == 200, r2.text
    assert _get(cliente, r.json()["token"]).status_code == 200


def test_na_web_sem_o_cookie_da_sessao_nao_ha_reemissao(cliente):
    r = cliente.post("/api/auth/login", json={"senha": SENHA})
    H = {"Authorization": f"Bearer {r.json()['token']}"}
    secret, _ = _ativar(cliente, H)
    cliente.cookies.clear()  # atacante com o access, sem o cookie httpOnly

    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30), "senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json() == {"ativo": False, "sessoes_encerradas": True}
    assert auth.COOKIE_NOME not in cliente.cookies


def test_access_sem_exp_e_recusado(cliente):
    """Access assinado com a chave certa mas sem expiração valeria para sempre."""
    _login(cliente)
    from app.db import connect
    db = connect()
    ver = auth._refresh_version(db)
    db.close()
    eterno = jwt.encode({"sub": "dono", "type": "access", "ver": ver}, segredos.secret_key(), algorithm="HS256")
    assert _get(cliente, eterno).status_code == 401
