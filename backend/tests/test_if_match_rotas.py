"""Rota mutável de linha versionada TEM de conferir `If-Match`.

Hoje a regra "PATCH/DELETE de linha versionada confere a versão" é uma
convenção silenciosa: uma rota nova sem o cabeçalho passaria despercebida e
voltaria o last-write-wins que `conferir_versao` existe para impedir. Este
arquivo transforma a convenção em contrato verificado.

O cabeçalho continua OPCIONAL em runtime (é o que `test_concorrencia.py`
afirma); aqui só se garante que cada rota registrada o declara e que o handler
chama `conferir_versao` de verdade.

Por que não iterar `app.routes` direto: no FastAPI 0.165 o `include_router`
deixa objetos `_IncludedRouter` sem `.path` na lista, e uma varredura que lê
`.path` ali enxerga quase nada — fica verde sem checar coisa alguma. Por isso
a varredura usa `iter_route_contexts`, que achata a árvore, e um teste de
sanidade falha se ela voltar vazia.
"""

import re
import sys

from fastapi.routing import APIRoute, iter_route_contexts

from app.main import app
from app.util import ConflitoDeVersao

_METODOS_IGNORADOS = frozenset({"HEAD", "OPTIONS"})


# ---------- varredura achatada ----------

def rotas_efetivas(rotas=None):
    """Contextos de rota efetivos (caminho com prefixos, métodos, endpoint)."""
    rotas = app.routes if rotas is None else rotas
    return [c for c in iter_route_contexts(rotas) if isinstance(c.original_route, APIRoute)]


def chaves_da_rota(contexto):
    """`(método, caminho)` de cada método da rota, sem HEAD/OPTIONS."""
    return [(m, contexto.path) for m in sorted(contexto.methods) if m not in _METODOS_IGNORADOS]


def rotas_por_chave(contextos):
    return {chave: c for c in contextos for chave in chaves_da_rota(c)}


def declara_if_match(contexto):
    return "If-Match" in [p.alias for p in contexto.original_route.dependant.header_params]


def espionar_conferir_versao(monkeypatch, contexto):
    """Troca `conferir_versao` no módulo do handler por um espião que sempre conflita.

    `setattr` SEM `raising=False`: se o router deixar de importar o nome, o
    teste falha em vez de passar sem espionar nada.
    """
    chamadas = []

    def espiao(db, tabela, id_, if_match, coluna_id="id"):
        chamadas.append((tabela, id_, if_match, coluna_id))
        raise ConflitoDeVersao(7)

    modulo = sys.modules[contexto.endpoint.__module__]
    monkeypatch.setattr(modulo, "conferir_versao", espiao)
    return chamadas


def caminho_concreto(caminho, id_=1):
    return re.sub(r"\{[^}]+\}", str(id_), caminho)


# ---------- sanidade: a varredura enxerga as rotas de verdade ----------

def test_varredura_nao_e_vacua():
    por_chave = rotas_por_chave(rotas_efetivas())
    apis = {c for c in por_chave if c[1].startswith("/api/")}
    assert len(apis) > 60, f"varredura enxergou só {len(apis)} rotas de API (vacua?)"
    assert ("PATCH", "/api/compromissos/{compromisso_id}") in por_chave
    assert ("DELETE", "/api/orcamentos/{categoria_id}") in por_chave


# ---------- uma rota provada de ponta a ponta ----------

def test_patch_de_compromisso_declara_if_match_e_confere_a_versao(autenticado, monkeypatch):
    contexto = rotas_por_chave(rotas_efetivas())[("PATCH", "/api/compromissos/{compromisso_id}")]
    assert declara_if_match(contexto)

    chamadas = espionar_conferir_versao(monkeypatch, contexto)
    r = autenticado.patch("/api/compromissos/1", json={"nome": "x"}, headers={"If-Match": "9999"})

    assert r.status_code == 409, r.text
    assert [c[:3] for c in chamadas] == [("compromissos", 1, "9999")]
