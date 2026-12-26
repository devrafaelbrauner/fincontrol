"""Boot do backend do APK Android (`app.android.iniciar`), no host.

`iniciar` roda num processo filho (como no app, uma vez por processo: o `app.main` deste
processo de teste é o da VPS). O teste faz o papel da casca: sorteia o token e o manda junto
com os segredos; o filho devolve só a porta e imprime numa linha o que só se vê de dentro dele.
O teste confere: porta livre só em 127.0.0.1, `/api/health` pronto e com a prova HMAC do token
da casca, 401 sem o token, a Origin do Capacitor aceita pela guarda (`FINCONTROL_MODO=android`,
sem remendo no `android.py`) e outra recusada, segredos fora do `os.environ`, `webauthn` não
importado e a 2ª chamada recusada. EOF no stdin encerra o filho. Uma falha antes do `pronto`
(prazo estourado ou uvicorn morto) solta a porta e não deixa thread de pé.

Ciclo de vida (S2): banco existente passa pelo `quick_check` e, com migração pendente, é
copiado em `backups/` antes de migrar; banco danificado não migra, não copia e não sobe
(`BancoCorrompido`, que a casca mostra no `falhou`); migração que quebra no meio não deixa nada
e a cópia fica. Com a conta criada, as rotas só de servidor (passkey, push, calendário e o feed
`.ics`) dão 404 e o `/abrir` devolve o caminho do anexo em `uploads/`.
"""

import contextlib
import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import urllib.request

import pytest

from app import android
from app.desktop import EntradaInvalida
from app.versao import VERSAO
from tests.test_desktop_boot import (
    BACKEND, MIGRATIONS, PRAZO_PRONTO, _banco_antigo, _ip_fora_do_loopback, _linha, _migracoes_em, _segredos, pedir,
)

ORIGEM_CAPACITOR = "https://localhost"

FILHO = """
import json, os, sys
from app import android, desktop, desktop_guard

porta = android.iniciar(sys.argv[1], sys.stdin.readline())
try:
    android.iniciar(sys.argv[1], sys.stdin.readline())
    segunda = "aceita"
except RuntimeError:
    segunda = "recusada"
print(json.dumps({
    "porta": porta,
    "modo": os.environ.get("FINCONTROL_MODO"),
    "origens_desktop": list(desktop_guard.ORIGENS_DESKTOP),
    "segredos_no_ambiente": sorted(k for k in desktop.SEGREDOS_ENV if k in os.environ),
    "webauthn": sorted(m for m in sys.modules if m.split(".")[0] == "webauthn" or m == "app.webauthn_routes"),
    "segunda": segunda,
}), flush=True)
sys.stdin.read()
"""

# Um uvicorn.Server que nunca chega ao `started`: "morre" (a thread acaba) ou "nunca_sobe"
# (preso até o `should_exit`). O import real do `app.main` e o `inicializar()` não são o assunto aqui.
FILHO_FALHA = """
import json, os, socket, sys, threading, time, types
import uvicorn
from app import android, desktop

class Servidor:
    def __init__(self, config):
        self.started = False
        self.should_exit = False

    def run(self, sockets):
        Servidor.socket = sockets[0]
        Servidor.porta = sockets[0].getsockname()[1]
        while sys.argv[2] == "nunca_sobe" and not self.should_exit:
            time.sleep(0.01)

uvicorn.Server = Servidor
android.PRAZO_PRONTO = 0.5
falso = types.ModuleType("app.main")
falso.app = None
sys.modules["app.main"] = falso
falso_boot = types.ModuleType("app.inicializacao")
falso_boot.inicializar = lambda: None
sys.modules["app.inicializacao"] = falso_boot
try:
    android.iniciar(sys.argv[1], sys.stdin.readline())
    erro = None
except (RuntimeError, TimeoutError) as e:
    erro = type(e).__name__
fim = time.monotonic() + 2
while time.monotonic() < fim and any(t.name == "fincontrol-backend" for t in threading.enumerate()):
    time.sleep(0.01)
outro = socket.socket()
try:
    outro.bind(("127.0.0.1", Servidor.porta))
    porta_livre = True
except OSError:
    porta_livre = False
finally:
    outro.close()
try:
    android.iniciar(sys.argv[1], sys.stdin.readline())
    segunda = "aceita"
except RuntimeError:
    segunda = "recusada"
print(json.dumps({
    "erro": erro,
    "socket_fechado": Servidor.socket.fileno() == -1,
    "porta_livre": porta_livre,
    "thread_viva": any(t.name == "fincontrol-backend" for t in threading.enumerate()),
    "segredos_no_ambiente": sorted(k for k in desktop.SEGREDOS_ENV if k in os.environ),
    "segunda": segunda,
}), flush=True)
"""


@contextlib.contextmanager
def _filho(script: str, dados, entrada: bytes, *args: str):
    """Roda `script` num filho e devolve a 1ª linha da saída (JSON e bruta) e o arquivo do stderr."""
    erros_em = dados.parent / f"stderr-{dados.name}.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")}
    with open(erros_em, "wb") as erros:
        proc = subprocess.Popen(
            [sys.executable, "-c", script, str(dados), *args], cwd=BACKEND, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=erros,
        )
    saida: queue.Queue[bytes] = queue.Queue()
    leitor = threading.Thread(target=lambda: saida.put(proc.stdout.readline()), daemon=True)
    try:
        proc.stdin.write(entrada)
        proc.stdin.flush()
        leitor.start()
        try:
            bruto = saida.get(timeout=PRAZO_PRONTO)
        except queue.Empty:
            bruto = b""
        if not bruto:
            proc.kill()
            pytest.fail("o filho não respondeu:\n" + erros_em.read_text("utf-8", "replace"))
        yield json.loads(bruto), bruto.decode(), erros_em
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
        if leitor.is_alive():
            leitor.join(timeout=5)
        proc.stdout.close()


@pytest.fixture(scope="module")
def no_ar(tmp_path_factory):
    segredos = _segredos()  # o token é da casca (aqui, do teste), não do Python
    dados = tmp_path_factory.mktemp("android-boot") / "dados"
    with _filho(FILHO, dados, _linha(segredos) * 2) as (info, saida, stderr):
        yield {**info, "token": segredos["token"], "saida": saida, "dados": dados, "stderr": stderr}


def test_devolve_so_a_porta_livre(no_ar):
    assert isinstance(no_ar["porta"], int)
    assert 1 <= no_ar["porta"] <= 65535
    with urllib.request.urlopen(f"http://127.0.0.1:{no_ar['porta']}/api/health", timeout=2) as r:
        assert r.status == 200
        assert json.loads(r.read()) == {"ok": True}
    assert (no_ar["dados"] / "fincontrol.db").is_file()


def test_porta_nao_escuta_fora_do_loopback(no_ar):
    ip = _ip_fora_do_loopback()
    if ip is None:
        pytest.skip("nenhum IP local fora do loopback nesta máquina")
    with pytest.raises(OSError):
        socket.create_connection((ip, no_ar["porta"]), timeout=2).close()


def test_health_prova_o_token_da_casca(no_ar):
    nonce = secrets.token_hex(16)
    status, _, corpo = pedir(no_ar["porta"], "GET", "/api/health", {"X-FinControl-Nonce": nonce})
    assert status == 200
    esperado = hmac.new(no_ar["token"].encode(), f"{no_ar['porta']}:{nonce}".encode(), hashlib.sha256).hexdigest()
    assert json.loads(corpo) == {"ok": True, "prova": esperado}


def test_sem_token_401_e_com_o_token_da_casca_200(no_ar):
    status, _, corpo = pedir(no_ar["porta"], "GET", "/api/auth/status")
    assert (status, json.loads(corpo)) == (401, {"detail": "token_local"})
    status, _, corpo = pedir(no_ar["porta"], "GET", "/api/auth/status", {"X-FinControl-Token": secrets.token_hex(32)})
    assert (status, json.loads(corpo)) == (401, {"detail": "token_local"})
    status, _, corpo = pedir(no_ar["porta"], "GET", "/api/auth/status", {"X-FinControl-Token": no_ar["token"]})
    assert (status, json.loads(corpo)) == (200, {"configurado": False})


def test_host_origin_e_token_juntos(no_ar):
    """O S1a.1 no host: Host errado 400, Origin estranha 403, os três certos 200."""
    certos = {"X-FinControl-Token": no_ar["token"], "Origin": ORIGEM_CAPACITOR}
    porta = no_ar["porta"]
    status, _, corpo = pedir(porta, "GET", "/api/auth/status", {**certos, "Host": f"localhost:{porta}"})
    assert (status, json.loads(corpo)) == (400, {"detail": "host_invalido"})
    status, _, corpo = pedir(porta, "GET", "/api/auth/status", {**certos, "Origin": "https://exemplo.com"})
    assert (status, json.loads(corpo)) == (403, {"detail": "origem_invalida"})
    status, h, corpo = pedir(porta, "GET", "/api/auth/status", certos)
    assert (status, json.loads(corpo)) == (200, {"configurado": False})
    assert h.get("access-control-allow-origin") == ORIGEM_CAPACITOR


def test_origem_do_capacitor_decidida_pela_guarda(no_ar):
    # FINCONTROL_MODO=android liga a origem na guarda; o android.py não mexe mais na lista dela.
    assert no_ar["modo"] == "android"
    assert no_ar["origens_desktop"] == ["tauri://localhost", "http://tauri.localhost"]
    assert not hasattr(android, "ORIGEM_CAPACITOR")
    status, h, corpo = pedir(no_ar["porta"], "GET", "/api/health", {"Origin": ORIGEM_CAPACITOR})
    assert (status, json.loads(corpo)) == (200, {"ok": True})
    assert h.get("access-control-allow-origin") == ORIGEM_CAPACITOR
    status, h, corpo = pedir(no_ar["porta"], "GET", "/api/health", {"Origin": "https://exemplo.com"})
    assert (status, json.loads(corpo)) == (403, {"detail": "origem_invalida"})
    assert "access-control-allow-origin" not in h


def test_segredos_fora_do_ambiente_sem_webauthn_e_uma_vez_por_processo(no_ar):
    assert no_ar["segredos_no_ambiente"] == []
    assert no_ar["webauthn"] == []
    assert no_ar["segunda"] == "recusada"
    assert no_ar["token"] not in no_ar["saida"]
    assert no_ar["token"] not in no_ar["stderr"].read_text("utf-8", "replace")


@pytest.mark.parametrize(("como", "erro"), [("nunca_sobe", "TimeoutError"), ("morre", "RuntimeError")])
def test_falha_antes_do_pronto_solta_a_porta(tmp_path, como, erro):
    with _filho(FILHO_FALHA, tmp_path / "dados", _linha(_segredos()) * 2, como) as (info, _, _):
        assert info == {
            "erro": erro, "socket_fechado": True, "porta_livre": True, "thread_viva": False,
            "segredos_no_ambiente": [], "segunda": "recusada",
        }


def _sem(chave: str) -> dict[str, str]:
    return {k: v for k, v in _segredos().items() if k != chave}


@pytest.mark.parametrize("segredos", [
    "isto nao e json",
    json.dumps(["secret_key", "fernet_key", "token"]),
    json.dumps({"secret_key": secrets.token_hex(32)}),
    json.dumps(_sem("token")),
    json.dumps({**_segredos(), "extra": "valor-que-nao-pode-ecoar"}),
    json.dumps({**_segredos(), "secret_key": "curta"}),
    json.dumps({**_segredos(), "fernet_key": "nao-e-fernet"}),
    json.dumps({**_segredos(), "token": "0" * 63}),
    json.dumps({**_segredos(), "token": "g" * 64}),
    json.dumps({**_segredos(), "token": 123}),
], ids=["nao-json", "lista", "so-secret", "sem-token", "chave-extra", "secret-curta", "fernet-invalida",
        "token-63-hex", "token-nao-hex", "token-numero"])
def test_segredos_invalidos_recusados_antes_de_tocar_em_nada(tmp_path, segredos):
    ambiente = dict(os.environ)
    with pytest.raises(EntradaInvalida, match=r"^segredos: ") as erro:
        android.iniciar(tmp_path / "dados", segredos)
    assert dict(os.environ) == ambiente
    assert not (tmp_path / "dados").exists()
    assert android._iniciado is False
    recebidos = json.loads(segredos) if segredos.startswith("{") else {}
    assert not any(v in str(erro.value) for v in recebidos.values() if isinstance(v, str) and len(v) >= 8)


# ---------- ciclo de vida do banco (S2.3): quick_check, cópia antes de migrar, transação ----------

# Falha esperada no `iniciar`: imprime o tipo do erro (o que a casca mostra no `falhou`). Com um
# 2º argumento, as migrações vêm dessa pasta (a de mentira, que quebra no meio).
FILHO_ERRO = """
import json, os, sys
from pathlib import Path
os.environ["FINCONTROL_DATA"] = sys.argv[1]  # o mesmo valor que o `iniciar` põe antes do import
from app import android, db, desktop
if len(sys.argv) > 2:
    db.MIGRATIONS_DIR = Path(sys.argv[2])
try:
    android.iniciar(sys.argv[1], sys.stdin.readline())
    erro = None
except Exception as e:
    erro = type(e).__name__
print(json.dumps({
    "erro": erro,
    "segredos_no_ambiente": sorted(k for k in desktop.SEGREDOS_ENV if k in os.environ),
}), flush=True)
"""


def _sha256(arquivo) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def test_banco_com_migracao_pendente_conferido_e_copiado_antes_de_migrar(tmp_path):
    dados = tmp_path / "dados"
    db_path = dados / "fincontrol.db"
    aplicadas = len(MIGRATIONS) - 1
    _banco_antigo(db_path, aplicadas)

    with _filho(FILHO, dados, _linha(_segredos()) * 2) as (info, _, stderr):
        assert isinstance(info["porta"], int)
        log = stderr.read_text("utf-8", "replace")
    backups = dados / "backups"
    copias = sorted(backups.iterdir())
    versao = re.escape(re.sub(r"[^A-Za-z0-9._-]", "_", VERSAO))
    assert len(copias) == 1, copias
    assert re.fullmatch(rf"pre-migracao-{versao}-\d{{8}}-\d{{6}}\.db", copias[0].name)
    assert _migracoes_em(copias[0]) == aplicadas  # foto de antes da migração
    assert _migracoes_em(db_path) == len(MIGRATIONS)  # o app migrou depois
    conferiu = log.index("fincontrol-backend: quick_check ok em ")
    copiou = log.index(f"fincontrol-backend: migração pendente: banco copiado para backups/{copias[0].name}")
    assert conferiu < copiou

    # Banco em dia: confere de novo, sem cópia nova.
    with _filho(FILHO, dados, _linha(_segredos()) * 2) as (_, _, stderr):
        log = stderr.read_text("utf-8", "replace")
    assert "fincontrol-backend: quick_check ok em " in log
    assert "migração pendente" not in log
    assert sorted(backups.iterdir()) == copias


def _banco_danificado(db_path, dano: str) -> None:
    """Banco com várias páginas e um dano: o cabeçalho (o SQLite nem o abre) ou o meio de uma
    página de tabela (abre, mas o `quick_check` acusa)."""
    db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE t (x TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [("x" * 200,) for _ in range(500)])
    conn.commit()
    conn.close()
    with open(db_path, "r+b") as f:
        if dano == "cabecalho":
            f.write(b"\xff" * 100)
        else:
            f.seek(5 * 4096 + 100)
            f.write(b"\x00" * 2000)


@pytest.mark.parametrize("dano", ["cabecalho", "pagina"])
def test_banco_danificado_nao_migra_nao_copia_e_nao_sobe(tmp_path, dano):
    dados = tmp_path / "dados"
    db_path = dados / "fincontrol.db"
    _banco_danificado(db_path, dano)
    antes = _sha256(db_path)

    with _filho(FILHO_ERRO, dados, _linha(_segredos())) as (info, _, stderr):
        assert info == {"erro": "BancoCorrompido", "segredos_no_ambiente": []}
        assert "quick_check ok" not in stderr.read_text("utf-8", "replace")
    assert _sha256(db_path) == antes  # nem migração, nem cópia: o arquivo fica como estava
    assert not (dados / "backups").exists()


def test_migracao_que_quebra_no_boot_nao_deixa_nada_e_a_copia_fica(tmp_path):
    migracoes = tmp_path / "migracoes"
    migracoes.mkdir()
    (migracoes / "001_ok.sql").write_text("CREATE TABLE a (x INTEGER);\n", encoding="utf-8")
    (migracoes / "002_quebra.sql").write_text(
        "CREATE TABLE b (y INTEGER);\nINSERT INTO a VALUES (1);\nINSERT INTO tabela_que_nao_existe VALUES (1);\n",
        encoding="utf-8",
    )
    dados = tmp_path / "dados"
    db_path = dados / "fincontrol.db"
    dados.mkdir()
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE schema_migrations (nome TEXT PRIMARY KEY, aplicada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    conn.executescript((migracoes / "001_ok.sql").read_text(encoding="utf-8"))
    conn.execute("INSERT INTO schema_migrations (nome) VALUES ('001_ok.sql')")
    conn.commit()
    conn.close()

    with _filho(FILHO_ERRO, dados, _linha(_segredos()), str(migracoes)) as (info, _, stderr):
        # O tipo do erro do SQLite chega à casca, que fica em `falhou` com ele no motivo.
        assert info == {"erro": "OperationalError", "segredos_no_ambiente": []}
        log = stderr.read_text("utf-8", "replace")
    assert "quick_check ok" in log and "migração pendente: banco copiado para backups/" in log
    conn = sqlite3.connect(db_path)
    try:
        assert [r[0] for r in conn.execute("SELECT nome FROM schema_migrations")] == ["001_ok.sql"]
        assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'b'").fetchone() is None
        assert conn.execute("SELECT COUNT(*) FROM a").fetchone()[0] == 0
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()
    copias = list((dados / "backups").glob("pre-migracao-*.db"))
    assert len(copias) == 1 and _migracoes_em(copias[0]) == 1


# ---------- rotas só de servidor e o /abrir, com a conta criada ----------

SENHA = "Senha-forte-do-dono-123!"


@pytest.fixture(scope="module")
def com_conta(tmp_path_factory):
    """Outro backend Android de pé, com a conta do dono criada e o JWT dela."""
    segredos = _segredos()
    dados = tmp_path_factory.mktemp("android-conta") / "dados"
    with _filho(FILHO, dados, _linha(segredos) * 2) as (info, _, _):
        porta = info["porta"]
        local = {"X-FinControl-Token": segredos["token"], "Origin": ORIGEM_CAPACITOR}
        corpo = json.dumps({"nome": "Dono", "email": "dono@exemplo.com", "senha": SENHA}).encode()
        status, _, resposta = pedir(porta, "POST", "/api/auth/cadastro", {**local, "Content-Type": "application/json"}, corpo)
        assert status == 201, resposta
        yield {"porta": porta, "dados": dados, "local": local,
               "headers": {**local, "Authorization": f"Bearer {json.loads(resposta)['token']}"}}


def test_rota_comum_responde_com_a_sessao(com_conta):
    status, _, _ = pedir(com_conta["porta"], "GET", "/api/categorias", com_conta["headers"])
    assert status == 200  # o 404 abaixo é falta da rota, não da sessão


@pytest.mark.parametrize(("metodo", "caminho"), [
    ("GET", "/api/auth/webauthn/status"),
    ("POST", "/api/auth/webauthn/login/begin"),
    ("GET", "/api/auth/webauthn/credenciais"),
    ("GET", "/api/push/config"),
    ("POST", "/api/push/subscribe"),
    ("GET", "/api/calendario"),
    ("POST", "/api/calendario/regenerar"),
    ("GET", "/api/lembretes"),
    ("POST", "/api/lembretes"),
    ("GET", "/api/vencimentos"),
    ("GET", "/calendar/qualquer.ics"),
    ("GET", "/docs"),
    ("GET", "/openapi.json"),
    ("GET", "/"),
])
def test_rotas_so_de_servidor_dao_404_no_android(com_conta, metodo, caminho):
    headers = {**com_conta["headers"], "Content-Type": "application/json"}
    status, _, _ = pedir(com_conta["porta"], metodo, caminho, headers, b"{}" if metodo == "POST" else None)
    assert status == 404


def test_abrir_devolve_o_caminho_do_anexo_em_uploads(com_conta):
    porta, headers = com_conta["porta"], com_conta["headers"]
    pdf = b"%PDF-1.4\n% anexo de teste\n"
    limite = "fc" + secrets.token_hex(8)
    corpo = (f'--{limite}\r\nContent-Disposition: form-data; name="arquivo"; filename="nota.pdf"\r\n'
             "Content-Type: application/pdf\r\n\r\n").encode() + pdf + f"\r\n--{limite}--\r\n".encode()
    status, _, resposta = pedir(porta, "POST", "/api/anexos",
                                {**headers, "Content-Type": f"multipart/form-data; boundary={limite}"}, corpo)
    assert status == 201, resposta
    anexo = json.loads(resposta)["id"]

    status, _, _ = pedir(porta, "POST", f"/api/anexos/{anexo}/abrir", com_conta["local"])
    assert status == 401  # sem o JWT
    status, _, resposta = pedir(porta, "POST", f"/api/anexos/{anexo}/abrir", headers)
    assert status == 200
    caminho = json.loads(resposta)["caminho"]
    assert caminho == f"uploads/{hashlib.sha256(pdf).hexdigest()}.pdf"
    assert (com_conta["dados"] / caminho).read_bytes() == pdf
    status, _, _ = pedir(porta, "POST", "/api/anexos/999999/abrir", headers)
    assert status == 404
