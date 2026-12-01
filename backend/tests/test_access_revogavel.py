"""Access token revogável: a sessão encerrada não vale mais 30 minutos depois.

O JWT de acesso carrega a versão de sessão (`ver`, a mesma dos refresh tokens).
Quem revoga as sessões — logout global, reuso de refresh, troca de 2FA — precisa
derrubar também os access já emitidos, senão o aparelho perdido segue entrando.
"""
import time

import jwt
import pyotp

from app import auth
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
                        auth.SECRET_KEY, algorithm="HS256")
    assert _get(cliente, antigo).status_code == 401
    novo = _refresh(cliente, refresh).json()["token"]
    assert _get(cliente, novo).status_code == 200


def test_trocar_o_autenticador_derruba_o_access_mas_a_primeira_ativacao_nao(cliente):
    access, _ = _login(cliente)
    H = {"Authorization": f"Bearer {access}"}

    # Primeira ativação (não havia secret): ninguém é derrubado.
    secret = cliente.post("/api/auth/mfa/iniciar", json={}, headers=H).json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now()}, headers=H)
    assert r.status_code == 200, r.text
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 200

    # Troca: exige o código vigente e encerra as sessões abertas.
    r = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    novo = r.json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar",
                     json={"codigo": pyotp.TOTP(novo).now(), "senha": SENHA}, headers=H)
    assert r.status_code == 200, r.text
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 401


def test_desativar_e_reativar_o_2fa_derruba_o_access_antigo(cliente):
    """Pela interface a troca de autenticador é desativar + reativar: o access
    emitido antes não pode seguir valendo."""
    access, refresh = _login(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = cliente.post("/api/auth/mfa/iniciar", json={}, headers=H).json()["secret"]
    assert cliente.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now()},
                        headers=H).status_code == 200
    # Primeira ativação não derruba: o access ainda vale.
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 200

    r = cliente.post("/api/auth/mfa/desativar",
                     json={"codigo": pyotp.TOTP(secret).at(time.time() + 30)}, headers=H)
    assert r.status_code == 200, r.text
    assert cliente.get("/api/auth/mfa", headers=H).status_code == 401
    assert _refresh(cliente, refresh).status_code == 401


def test_access_sem_exp_e_recusado(cliente):
    """Access assinado com a chave certa mas sem expiração valeria para sempre."""
    _login(cliente)
    from app.db import connect
    db = connect()
    ver = auth._refresh_version(db)
    db.close()
    eterno = jwt.encode({"sub": "dono", "type": "access", "ver": ver}, auth.SECRET_KEY, algorithm="HS256")
    assert _get(cliente, eterno).status_code == 401
