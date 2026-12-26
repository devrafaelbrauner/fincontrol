"""`/auth/status` e o login sem conta não revelam o dono em produção (SEC-07).

Em produção o status é constante e o login sem conta devolve o mesmo 401 de senha
errada, depois de uma verificação Argon2 de isca (sem oráculo de tempo nem o 503
que anuncia "sem dono"). Fora de produção (dev, desktop, Android) o status segue
honesto, porque o fluxo de criar a conta depende dele.

`IS_PROD` é constante de import: os testes a trocam com `monkeypatch.setattr`.
"""
from app import auth
from app.db import connect

from .conftest import SENHA

GENERICO = {"detail": "E-mail ou senha incorretos"}


def _sem_conta():
    db = connect()
    db.execute("DELETE FROM config WHERE chave = 'senha_hash'")
    db.commit()
    db.close()


class _EspiaoPh:
    """Embrulho de teste: `PasswordHasher` usa `__slots__`, então se troca o objeto inteiro."""

    def __init__(self, real):
        self._real = real
        self.verificacoes = 0

    def verify(self, *args, **kwargs):
        self.verificacoes += 1
        return self._real.verify(*args, **kwargs)

    def hash(self, *args, **kwargs):
        return self._real.hash(*args, **kwargs)


def test_status_em_producao_e_identico_com_e_sem_conta(cliente, monkeypatch):
    monkeypatch.setattr(auth, "IS_PROD", True)
    com_conta = cliente.get("/api/auth/status")
    _sem_conta()
    sem_conta = cliente.get("/api/auth/status")

    assert com_conta.status_code == sem_conta.status_code == 200
    assert com_conta.json() == sem_conta.json() == {"configurado": True}
    assert set(sem_conta.json()) == {"configurado"}


def test_status_fora_de_producao_segue_honesto(cliente, monkeypatch):
    monkeypatch.setattr(auth, "IS_PROD", False)
    assert cliente.get("/api/auth/status").json() == {"configurado": True}
    _sem_conta()
    assert cliente.get("/api/auth/status").json() == {"configurado": False}


def test_login_sem_conta_em_producao_e_401_generico_com_uma_verificacao_de_isca(cliente, monkeypatch):
    monkeypatch.setattr(auth, "IS_PROD", True)
    _sem_conta()
    espiao = _EspiaoPh(auth.ph)
    monkeypatch.setattr(auth, "ph", espiao)

    r = cliente.post("/api/auth/login", json={"senha": "qualquer-coisa-123"})

    assert r.status_code == 401, r.text
    assert r.json() == GENERICO
    assert espiao.verificacoes == 1


def test_login_com_conta_e_senha_errada_em_producao_tem_o_mesmo_401(cliente, monkeypatch):
    monkeypatch.setattr(auth, "IS_PROD", True)

    r = cliente.post("/api/auth/login", json={"senha": "errada-12345!"})

    assert r.status_code == 401, r.text
    assert r.json() == GENERICO


def test_login_sem_conta_fora_de_producao_segue_503_informativo(cliente, monkeypatch):
    monkeypatch.setattr(auth, "IS_PROD", False)
    _sem_conta()

    r = cliente.post("/api/auth/login", json={"senha": SENHA})

    assert r.status_code == 503, r.text
    assert "setup_user" in r.json()["detail"]
