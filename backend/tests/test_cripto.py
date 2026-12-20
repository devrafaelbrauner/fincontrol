"""Teste direto de cripto.py: a cifra Fernet que guarda a chave da IA no banco.

Invariante: `descriptografar` nunca levanta — token ilegível (lixo, vazio ou
cifrado por outra master key) vira `None`, e quem chama trata como "sem chave".
A chave mestra sai do retrato de `segredos`, tirado pelo boot (o desktop apaga as
variáveis do ambiente logo depois); por isso os testes trocam `chave_mestra` com
monkeypatch em vez de mexer no ambiente.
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
    monkeypatch.setattr(cripto, "chave_mestra", lambda: Fernet.generate_key())
    assert cripto.descriptografar(token) is None


def test_master_key_usa_a_chave_fernet_explicita():
    chave = Fernet.generate_key().decode()
    assert cripto._master_key(chave, "irrelevante") == chave.encode()


def test_master_key_sem_chave_explicita_deriva_do_secret_key():
    segredo = "segredo-descartavel-de-teste"

    esperada = base64.urlsafe_b64encode(hashlib.sha256(segredo.encode()).digest())
    derivada = cripto._master_key(None, segredo)

    assert derivada == esperada
    Fernet(derivada)  # é uma chave Fernet válida: não levanta


def test_derivacao_da_chave_nao_mudou_dados_ja_cifrados_seguem_legiveis():
    # Valor da fórmula antiga (base64url(sha256(secret))) escrito literalmente: se a
    # derivação mudar, as chaves da IA já salvas no banco ficam ilegíveis.
    derivada = cripto._master_key(None, "segredo-fixo-da-regressao")
    assert derivada == b"0P3gMn5WdcszhIqMDvGMWjkEa_XYfxX65z9ZHztBYpY="
    token = Fernet(b"0P3gMn5WdcszhIqMDvGMWjkEa_XYfxX65z9ZHztBYpY=").encrypt(b"sk-antigo")
    assert Fernet(derivada).decrypt(token) == b"sk-antigo"
