"""Teste direto de cripto.py: a cifra Fernet que guarda a chave da IA no banco.

Invariante: `descriptografar` nunca levanta — token ilegível (lixo, vazio ou
cifrado por outra master key) vira `None`, e quem chama trata como "sem chave".
A `_MASTER_KEY` é resolvida uma vez, no import (o desktop apaga as variáveis do
ambiente logo depois); por isso os testes trocam o atributo do módulo com
monkeypatch em vez de recarregar o módulo.
"""

import base64
import hashlib

from cryptography.fernet import Fernet

from app import cripto


def test_ida_e_volta_devolve_o_texto_original():
    for texto in ("sk-teste-123", "açaí com café ☕ 🔐"):
        assert cripto.descriptografar(cripto.criptografar(texto)) == texto


def test_duas_cifragens_do_mesmo_texto_diferem_e_ambas_voltam_ao_original():
    a = cripto.criptografar("sk-teste-123")
    b = cripto.criptografar("sk-teste-123")
    assert a != b
    assert cripto.descriptografar(a) == "sk-teste-123"
    assert cripto.descriptografar(b) == "sk-teste-123"


def test_texto_cifrado_nao_contem_o_texto_claro():
    claro = "sk-or-v1-segredo-muito-especifico"
    assert claro not in cripto.criptografar(claro)


def test_token_invalido_ou_vazio_devolve_none_sem_levantar():
    assert cripto.descriptografar("lixo") is None
    assert cripto.descriptografar("") is None


def test_token_cifrado_com_outra_chave_devolve_none(monkeypatch):
    token = cripto.criptografar("sk-teste-123")
    monkeypatch.setattr(cripto, "_MASTER_KEY", Fernet.generate_key())
    assert cripto.descriptografar(token) is None


def test_master_key_usa_a_chave_fernet_explicita(monkeypatch):
    chave = Fernet.generate_key().decode()
    monkeypatch.setenv("FINCONTROL_FERNET_KEY", chave)
    assert cripto._master_key() == chave.encode()


def test_master_key_sem_chave_explicita_deriva_do_secret_key(monkeypatch):
    monkeypatch.delenv("FINCONTROL_FERNET_KEY", raising=False)
    segredo = "segredo-descartavel-de-teste"
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", segredo)

    esperada = base64.urlsafe_b64encode(hashlib.sha256(segredo.encode()).digest())
    derivada = cripto._master_key()

    assert derivada == esperada
    Fernet(derivada)  # é uma chave Fernet válida: não levanta
