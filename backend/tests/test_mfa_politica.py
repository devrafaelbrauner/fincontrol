"""Fluxo `/auth/mfa/*` e a política de desativação (SEC-01).

Desativar o MFA exige a senha atual E o TOTP vigente. Quem só tem uma sessão
roubada não tem a senha: o erro de senha é 403 (um 401 o frontend leria como
"sessão expirada" e derrubaria o dono), o erro de código é 400, e a senha é
conferida ANTES do TOTP: um erro de senha não queima o código do dono e quem só
tem a sessão não usa o 400 como oráculo do código.
"""
import time

import pyotp
import pytest
from cryptography.fernet import Fernet

from app import auth, cripto, totp_segredo
from app.db import connect

from .conftest import SENHA

NATIVO = {"X-Client": "native", "Origin": "capacitor://localhost"}
MENSAGEM_429 = "Muitas tentativas. Aguarde um minuto e tente de novo."


def _entrar(c):
    r = c.post("/api/auth/login", json={"senha": SENHA}, headers=NATIVO)
    assert r.status_code == 200, r.text
    c.cookies.clear()
    return r.json()["token"], r.json()["refresh_token"]


def _sessao(access, refresh):
    return {"Authorization": f"Bearer {access}", **NATIVO, "X-Refresh-Token": refresh}


def _ativar(c, headers):
    secret = c.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=headers).json()["secret"]
    r = c.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now(), "senha": SENHA}, headers=headers)
    assert r.status_code == 200, r.text
    return secret


def _proximo(secret):
    """Código da janela seguinte: distinto do consumido na ativação."""
    return pyotp.TOTP(secret).at(time.time() + 30)


def _mfa_ativo(c, headers):
    r = c.get("/api/auth/mfa", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["ativo"]


def _slot_existe():
    db = connect()
    try:
        return totp_segredo.existe(db)
    finally:
        db.close()


def test_fluxo_completo_iniciar_confirmar_status_desativar(cliente):
    access, refresh = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    assert _mfa_ativo(cliente, H) is False

    secret = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H).json()["secret"]
    assert _mfa_ativo(cliente, H) is False  # só pendente: ainda não exige nada
    r = cliente.post("/api/auth/mfa/confirmar", json={"codigo": pyotp.TOTP(secret).now(), "senha": SENHA}, headers=H)
    assert r.status_code == 200 and r.json() == {"ativo": True}
    assert _mfa_ativo(cliente, H) is True

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": _proximo(secret), "senha": SENHA},
                     headers=_sessao(access, refresh))
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ativo"] is False
    assert _slot_existe() is False
    # A sessão reemitida para este aparelho enxerga o MFA desligado.
    assert _mfa_ativo(cliente, {"Authorization": f"Bearer {corpo['token']}"}) is False


def test_sem_senha_e_403_e_o_mfa_continua_ativo(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": _proximo(secret)}, headers=H)

    assert r.status_code == 403, r.text
    assert _slot_existe() is True
    assert _mfa_ativo(cliente, H) is True  # a sessão não caiu


def test_senha_errada_e_403_nunca_401(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": _proximo(secret), "senha": "errada-12345!"},
                     headers=H)

    assert r.status_code == 403, r.text
    assert r.status_code != 401
    assert _slot_existe() is True
    assert _mfa_ativo(cliente, H) is True


def test_senha_errada_vence_codigo_errado_e_a_senha_e_conferida_primeiro(cliente):
    """Com senha E código errados a resposta é 403: sem a senha, quem tem só a sessão
    nem descobre se o código estava certo (400 seria o oráculo do TOTP)."""
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    _ativar(cliente, H)

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": "000000", "senha": "errada-12345!"}, headers=H)

    assert r.status_code == 403, r.text
    assert _slot_existe() is True


def test_senha_certa_e_codigo_errado_e_400(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)
    errado = "000000" if _proximo(secret) != "000000" else "111111"

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": errado, "senha": SENHA}, headers=H)

    assert r.status_code == 400, r.text
    assert _slot_existe() is True
    assert _mfa_ativo(cliente, H) is True


def test_codigo_ja_usado_e_400_mesmo_com_a_senha_certa(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)
    codigo = _proximo(secret)
    # Gasta o código num login com MFA (anti-replay compartilhado).
    r = cliente.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": codigo}, headers=NATIVO)
    assert r.status_code == 200, r.text

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": codigo, "senha": SENHA}, headers=H)

    assert r.status_code == 400, r.text
    assert _slot_existe() is True


def test_codigo_nao_e_consumido_quando_a_senha_falha(cliente):
    """Senha antes do TOTP: o erro de senha não queima o código; o mesmo código funciona depois."""
    access, refresh = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)
    codigo = _proximo(secret)

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": codigo, "senha": "errada-12345!"}, headers=H)
    assert r.status_code == 403, r.text

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": codigo, "senha": SENHA},
                     headers=_sessao(access, refresh))
    assert r.status_code == 200, r.text
    assert r.json()["ativo"] is False
    assert _slot_existe() is False


def test_sexta_tentativa_de_desativar_e_429(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    _ativar(cliente, H)
    auth.limiter.reset()
    auth.limiter.enabled = True
    try:
        respostas = [cliente.post("/api/auth/mfa/desativar", json={"codigo": "000000", "senha": SENHA},
                                  headers=H) for _ in range(6)]
    finally:
        auth.limiter.reset()
        auth.limiter.enabled = False
    assert [r.status_code for r in respostas] == [400] * 5 + [429]
    assert respostas[-1].json() == {"detail": MENSAGEM_429}
    assert respostas[-1].headers["Retry-After"] == "60"


def test_sem_mfa_ativo_desativar_nao_exige_nada(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": "000000"}, headers=H)

    assert r.status_code == 200 and r.json() == {"ativo": False}


def test_slot_ilegivel_com_a_senha_certa_e_503_nunca_200(cliente, monkeypatch):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = _ativar(cliente, H)
    monkeypatch.setattr(cripto, "chave_mestra", lambda: Fernet.generate_key())

    r = cliente.post("/api/auth/mfa/desativar", json={"codigo": _proximo(secret), "senha": SENHA}, headers=H)

    assert r.status_code == 503, r.text
    assert _slot_existe() is True


# --- Primeira ativação: a sessão sozinha não basta ---------------------------

@pytest.mark.parametrize("prova", [{}, {"senha": ""}, {"senha": "errada-12345!"}, {"codigo_totp": "123456"}])
def test_primeira_ativacao_sem_senha_certa_e_403(cliente, prova):
    """Sessão roubada não liga o MFA do atacante. 403, nunca 401."""
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    r = cliente.post("/api/auth/mfa/iniciar", json=prova, headers=H)
    assert r.status_code == 403, r.text
    assert "senha" in r.json()["detail"]
    db = connect()
    assert totp_segredo.existe(db, pendente=True) is False
    db.close()


@pytest.mark.parametrize("prova", [{}, {"senha": "errada-12345!"}])
def test_primeira_confirmacao_sem_senha_certa_e_403(cliente, prova):
    """Mesmo com um pendente gerado pelo dono, confirmar exige a senha."""
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H).json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar",
                     json={"codigo": pyotp.TOTP(secret).now(), **prova}, headers=H)
    assert r.status_code == 403, r.text
    assert _mfa_ativo(cliente, H) is False


# --- Só 6 dígitos ASCII: o pyotp normaliza (NFKC) e o anti-replay não ---------

def _largos(codigo: str) -> str:
    """Dígitos de largura total: o pyotp os aceita como os ASCII."""
    return codigo.translate(str.maketrans("0123456789", "".join(chr(0xFF10 + i) for i in range(10))))


def _semear_mfa() -> str:
    secret = pyotp.random_base32()
    db = connect()
    totp_segredo.gravar(db, secret)
    db.commit()
    db.close()
    return secret


def test_codigo_usado_nao_repete_em_digitos_de_largura_total(cliente):
    codigo = pyotp.TOTP(_semear_mfa()).now()
    r = cliente.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": codigo})
    assert r.status_code == 200, r.text
    r = cliente.post("/api/auth/login", json={"senha": SENHA, "codigo_totp": _largos(codigo)})
    assert r.status_code == 401, r.text
    assert r.json()["detail"] == "Código incorreto — confira o app autenticador"


@pytest.mark.parametrize("rota,corpo,status", [
    ("mfa/iniciar", lambda c: {"codigo_totp": c}, 403),
    ("mfa/confirmar", lambda c: {"codigo": "000000", "codigo_totp": c}, 403),
    ("mfa/desativar", lambda c: {"codigo": c, "senha": SENHA}, 400),
    ("webauthn/register/begin", lambda c: {"senha": SENHA, "codigo_totp": c}, 403),
])
def test_codigo_em_largura_total_e_recusado_em_toda_rota(cliente, rota, corpo, status):
    access, _ = _entrar(cliente)
    codigo = pyotp.TOTP(_semear_mfa()).now()
    r = cliente.post(f"/api/auth/{rota}", json=corpo(_largos(codigo)),
                     headers={"Authorization": f"Bearer {access}"})
    assert r.status_code == status, r.text


def test_confirmar_recusa_codigo_do_pendente_em_largura_total(cliente):
    access, _ = _entrar(cliente)
    H = {"Authorization": f"Bearer {access}"}
    secret = cliente.post("/api/auth/mfa/iniciar", json={"senha": SENHA}, headers=H).json()["secret"]
    r = cliente.post("/api/auth/mfa/confirmar",
                     json={"codigo": _largos(pyotp.TOTP(secret).now()), "senha": SENHA}, headers=H)
    assert r.status_code == 400, r.text
