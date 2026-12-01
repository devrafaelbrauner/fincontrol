"""As origens dos apps Capacitor precisam passar no preflight.

Antes elas dependiam de `FINCONTROL_CORS_ORIGINS`, e o `deploy/.env.example`
entregava a variável VAZIA — que é diferente de ausente, então o default nunca
entrava e a lista virava []. O web seguia funcionando (same-origin) e o deploy
parecia no ar, enquanto iPhone e Android não passavam do login: todo request leva
`X-Client: native`, que força preflight, e o preflight voltava 400.
"""

import pytest

from app.main import ORIGENS_NATIVAS, origens_cors


@pytest.mark.parametrize("origem", ORIGENS_NATIVAS)
def test_preflight_das_origens_nativas_passa(cliente, origem):
    r = cliente.options(
        "/api/auth/login",
        headers={
            "Origin": origem,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-client",
        },
    )
    assert r.status_code == 200, r.text
    assert r.headers.get("access-control-allow-origin") == origem
    # Origem de app nativo NÃO recebe credenciais: `https://localhost` é de qualquer
    # app Capacitor no aparelho. Os apps usam Bearer + X-Refresh-Token.
    assert "access-control-allow-credentials" not in r.headers


def _app_com_cors(credenciadas):
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient

    from app.main import CorsPorOrigem

    async def ola(_request):
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/", ola)], middleware=[
        Middleware(CorsPorOrigem, nativas=ORIGENS_NATIVAS, credenciadas=credenciadas)])
    return TestClient(app)


def test_credenciais_so_nas_origens_do_web_com_cookie():
    """O cookie httpOnly do web (origem extra) precisa de credenciais; o app não."""
    c = _app_com_cors(["https://front.exemplo.com"])
    web = c.get("/", headers={"Origin": "https://front.exemplo.com"})
    assert web.headers["access-control-allow-origin"] == "https://front.exemplo.com"
    assert web.headers["access-control-allow-credentials"] == "true"
    for origem in ORIGENS_NATIVAS:
        app_ = c.get("/", headers={"Origin": origem})
        assert app_.headers["access-control-allow-origin"] == origem
        assert "access-control-allow-credentials" not in app_.headers
    pre = c.options("/", headers={"Origin": "https://front.exemplo.com", "Access-Control-Request-Method": "GET"})
    assert pre.status_code == 200 and pre.headers["access-control-allow-credentials"] == "true"
    estranha = c.options("/", headers={"Origin": "https://x.example", "Access-Control-Request-Method": "GET"})
    assert estranha.status_code == 400


def test_origem_desconhecida_nao_e_liberada(cliente):
    r = cliente.options(
        "/api/auth/login",
        headers={
            "Origin": "https://site-do-atacante.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r.headers.get("access-control-allow-origin") is None


def test_ios_e_android_tem_origens_diferentes():
    """O .env.example trocava as duas, mandando `capacitor://localhost` para
    Android. São os defaults do Capacitor 8, um por plataforma. Também verifica
    as origens Tauri adicionadas."""
    assert "capacitor://localhost" in ORIGENS_NATIVAS  # iOS/iPadOS
    assert "https://localhost" in ORIGENS_NATIVAS      # Android
    assert "tauri://localhost" in ORIGENS_NATIVAS
    assert "https://tauri.localhost" in ORIGENS_NATIVAS
    assert "http://tauri.localhost" in ORIGENS_NATIVAS  # Tauri 2 no Windows (WebView2)


# ---------- composição da lista ----------

def test_variavel_vazia_nao_apaga_as_nativas():
    """O caso exato do .env.example: presente e vazia. Antes zerava a lista."""
    assert origens_cors("", producao=True) == list(ORIGENS_NATIVAS)


def test_extras_somam_em_vez_de_substituir():
    origens = origens_cors("https://outro-front.exemplo.com", producao=True)
    assert set(ORIGENS_NATIVAS) <= set(origens), "as nativas não podem sumir"
    assert "https://outro-front.exemplo.com" in origens


def test_extras_aceitam_lista_com_espacos_e_vazios():
    origens = origens_cors(" https://a.exemplo.com , ,https://b.exemplo.com ", producao=True)
    assert origens[len(ORIGENS_NATIVAS):] == ["https://a.exemplo.com", "https://b.exemplo.com"]


def test_dev_server_do_vite_so_fora_de_producao():
    assert "http://localhost:5173" in origens_cors(producao=False)
    assert "http://localhost:5173" not in origens_cors(producao=True)


def test_dev_server_do_tauri_so_fora_de_producao():
    """O `npm run macos` (Tauri dev) serve em :1420; nunca em produção."""
    assert "http://localhost:1420" in origens_cors(producao=False)
    assert "http://localhost:1420" not in origens_cors(producao=True)
