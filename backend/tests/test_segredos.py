"""Contrato do retrato de segredos (app/segredos.py).

Os segredos saem do `os.environ` uma vez, quando o boot chama `carregar()`, e
sobrevivem à limpeza do ambiente que o desktop/Android fazem antes de servir. Em
produção e nos modos embutidos o retrato falha fechado: sem ele (ou com chave
default/curta) nada é assinado — nunca recai na chave pública de desenvolvimento.
"""

import pytest

from app import cripto, segredos
from app.segredos import Segredos

CHAVE_BOA = "chave-de-teste-" + "0" * 40
VARIAVEIS = (
    "FINCONTROL_SECRET_KEY", "FINCONTROL_FERNET_KEY", "FINCONTROL_DESKTOP_TOKEN",
    "FINCONTROL_PORTA", "FINCONTROL_VAPID_PRIVATE",
)


@pytest.fixture(autouse=True)
def cache_isolado(monkeypatch):
    """O monkeypatch devolve o retrato real ao fim: o teste passa em qualquer ordem."""
    monkeypatch.setattr(segredos, "_cache", segredos._cache)


def _sem_cache(monkeypatch):
    monkeypatch.setattr(segredos, "_cache", None)


def _retrato(**campos):
    base = dict(secret_key=CHAVE_BOA, chave_fernet=None, token_desktop=None,
                porta_desktop=None, vapid_privada=None)
    return Segredos(**{**base, **campos})


def test_carregar_retrata_as_cinco_variaveis(monkeypatch):
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    monkeypatch.setenv("FINCONTROL_FERNET_KEY", "fernet-x")
    monkeypatch.setenv("FINCONTROL_DESKTOP_TOKEN", "a" * 64)
    monkeypatch.setenv("FINCONTROL_PORTA", "8765")
    monkeypatch.setenv("FINCONTROL_VAPID_PRIVATE", "vapid-x")

    retrato = segredos.carregar()

    assert retrato == Segredos(CHAVE_BOA, "fernet-x", "a" * 64, "8765", "vapid-x")
    assert segredos.atual() is retrato


def test_fernet_vazio_vira_none_e_secret_ausente_vira_default(monkeypatch):
    monkeypatch.setenv("FINCONTROL_FERNET_KEY", "")
    monkeypatch.delenv("FINCONTROL_SECRET_KEY", raising=False)

    retrato = segredos.carregar()

    assert retrato.chave_fernet is None
    assert retrato.secret_key == segredos.SECRET_KEY_DEFAULT


def test_retrato_sobrevive_a_limpeza_do_ambiente(monkeypatch):
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    monkeypatch.setenv("FINCONTROL_DESKTOP_TOKEN", "b" * 64)
    segredos.carregar()

    for nome in VARIAVEIS:
        monkeypatch.delenv(nome, raising=False)

    assert segredos.atual().secret_key == CHAVE_BOA
    assert segredos.atual().token_desktop == "b" * 64
    assert segredos.secret_key() == CHAVE_BOA


def test_dev_sem_retrato_carrega_sob_demanda(monkeypatch):
    monkeypatch.setenv("FINCONTROL_ENV", "dev")
    monkeypatch.delenv("FINCONTROL_MODO", raising=False)
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    _sem_cache(monkeypatch)

    assert segredos.atual().secret_key == CHAVE_BOA
    assert segredos._cache is not None


def test_dev_com_chave_default_nao_levanta(monkeypatch):
    monkeypatch.setenv("FINCONTROL_ENV", "dev")
    monkeypatch.delenv("FINCONTROL_MODO", raising=False)
    monkeypatch.setattr(segredos, "_cache", _retrato(secret_key=segredos.SECRET_KEY_DEFAULT))

    assert segredos.secret_key() == segredos.SECRET_KEY_DEFAULT


@pytest.mark.parametrize("variavel,valor", [
    ("FINCONTROL_ENV", "production"), ("FINCONTROL_ENV", "prod"),
    ("FINCONTROL_MODO", "desktop"), ("FINCONTROL_MODO", "android"),
])
def test_estrito_sem_retrato_falha_fechado(monkeypatch, variavel, valor):
    monkeypatch.setenv(variavel, valor)
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    _sem_cache(monkeypatch)

    with pytest.raises(RuntimeError):
        segredos.atual()
    with pytest.raises(RuntimeError):
        segredos.secret_key()
    assert segredos._cache is None  # não carregou "sem querer" do ambiente


@pytest.mark.parametrize("chave", [segredos.SECRET_KEY_DEFAULT, "s3gr3d0-c0rt0"])
def test_estrito_recusa_chave_default_ou_curta_mesmo_com_retrato(monkeypatch, chave):
    monkeypatch.setenv("FINCONTROL_ENV", "production")
    monkeypatch.setattr(segredos, "_cache", _retrato(secret_key=chave))

    with pytest.raises(RuntimeError) as erro:
        segredos.secret_key()

    assert "FINCONTROL_SECRET_KEY" in str(erro.value)
    assert chave not in str(erro.value)


def test_estrito_com_chave_boa_devolve_a_chave(monkeypatch):
    monkeypatch.setenv("FINCONTROL_MODO", "desktop")
    monkeypatch.setattr(segredos, "_cache", _retrato())

    assert segredos.secret_key() == CHAVE_BOA


def test_descartar_zera_o_retrato(monkeypatch):
    monkeypatch.setenv("FINCONTROL_ENV", "dev")
    monkeypatch.delenv("FINCONTROL_MODO", raising=False)
    segredos.carregar()
    segredos.descartar()
    assert segredos._cache is None


@pytest.mark.parametrize("env,modo,esperado", [
    ("production", "", True), ("prod", "", True), (" Production ", "", True),
    ("dev", "", False), ("", "", True), ("   ", "", True),
    ("dev", "desktop", True), ("dev", "android", True), ("dev", " Desktop ", True),
    ("dev", "outro", False), ("staging", "", False),
])
def test_modo_estrito(monkeypatch, env, modo, esperado):
    monkeypatch.setenv("FINCONTROL_ENV", env)
    monkeypatch.setenv("FINCONTROL_MODO", modo)
    assert segredos.modo_estrito() is esperado


@pytest.mark.parametrize("valor,esperado", [
    (None, None), ("", None), ("   ", None),
    (" Production ", "production"), ("DEV", "dev"), ("staging", "staging"),
])
def test_ambiente_normaliza_e_trata_ausente_como_none(monkeypatch, valor, esperado):
    if valor is None:
        monkeypatch.delenv("FINCONTROL_ENV", raising=False)
    else:
        monkeypatch.setenv("FINCONTROL_ENV", valor)
    assert segredos.ambiente() == esperado


def test_ambiente_ausente_sem_retrato_falha_fechado_em_vez_de_recair_em_dev(monkeypatch):
    monkeypatch.delenv("FINCONTROL_ENV", raising=False)
    monkeypatch.delenv("FINCONTROL_MODO", raising=False)
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    _sem_cache(monkeypatch)

    with pytest.raises(RuntimeError, match="inicializar"):
        segredos.atual()
    assert segredos._cache is None


def test_chave_mestra_sobrevive_a_limpeza_do_ambiente(monkeypatch):
    monkeypatch.setenv("FINCONTROL_ENV", "dev")
    monkeypatch.delenv("FINCONTROL_MODO", raising=False)
    monkeypatch.setenv("FINCONTROL_SECRET_KEY", CHAVE_BOA)
    monkeypatch.delenv("FINCONTROL_FERNET_KEY", raising=False)
    segredos.carregar()
    chave = cripto.chave_mestra()

    monkeypatch.delenv("FINCONTROL_SECRET_KEY")

    assert cripto.chave_mestra() == chave
    assert cripto.descriptografar(cripto.criptografar("sk-teste")) == "sk-teste"


def test_chave_mestra_so_deriva_e_nao_valida_o_valor(monkeypatch):
    """A recusa da chave default é do boot/`secret_key()`; a cifra só deriva do retrato."""
    monkeypatch.setenv("FINCONTROL_ENV", "production")
    monkeypatch.setattr(segredos, "_cache", _retrato(secret_key=segredos.SECRET_KEY_DEFAULT))

    assert cripto.chave_mestra()  # não levanta
