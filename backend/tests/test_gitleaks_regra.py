"""A regra `fincontrol-token-integracao` do `.gitleaks.toml` casa um token de verdade e só ele."""

import re
import secrets
import tomllib
from pathlib import Path

from app.token_integracao import gerar_token

CONFIG = Path(__file__).resolve().parents[2] / ".gitleaks.toml"


def regra():
    dados = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    return next(r for r in dados["rules"] if r["id"] == "fincontrol-token-integracao")


def test_a_regra_existe_com_palavra_chave_e_descricao():
    r = regra()
    assert r["keywords"] == ["fcint_"]
    assert r["description"]
    # A regra antiga (generic-api-key) e a exceção do updater continuam onde estavam.
    dados = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    assert dados["extend"]["useDefault"] is True
    generica = next(r for r in dados["rules"] if r["id"] == "generic-api-key")
    assert generica["allowlists"]


def test_casa_um_token_gerado_na_hora():
    padrao = re.compile(regra()["regex"])
    for _ in range(50):
        token = gerar_token()
        assert padrao.search(f'TOKEN="{token}"'), token
        assert padrao.search("fcint_" + secrets.token_urlsafe(32))


def test_nao_casa_o_marcador_da_documentacao_nem_prefixo_curto():
    padrao = re.compile(regra()["regex"])
    assert not padrao.search("Authorization: Bearer fcint_<token>")
    assert not padrao.search("fcint_" + "a" * 42)
    assert not padrao.search("fcint_")
    assert not padrao.search("fcint_" + "a" * 20 + " " + "a" * 30)
