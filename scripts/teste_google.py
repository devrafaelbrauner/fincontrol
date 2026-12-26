#!/usr/bin/env python3
"""Teste descartável: a autorização do Google dura mais de 7 dias?

Será removido ao fim da etapa 1B. Só usa a biblioteca padrão.

    python3 scripts/teste_google.py autorizar
    python3 scripts/teste_google.py ensaio
    python3 scripts/teste_google.py verificar

Nunca imprime token, segredo nem código de autorização.
"""

import base64
import hashlib
import json
import os
import secrets
import sys
import tempfile
import time
import webbrowser
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen

ARQUIVO_CLIENTE = Path.home() / ".fincontrol-google-cliente.json"
ARQUIVO_TOKEN = Path.home() / ".fincontrol-google-teste.json"

URL_AUTORIZACAO = "https://accounts.google.com/o/oauth2/v2/auth"
URL_TOKEN = "https://oauth2.googleapis.com/token"
AGENDA = "https://www.googleapis.com/calendar/v3"
TAREFAS = "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks"

PERMISSOES = (
    "https://www.googleapis.com/auth/calendar.app.created",
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/tasks",
)

ESPERA_DO_RETORNO = 300  # segundos


class Falha(Exception):
    """Erro com frase pronta para mostrar ao dono."""


class ErroGoogle(Falha):
    def __init__(self, status, codigo, detalhe):
        super().__init__(f"{codigo}: {detalhe}" if detalhe else codigo)
        self.status = status
        self.codigo = codigo


def chamar(metodo, url, *, token=None, corpo=None, formulario=None):
    """Faz a chamada e devolve o JSON da resposta ({} se vier vazia)."""
    cabecalhos = {}
    dados = None
    if token:
        cabecalhos["Authorization"] = f"Bearer {token}"
    if corpo is not None:
        cabecalhos["Content-Type"] = "application/json"
        dados = json.dumps(corpo).encode()
    if formulario is not None:
        cabecalhos["Content-Type"] = "application/x-www-form-urlencoded"
        dados = urlencode(formulario).encode()
    pedido = Request(url, data=dados, headers=cabecalhos, method=metodo)
    try:
        with urlopen(pedido, timeout=30) as resposta:
            conteudo = resposta.read()
    except HTTPError as erro:
        raise erro_do_google(erro) from None
    except (URLError, TimeoutError, ConnectionError):
        raise Falha("sem resposta do Google. Confira a internet.") from None
    return json.loads(conteudo) if conteudo else {}


def erro_do_google(erro):
    """Aproveita só o código e a descrição; o resto da resposta é descartado."""
    codigo, detalhe = f"HTTP {erro.code}", ""
    try:
        corpo = json.loads(erro.read())
        if isinstance(corpo["error"], dict):  # APIs de agenda e tarefas
            detalhe = corpo["error"].get("message", "")
        else:  # endpoint de token
            codigo = corpo["error"]
            detalhe = corpo.get("error_description", "")
    except (ValueError, KeyError, TypeError):
        pass
    return ErroGoogle(erro.code, codigo, detalhe)


def ler_cliente():
    try:
        cliente = json.loads(ARQUIVO_CLIENTE.read_text())["installed"]
        return {
            "client_id": cliente["client_id"],
            "client_secret": cliente["client_secret"],
        }
    except FileNotFoundError:
        raise Falha(f"não achei o cliente OAuth em {ARQUIVO_CLIENTE}.") from None
    except (ValueError, KeyError, TypeError):
        raise Falha(
            f"{ARQUIVO_CLIENTE} não é um cliente do tipo 'App para computador'."
        ) from None


def ler_token():
    try:
        salvo = json.loads(ARQUIVO_TOKEN.read_text())
        return salvo["refresh_token"], datetime.fromisoformat(salvo["autorizado_em"])
    except FileNotFoundError:
        raise Falha("ainda não há autorização. Rode 'autorizar' primeiro.") from None
    except (ValueError, KeyError, TypeError):
        raise Falha(f"{ARQUIVO_TOKEN} está corrompido. Rode 'autorizar'.") from None


def gravar_token(refresh_token):
    # mkstemp cria o arquivo já com 0600; o replace troca o antigo de uma vez.
    descritor, temporario = tempfile.mkstemp(
        dir=ARQUIVO_TOKEN.parent, prefix=ARQUIVO_TOKEN.name
    )
    try:
        with os.fdopen(descritor, "w") as arquivo:
            json.dump(
                {
                    "refresh_token": refresh_token,
                    "autorizado_em": datetime.now(timezone.utc).isoformat(),
                },
                arquivo,
            )
        os.replace(temporario, ARQUIVO_TOKEN)
    finally:
        Path(temporario).unlink(missing_ok=True)


class Retorno(BaseHTTPRequestHandler):
    # Uma conexão aberta e muda (pré-conexão do navegador) não trava a espera.
    timeout = 5

    def do_GET(self):
        partes = urlsplit(self.path)
        parametros = {k: v[0] for k, v in parse_qs(partes.query).items()}
        state = parametros.get("state", "").encode()
        if (
            partes.path != "/"
            or not secrets.compare_digest(state, self.server.state.encode())
            or not (parametros.get("code") or parametros.get("error"))
        ):
            self.responder(400, "Pedido ignorado.")
            return
        self.server.parametros = parametros
        self.responder(200, "Pode fechar esta aba e voltar ao terminal.")

    def responder(self, status, texto):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(texto.encode())

    def log_message(self, format, *args):
        pass  # o log padrão mostraria o código de autorização


class Servidor(HTTPServer):
    def __init__(self, state):
        super().__init__(("127.0.0.1", 0), Retorno)
        self.state = state
        self.parametros = None
        self.timeout = 1

    def handle_error(self, request, client_address):
        pass  # sem traceback de conexão interrompida


def autorizar():
    cliente = ler_cliente()
    state = secrets.token_urlsafe(32)
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest())

    with Servidor(state) as servidor:
        redirecionamento = f"http://127.0.0.1:{servidor.server_port}"
        url = URL_AUTORIZACAO + "?" + urlencode(
            {
                "client_id": cliente["client_id"],
                "redirect_uri": redirecionamento,
                "response_type": "code",
                "scope": " ".join(PERMISSOES),
                "state": state,
                "code_challenge": desafio.rstrip(b"=").decode(),
                "code_challenge_method": "S256",
                "access_type": "offline",
                "prompt": "consent",
            }
        )
        print("Abrindo o navegador para autorizar...", flush=True)
        if not webbrowser.open(url):
            print(f"Abra este endereço no navegador:\n{url}", flush=True)
        limite = time.monotonic() + ESPERA_DO_RETORNO
        while servidor.parametros is None:
            if time.monotonic() > limite:
                raise Falha("o navegador não retornou a tempo. Tente de novo.")
            servidor.handle_request()
        parametros = servidor.parametros

    if "error" in parametros:
        raise Falha(f"o Google não autorizou: {parametros['error']}")

    resposta = chamar(
        "POST",
        URL_TOKEN,
        formulario={
            **cliente,
            "grant_type": "authorization_code",
            "code": parametros["code"],
            "code_verifier": verificador,
            "redirect_uri": redirecionamento,
        },
    )
    faltando = set(PERMISSOES) - set(resposta.get("scope", "").split())
    if faltando:
        raise Falha(
            "faltaram permissões (marque todas na tela do Google): "
            + ", ".join(sorted(faltando))
        )
    if "refresh_token" not in resposta:
        raise Falha("o Google não devolveu a autorização permanente.")
    gravar_token(resposta["refresh_token"])
    print(f"OK: autorização gravada em {ARQUIVO_TOKEN}")


def renovar(refresh_token):
    resposta = chamar(
        "POST",
        URL_TOKEN,
        formulario={
            **ler_cliente(),
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
    )
    return resposta["access_token"]


def verificar():
    refresh_token, autorizado_em = ler_token()
    dias = (datetime.now(timezone.utc) - autorizado_em).days
    try:
        renovar(refresh_token)
    except ErroGoogle as erro:
        # Só invalid_grant é expiração; outra falha não pode decidir o teste.
        if erro.codigo != "invalid_grant":
            raise
        print(f"EXPIROU após {dias} dias: {erro}")
        sys.exit(1)
    print(f"OK: autorização válida há {dias} dias")


def ensaio():
    token = renovar(ler_token()[0])

    def passo(nome, metodo, url, corpo=None):
        try:
            resposta = chamar(metodo, url, token=token, corpo=corpo)
        except Falha as erro:
            raise Falha(f"{nome}: {erro}") from None
        print(f"OK: {nome}", flush=True)
        return resposta

    calendario = passo(
        "criar calendário", "POST", f"{AGENDA}/calendars", {"summary": "FinControl teste"}
    )
    url_calendario = f"{AGENDA}/calendars/{quote(calendario['id'], safe='')}"
    # O finally evita deixar lixo na conta quando um passo do meio falha.
    try:
        inicio = datetime.now().astimezone().replace(microsecond=0) + timedelta(days=1)
        evento = passo(
            "criar evento",
            "POST",
            f"{url_calendario}/events",
            {
                "summary": "Evento de teste",
                "start": {"dateTime": inicio.isoformat()},
                "end": {"dateTime": (inicio + timedelta(hours=1)).isoformat()},
            },
        )
        url_evento = f"{url_calendario}/events/{quote(evento['id'], safe='')}"
        passo("ler evento", "GET", url_evento)
        passo("apagar evento", "DELETE", url_evento)

        tarefa = passo(
            "criar tarefa",
            "POST",
            TAREFAS,
            {"title": "Tarefa de teste", "due": f"{date.today()}T00:00:00.000Z"},
        )
        url_tarefa = f"{TAREFAS}/{quote(tarefa['id'], safe='')}"
        try:
            passo("ler tarefa", "GET", url_tarefa)
        finally:
            passo("apagar tarefa", "DELETE", url_tarefa)
    finally:
        passo("apagar calendário", "DELETE", url_calendario)


def main():
    comandos = {"autorizar": autorizar, "verificar": verificar, "ensaio": ensaio}
    if len(sys.argv) != 2 or sys.argv[1] not in comandos:
        sys.exit(f"Uso: python3 {sys.argv[0]} {'|'.join(comandos)}")
    try:
        comandos[sys.argv[1]]()
    except Falha as erro:
        sys.exit(f"Erro: {erro}")
    except KeyboardInterrupt:
        sys.exit("Interrompido.")
    except Exception as erro:
        # Só o tipo: a mensagem original pode carregar dado sensível.
        sys.exit(f"Erro inesperado: {type(erro).__name__}")


if __name__ == "__main__":
    main()
