"""Teste direto de setup_user.py: o único caminho de recuperação de acesso.

Roda por SSH, então não pode deixar o dono sem conta (cancelamento no meio não
altera nada), nem com a política de senha diferente da do app, nem com a sessão
antiga viva depois de redefinir senha/2FA. O que `refresh_version` vale após o
`main()` já é coberto em test_auth_sessoes; aqui se prova o efeito visível: o
refresh antigo é recusado por /auth/refresh.
"""

import re

import pytest
from argon2.exceptions import VerifyMismatchError

from app import auth, setup_user
from app.db import connect

from .conftest import SENHA

NOVA = "Valida-12345!"
NATIVO = {"X-Client": "native", "Origin": "capacitor://localhost"}


def _roteiro(monkeypatch, senhas, resposta_2fa="n"):
    """Troca getpass pela lista `senhas` (em ordem) e input pela resposta do 2FA."""
    it = iter(senhas)
    monkeypatch.setattr(setup_user.getpass, "getpass", lambda *a, **k: next(it))
    monkeypatch.setattr("builtins.input", lambda *a, **k: resposta_2fa)


def _config(chave):
    db = connect()
    try:
        return auth.config_get(db, chave)
    finally:
        db.close()


def test_insiste_ate_a_senha_ser_valida(monkeypatch, capsys):
    _roteiro(monkeypatch, ["curta1!", "SemNumero!!!!!", NOVA, NOVA])

    assert setup_user._pedir_senha() == NOVA

    saida = capsys.readouterr().out
    assert "A senha precisa de pelo menos 12 caracteres" in saida
    assert "A senha precisa de pelo menos um número" in saida


def test_confirmacao_diferente_pede_de_novo(monkeypatch, capsys):
    _roteiro(monkeypatch, [NOVA, "Outra-12345!", NOVA, NOVA])

    assert setup_user._pedir_senha() == NOVA

    assert "As senhas não conferem. Tente de novo." in capsys.readouterr().out


def test_main_grava_um_hash_que_o_app_aceita(monkeypatch):
    _roteiro(monkeypatch, [NOVA, NOVA], "n")

    setup_user.main()

    hash_novo = _config("senha_hash")
    assert auth.ph.verify(hash_novo, NOVA)
    with pytest.raises(VerifyMismatchError):
        auth.ph.verify(hash_novo, SENHA)


def test_2fa_ativado_grava_o_segredo_e_imprime_a_uri(monkeypatch, capsys):
    _roteiro(monkeypatch, [NOVA, NOVA], "S")

    setup_user.main()

    segredo = _config("totp_secret")
    assert segredo
    uri = re.search(r"otpauth://totp/FinControl:dono\?secret=([A-Z2-7]+)&issuer=FinControl", capsys.readouterr().out)
    assert uri, "a URI otpauth não foi impressa"
    assert uri.group(1) == segredo


def test_2fa_desativado_apaga_o_segredo_antigo(monkeypatch, capsys):
    db = connect()
    auth._config_set(db, "totp_secret", "JBSWY3DPEHPK3PXP")
    db.commit()
    db.close()
    _roteiro(monkeypatch, [NOVA, NOVA], "n")

    setup_user.main()

    assert _config("totp_secret") is None
    assert "2FA desativado." in capsys.readouterr().out


def test_sessoes_abertas_deixam_de_valer(cliente, monkeypatch):
    r = cliente.post("/api/auth/login", json={"senha": SENHA}, headers=NATIVO)
    assert r.status_code == 200, r.text
    refresh_antigo = r.json()["refresh_token"]
    cliente.cookies.clear()  # o endpoint prefere o cookie ao header
    # Controle: a sessão existe antes do setup_user (o /refresh a rotacionaria, então confere na tabela).
    db = connect()
    assert db.execute("SELECT COUNT(*) n FROM refresh_tokens").fetchone()["n"] == 1
    db.close()

    _roteiro(monkeypatch, [NOVA, NOVA], "n")
    setup_user.main()

    resposta = cliente.post("/api/auth/refresh", headers={**NATIVO, "X-Refresh-Token": refresh_antigo})
    assert resposta.status_code == 401


@pytest.mark.parametrize("interrupcao", [KeyboardInterrupt, EOFError])
def test_cancelar_sai_sem_alterar_nada(monkeypatch, interrupcao):
    def _cancela(*a, **k):
        raise interrupcao

    monkeypatch.setattr(setup_user.getpass, "getpass", _cancela)

    with pytest.raises(SystemExit) as exc:
        setup_user.main()

    assert "Cancelado — nada foi alterado." in str(exc.value.code)
    assert auth.ph.verify(_config("senha_hash"), SENHA)
