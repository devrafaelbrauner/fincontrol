"""O token de integração vale só nas duas rotas de integração, e só elas valem com o token.

A garantia de escopo é o isolamento: o router de integração fica fora de `require_auth` e as
rotas do dono ficam fora do `require_token_integracao`. Aqui isso é VARRIDO, rota por rota, de
`app.routes` (via `iter_route_contexts`: `app.routes` sozinho não enxerga os routers incluídos
nesta versão do FastAPI), de três jeitos que falham sozinhos se alguém acrescentar uma rota que
aceite o token ou uma rota pública nova: por comportamento (o token não abre nada), por estrutura
(nenhuma dependência de rota do dono é a do token) e por texto (só os módulos da integração
citam o token).

`PUBLICAS` é uma lista FECHADA: rota que responde sem credencial tem de estar nela, por revisão.
Dados inventados; os tokens nascem na fixture.
"""

import re
from pathlib import Path

import pytest
from fastapi.routing import iter_route_contexts

from app import token_integracao
from app.db import connect
from app.main import app

from .conftest import limpar_movimento

VENC = "/api/integracao/v1/vencimentos"
PAG = "/api/integracao/v1/pagamentos"
PREFIXO = "/api/integracao/"

# Rotas que respondem sem credencial POR DESENHO (login, status, feed com segredo na URL, docs).
# Acrescentar uma aqui é uma decisão de segurança: o teste existe para obrigar a decisão.
PUBLICAS = frozenset({
    ("POST", "/api/auth/cadastro"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/status"),
    ("POST", "/api/auth/webauthn/login/begin"),
    ("POST", "/api/auth/webauthn/login/finish"),
    ("GET", "/api/auth/webauthn/status"),
    ("GET", "/api/health"),
    ("GET", "/calendar/{token}.ics"),
    ("GET", "/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/openapi.json"),
    ("GET", "/redoc"),
})

# Rotas do dono que conferem a sessão DENTRO do handler, depois de validar o corpo: sem um corpo
# válido a resposta é 422 e a varredura nunca chegaria à conferência de credencial.
CORPOS = {
    ("PATCH", "/api/auth/webauthn/credenciais/{cred_id}"): {"nome": "Passkey de teste"},
    ("POST", "/api/auth/webauthn/register/finish"): {"token": "x", "credencial": {}},
}


def _rotas() -> set[tuple[str, str]]:
    return {(m, c.path) for c in iter_route_contexts(app.routes) for m in (c.methods or ()) if m not in ("HEAD", "OPTIONS")}


def _concreto(caminho: str) -> str:
    return re.sub(r"\{[^}]*\}", "1", caminho)


def _pedir(cliente, metodo, caminho, **cabecalhos):
    return cliente.request(metodo, _concreto(caminho), headers=cabecalhos, json=CORPOS.get((metodo, caminho), {}))


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


def _novo(db, nome, escopos):
    token = token_integracao.criar(db, nome, escopos)
    db.commit()
    return token


@pytest.fixture
def tok(db):
    return _novo(db, "Jarvis de teste", ["leitura", "pagar"])


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- só duas rotas ----------

def test_so_duas_rotas_sob_integracao():
    sob = sorted((m, p) for m, p in _rotas() if p.startswith(PREFIXO))
    assert sob == [("GET", VENC), ("POST", PAG)]


def test_a_varredura_enxerga_o_app_inteiro():
    """Sanidade: se a varredura não visse os routers incluídos, todo teste abaixo passaria vazio."""
    rotas = _rotas()
    assert ("GET", "/api/vencimentos") in rotas and ("POST", "/api/compromissos/{compromisso_id}/pagamentos") in rotas
    assert len(rotas) > 100


# ---------- o token não abre nada além das duas rotas ----------

def test_o_token_valido_e_recusado_com_401_em_toda_rota_que_nao_e_de_integracao(cliente, tok):
    fora = sorted(r for r in _rotas() if not r[1].startswith(PREFIXO) and r not in PUBLICAS)
    assert fora, "a varredura não achou rota nenhuma"

    nao_recusadas = [(m, p, _pedir(cliente, m, p, **bearer(tok)).status_code) for m, p in fora
                     if _pedir(cliente, m, p, **bearer(tok)).status_code != 401]

    assert nao_recusadas == [], f"o token fcint_ foi aceito, ou a rota não confere credencial: {nao_recusadas}"


def test_a_lista_de_publicas_e_fechada(cliente):
    """Sem credencial, toda rota fora da lista responde 401; uma rota pública nova falha aqui."""
    rotas = _rotas()
    assert PUBLICAS <= rotas, f"rota pública que sumiu (tire da lista): {sorted(PUBLICAS - rotas)}"
    fora = sorted(r for r in rotas if not r[1].startswith(PREFIXO) and r not in PUBLICAS)

    nao_401 = [(m, p, _pedir(cliente, m, p).status_code) for m, p in fora if _pedir(cliente, m, p).status_code != 401]

    assert nao_401 == [], f"rota que responde sem credencial e não está em PUBLICAS: {nao_401}"


def test_nenhuma_rota_do_dono_depende_do_token_de_integracao():
    """Por estrutura: a dependência do token só aparece nas duas rotas de integração."""
    def chamadas(dependente):
        for sub in dependente.dependencies:
            yield getattr(sub.call, "__qualname__", "")
            yield from chamadas(sub)

    # Rotas que não são `APIRoute` (docs, estáticos) não têm dependências para olhar.
    com_dependencias = [c for c in iter_route_contexts(app.routes) if getattr(c.route, "dependant", None)]
    assert len(com_dependencias) > 100  # sanidade: a estrutura é mesmo percorrida
    com_token = sorted((c.path, m) for c in com_dependencias for m in (c.methods or ())
                       if any(q.startswith("require_token_integracao") for q in chamadas(c.route.dependant)))

    assert com_token == [(PAG, "POST"), (VENC, "GET")]


def test_so_os_modulos_da_integracao_citam_o_token():
    """Por texto: uma rota nova que consulte `tokens_integracao` por conta própria também falha."""
    raiz = Path(__file__).resolve().parents[1] / "app"
    permitido = {
        "tokens_integracao": {"token_integracao.py", "routers/integracao.py"},
        "require_token_integracao": {"routers/integracao.py"},
        "hash_token": {"token_integracao.py", "routers/integracao.py"},
    }
    achados = {}
    for arquivo in raiz.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        relativo = arquivo.relative_to(raiz).as_posix()
        for termo, onde in permitido.items():
            if termo in texto and relativo not in onde:
                achados.setdefault(termo, []).append(relativo)
    assert achados == {}


# ---------- o JWT do dono e as credenciais ruins não abrem as rotas de integração ----------

def test_jwt_do_dono_e_cabecalho_ausente_dao_401_nas_duas_rotas(autenticado, tok):
    jwt = autenticado.headers["Authorization"]
    corpo = {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 100}
    chave = {"Idempotency-Key": "chave-0001"}

    assert autenticado.get(VENC).status_code == 401  # o cliente já leva o JWT do dono
    assert autenticado.post(PAG, json=corpo, headers=chave).status_code == 401
    del autenticado.headers["Authorization"]
    assert autenticado.get(VENC).status_code == 401
    assert autenticado.post(PAG, json=corpo, headers=chave).status_code == 401
    assert autenticado.get(VENC, headers={"Authorization": jwt}).status_code == 401
    # O JWT do dono segue valendo nas rotas dele: o isolamento não o derrubou.
    assert autenticado.get("/api/vencimentos?dias=7", headers={"Authorization": jwt}).status_code == 200


def test_token_revogado_e_401_nas_duas_rotas_na_mesma_hora(db, cliente, tok):
    corpo = {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 100}
    assert cliente.get(VENC, headers=bearer(tok)).status_code == 200

    assert token_integracao.revogar(db, "Jarvis de teste")
    db.commit()

    assert cliente.get(VENC, headers=bearer(tok)).status_code == 401
    assert cliente.post(PAG, json=corpo, headers={**bearer(tok), "Idempotency-Key": "chave-0001"}).status_code == 401


def test_escopo_leitura_nao_paga_e_escopo_pagar_nao_le(db, cliente):
    so_leitura = _novo(db, "Leitor de teste", ["leitura"])
    so_pagar = _novo(db, "Pagador de teste", ["pagar"])
    corpo = {"tipo": "compromisso", "compromisso_id": 1, "valor_esperado_cents": 100}

    assert cliente.post(PAG, json=corpo, headers={**bearer(so_leitura), "Idempotency-Key": "chave-0001"}).status_code == 403
    assert cliente.get(VENC, headers=bearer(so_pagar)).status_code == 403
    assert cliente.get(VENC, headers=bearer(so_leitura)).status_code == 200


def test_listar_nao_mostra_hash_e_o_revogado_continua_na_lista(db, tok):
    assert token_integracao.revogar(db, "Jarvis de teste")
    db.commit()

    linhas = token_integracao.listar(db)

    assert [l["nome"] for l in linhas] == ["Jarvis de teste"] and linhas[0]["revogado_em"] is not None
    assert not any("hash" in chave for chave in linhas[0])
    assert tok not in str(linhas) and token_integracao.hash_token(tok) not in str(linhas)
