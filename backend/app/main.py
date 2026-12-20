import asyncio
import contextlib
import logging
import os
import re

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded

from . import lembretes, segredos
from .auth import COOKIE_SECURE, IS_PROD, MODO_DESKTOP, limiter, require_auth
from .auth import router as auth_router
from .db import connect, migrate
from .desktop_guard import DesktopGuard, origens_desktop
from .util import ConflitoDeVersao
from .versao import VERSAO
from .routers import analises, anexos, busca, calendario, categorias, compromissos, contas_bancarias, contas_fixas, dashboard, entradas, ia, importador, lote, metas, orcamentos, push, regras, transferencias, variaveis

_log = logging.getLogger("uvicorn.error")
_HEX64 = re.compile(r"[0-9a-fA-F]{64}")


def _validar_desktop() -> None:
    """Modo desktop: sem segredos próprios e token de sessão, não sobe (fail closed)."""
    snap = segredos.atual()
    problemas = []
    if snap.secret_key == segredos.SECRET_KEY_DEFAULT or len(snap.secret_key) < 32:
        problemas.append("FINCONTROL_SECRET_KEY ausente, curta (<32) ou igual ao default")
    if not snap.chave_fernet:
        problemas.append("FINCONTROL_FERNET_KEY ausente")
    if not _HEX64.fullmatch(snap.token_desktop or ""):
        problemas.append("FINCONTROL_DESKTOP_TOKEN ausente ou fora de 64 hex")
    porta = snap.porta_desktop or ""
    if not porta.isdigit() or not 1 <= int(porta) <= 65535:
        problemas.append("FINCONTROL_PORTA ausente ou fora de 1–65535")
    if problemas:
        raise RuntimeError("Configuração do modo desktop inválida: " + "; ".join(problemas))


def _validar_ambiente() -> None:
    """Falha rápido em produção se os segredos forem os defaults inseguros.

    Sem isto, um .env incompleto sobe o app com um SECRET_KEY público (do repo),
    permitindo forjar JWTs válidos e burlar senha+2FA. Ver deploy/README.md.
    """
    snap = segredos.atual()
    tem_fernet = bool(snap.chave_fernet)
    if MODO_DESKTOP:
        _validar_desktop()
    if IS_PROD:
        problemas = []
        if snap.secret_key == segredos.SECRET_KEY_DEFAULT or len(snap.secret_key) < 32:
            problemas.append("FINCONTROL_SECRET_KEY ausente, curta (<32) ou igual ao default")
        if not tem_fernet:
            problemas.append("FINCONTROL_FERNET_KEY ausente (obrigatória em produção)")
        if not COOKIE_SECURE:
            problemas.append("FINCONTROL_COOKIE_SECURE deve ser 1 em produção (HTTPS)")
        if problemas:
            raise RuntimeError(
                "Configuração de produção inválida — corrija o backend/.env: "
                + "; ".join(problemas)
            )
    elif snap.secret_key == segredos.SECRET_KEY_DEFAULT and not tem_fernet:
        _log.warning(
            "Rodando com SECRET_KEY de desenvolvimento (público). OK para dev local; "
            "em produção defina FINCONTROL_ENV=production, FINCONTROL_SECRET_KEY e FINCONTROL_FERNET_KEY."
        )


segredos.carregar()  # retrato dos segredos: sobrevive à limpeza do ambiente do desktop
_validar_ambiente()  # valida os segredos ANTES de tocar no banco
migrate()


def _avisar_se_sem_conta() -> None:
    """Banco sem conta em produção = instância sem dono: crie via setup_user.

    O /api/auth/cadastro web está bloqueado em produção (403) — sem a conta, o
    app sobe mas ninguém consegue entrar até o setup via SSH. Ver deploy/README.md."""
    if not IS_PROD:
        return
    db = connect()
    try:
        tem_conta = db.execute("SELECT 1 FROM config WHERE chave = 'senha_hash'").fetchone()
    finally:
        db.close()
    if not tem_conta:
        _log.warning(
            "NENHUMA CONTA CONFIGURADA: crie via 'python -m app.setup_user' — "
            "o /api/auth/cadastro web está bloqueado em produção (403)."
        )


_avisar_se_sem_conta()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Sobe o agendador de lembretes junto com o app (e o encerra junto)."""
    tarefa = asyncio.create_task(lembretes.agendador()) if lembretes.agendador_habilitado() else None
    try:
        yield
    finally:
        if tarefa:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa


# Em produção e no app desktop o schema/docs da API não ficam expostos.
app = FastAPI(
    title="FinControl API", version=VERSAO, lifespan=lifespan,
    **({"docs_url": None, "redoc_url": None, "openapi_url": None} if IS_PROD or MODO_DESKTOP else {}),
)

# Rate limiting (slowapi) — protege o login de brute force.
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def _limite_excedido(_req, exc: RateLimitExceeded):
    """429 em português e no formato `detail` que o front já exibe.

    O handler padrão do slowapi devolve `{"error": "Rate limit exceeded: 10 per 1
    minute"}`; o front só lê `detail` e mostrava o `statusText` ("Too Many Requests").
    `Retry-After` é a janela do limite que estourou (60 s nos de "/minute")."""
    try:
        espera = max(1, int(exc.limit.limit.get_expiry()))
    except (AttributeError, TypeError, ValueError):
        espera = 60
    return JSONResponse(
        status_code=429,
        content={"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."},
        headers={"Retry-After": str(espera)},
    )


@app.exception_handler(ConflitoDeVersao)
async def _conflito(_req, exc: ConflitoDeVersao):
    """409 com a versão atual junto: sem ela a tela só saberia dizer "deu erro",
    e o dono teria que descobrir sozinho o que mudou."""
    return JSONResponse(
        status_code=409,
        content={"detail": "Este item foi alterado em outro aparelho. Recarregue para ver a versão atual.",
                 "atualizado_em": exc.atual},
    )

# O multipart é parseado (e derramado para disco) ANTES das dependências de auth
# do FastAPI — sem este teto, um anônimo encheria o disco via /api/anexos. O Caddy
# impõe o mesmo limite na borda (request_body); este cobre o modo sem Caddy (macOS).
LIMITE_CORPO_BYTES = 25 * 1024 * 1024
_CORPO_413 = b'{"detail":"Corpo da requisi\\u00e7\\u00e3o excede 25 MB"}'


class LimiteCorpo:
    """Teto de bytes no corpo da requisição (ASGI puro).

    O content-length é só a checagem barata: ele não existe em Transfer-Encoding:
    chunked, e sozinho deixaria passar um upload sem tamanho declarado. Por isso os
    bytes também são contados conforme chegam, cortando a leitura ao estourar — do
    contrário o parser seguiria derramando o corpo inteiro para o disco.
    """

    def __init__(self, app, limite: int) -> None:
        self.app = app
        self.limite = limite

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        declarado = next((v for k, v in scope["headers"] if k == b"content-length"), b"")
        if declarado.isdigit() and int(declarado) > self.limite:
            return await self._responder_413(send)

        estado = {"lidos": 0, "estourou": False, "respondido": False}

        async def receive_contando():
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                estado["lidos"] += len(mensagem.get("body", b""))
                if estado["lidos"] > self.limite:
                    estado["estourou"] = True
                    return {"type": "http.disconnect"}
            return mensagem

        async def send_filtrando(mensagem):
            # Estourado, a resposta que o app produziria (erro de parse, 500 do
            # disconnect) é descartada em favor de um 413 honesto.
            if not estado["estourou"]:
                return await send(mensagem)
            if estado["respondido"] or mensagem["type"] != "http.response.start":
                return
            estado["respondido"] = True
            await self._responder_413(send)

        try:
            await self.app(scope, receive_contando, send_filtrando)
        except Exception:
            # O disconnect forçado costuma virar ClientDisconnect no parser.
            if not estado["estourou"] or estado["respondido"]:
                raise
            estado["respondido"] = True
            await self._responder_413(send)

    @staticmethod
    async def _responder_413(send) -> None:
        await send({
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(_CORPO_413)).encode()),
            ],
        })
        await send({"type": "http.response.body", "body": _CORPO_413})


app.add_middleware(LimiteCorpo, limite=LIMITE_CORPO_BYTES)

# CORS. No web o frontend é servido pelo mesmo host (Caddy) e CORS é dispensável;
# quem precisa dele são os apps Capacitor, cujo WebView tem origem própria.
#
# Essas origens são SEMPRE permitidas, e não um default que a configuração
# sobrescreve. O motivo é uma pegadinha que custava o login inteiro do celular:
# `os.environ.get(chave, default)` só usa o default quando a variável está
# AUSENTE — e o deploy/.env.example entregava `FINCONTROL_CORS_ORIGINS=` vazio,
# que é presente. A lista virava [], o web seguia funcionando (same-origin) e
# parecia tudo no ar, enquanto iPhone e Android não passavam nem do login: todo
# request leva `X-Client: native`, que força preflight, e o preflight voltava 400.
#
# São as origens dos apps do próprio dono — não há cenário em que ele queira
# bloqueá-las e ainda assim usar os apps. A variável de ambiente ACRESCENTA
# origens (é como o .env.example sempre a descreveu), em vez de substituí-las.
ORIGENS_NATIVAS = (
    "capacitor://localhost",  # iOS/iPadOS
    "https://localhost",      # Android
    # Tauri 2 no macOS (WKWebView): confirmar o origin real no primeiro build —
    # se o preflight do Mac falhar, é aqui que se ajusta (ver etapa 2 do plano).
    "tauri://localhost",      # Tauri production (custom scheme)
    "https://tauri.localhost",  # Tauri production HTTPS fallback
    # Tauri 2 no Windows (WebView2): `useHttpsScheme` é false por padrão, então
    # o app é servido em http://tauri.localhost.
    "http://tauri.localhost",
)


def origens_cors(extras: str = "", producao: bool = True) -> list[str]:
    """Origens permitidas: as nativas, o dev server fora de produção, e os extras.

    Função (e não expressão solta no módulo) para que a composição seja testável
    sem depender do ambiente lido no import.
    """
    dev = () if producao else ("http://localhost:5173", "http://localhost:1420")  # Vite e Tauri dev servers
    return [*ORIGENS_NATIVAS, *dev, *(o.strip() for o in extras.split(",") if o.strip())]


class CorsPorOrigem:
    """CORS com credenciais só onde há cookie; as origens dos apps ficam sem.

    `https://localhost` (Android) é o origin de QUALQUER app Capacitor no aparelho,
    e `capacitor://localhost` o de qualquer app iOS: com `allow_credentials=True`,
    um app alheio instalado no mesmo celular leria respostas autenticadas pelo
    cookie. Os apps do dono usam Bearer + `X-Refresh-Token` (o cliente manda
    `credentials: "omit"`), então não precisam disso. O cookie httpOnly do web só
    trafega cross-origin nas origens extras (`FINCONTROL_CORS_ORIGINS`, dev server).

    O `CORSMiddleware` do Starlette tem um único `allow_credentials`; por isso são
    duas instâncias, escolhidas pelo `Origin` (uma só não distingue origens, e duas
    empilhadas fariam a de fora recusar o preflight das origens da de dentro).
    """

    def __init__(self, app, nativas: tuple[str, ...], credenciadas: list[str]):
        base = {"allow_methods": ["*"], "allow_headers": ["*"]}
        self._nativas = frozenset(nativas)
        self._sem_cookie = CORSMiddleware(app, allow_origins=list(nativas), allow_credentials=False, **base)
        self._com_cookie = CORSMiddleware(app, allow_origins=credenciadas, allow_credentials=True, **base)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and Headers(scope=scope).get("origin") in self._nativas:
            await self._sem_cookie(scope, receive, send)
        else:
            await self._com_cookie(scope, receive, send)


# Headers que o WebView do app desktop manda (CORS sem curinga nem credenciais).
HEADERS_DESKTOP = (
    "X-FinControl-Token", "X-FinControl-Nonce", "X-Refresh-Token", "X-Client",
    "If-Match", "Authorization", "Content-Type",
)

if MODO_DESKTOP:
    # Guarda (Host, Origin, token) POR DENTRO do CORS: o preflight não leva headers
    # customizados e é respondido pelo CORS; o pedido real passa pela guarda. Token e
    # porta são lidos aqui, no import: o desktop.py apaga o token do ambiente depois.
    _desktop_dev = os.environ.get("FINCONTROL_DESKTOP_DEV") == "1"
    app.add_middleware(
        DesktopGuard,
        token=os.environ["FINCONTROL_DESKTOP_TOKEN"],
        porta=int(os.environ["FINCONTROL_PORTA"]),
        dev=_desktop_dev,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origens_desktop(_desktop_dev),
        allow_credentials=False,  # sem cookie no desktop: o refresh vai no X-Refresh-Token
        allow_methods=["*"],
        allow_headers=list(HEADERS_DESKTOP),
    )
else:
    app.add_middleware(
        CorsPorOrigem,
        nativas=ORIGENS_NATIVAS,
        credenciadas=[o for o in origens_cors(os.environ.get("FINCONTROL_CORS_ORIGINS", ""), IS_PROD)
                      if o not in ORIGENS_NATIVAS],
    )

# Rotas de servidor ficam fora do app desktop (404): passkey (rpId do domínio), push
# (VAPID) e calendário (feed .ics público, autenticado só pelo token na URL).
ROTAS_SO_SERVIDOR = (calendario.router, push.router)

app.include_router(auth_router, prefix="/api")
if not MODO_DESKTOP:
    # Import só aqui: o backend embutido (desktop e Android) não precisa do `webauthn`, e o
    # Android nem o instala (pede cryptography>=49; o Chaquopy só tem a 42.0.8).
    from .webauthn_routes import router as webauthn_router

    app.include_router(webauthn_router, prefix="/api")
for r in (categorias.router, contas_fixas.router, contas_bancarias.router, transferencias.router, variaveis.router, entradas.router, metas.router, compromissos.router, dashboard.router, analises.router, busca.router, orcamentos.router, regras.router, lote.router, anexos.router, calendario.router, ia.router, push.router, importador.router):
    if MODO_DESKTOP and r in ROTAS_SO_SERVIDOR:
        continue
    app.include_router(r, prefix="/api", dependencies=[Depends(require_auth)])

# Feed .ics é público (autenticado só pelo token secreto na URL) — fora do require_auth e do /api.
if not MODO_DESKTOP:
    app.include_router(calendario.feed_router)


@app.get("/api/health")
def health():
    return {"ok": True}


# A versão fica atrás do login, e o /health continua devolvendo só `ok`. Saber o
# que está no ar é uma pergunta de operação, que quem opera responde logado; para
# a internet o número seria só a impressão digital de qual código está rodando.
@app.get("/api/versao", dependencies=[Depends(require_auth)])
def versao():
    return {"versao": VERSAO}


# Serve o frontend buildado quando frontend/dist existe (app nativo macOS e teste
# local sem Caddy; em produção o Caddy serve o dist diretamente — deploy/Caddyfile).
# Registrado por último: o feed .ics e o /api têm precedência por ordem de registro.
# No app desktop quem serve o frontend é a casca Tauri: o backend só responde a API.
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
# Guard em dist/assets (não só dist/): um build interrompido deixaria o dist
# parcial e o StaticFiles levantaria RuntimeError no boot (restart loop).
if not MODO_DESKTOP and (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    # Shell do PWA nunca deve ser cacheado (aponta para os bundles com hash, esses
    # sim cacheáveis) — sem isto a WKWebView do app nativo pode reter o shell antigo.
    SEM_CACHE = {"Cache-Control": "no-cache"}
    ARQUIVOS_SEM_CACHE = {"sw.js", "registerSW.js", "manifest.webmanifest"}

    @app.get("/{caminho:path}", include_in_schema=False)
    def spa(caminho: str):
        if caminho.startswith("api/"):
            raise HTTPException(404)
        arquivo = (DIST / caminho).resolve()
        if caminho and arquivo.is_file() and arquivo.is_relative_to(DIST):
            sem_cache = arquivo.suffix == ".html" or arquivo.name in ARQUIVOS_SEM_CACHE
            return FileResponse(arquivo, headers=SEM_CACHE if sem_cache else None)
        return FileResponse(DIST / "index.html", headers=SEM_CACHE)
