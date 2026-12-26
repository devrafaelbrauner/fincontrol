"""Importar `app.main` é puro; o boot é `inicializar()` (app/inicializacao.py).

Importar o app num REPL ou numa ferramenta não pode criar o banco real, migrar, validar o
ambiente nem ler segredo. Quem faz isso é `inicializar()`, chamada pelo `lifespan` (VPS), por
`desktop.py` e por `android.py`. Aqui:

- a pureza do import, provada por um gravador de leituras de `os.environ` num subprocesso;
- o contrato de `inicializar()`: idempotente, valida antes de tocar no banco, descarta o
  retrato se falhar;
- o boot real do VPS (`uvicorn app.main:app`, o comando do systemd), com sucesso e com falha;
- a guarda tardia do modo desktop, que só lê o retrato dos segredos na primeira requisição.
"""

import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app import inicializacao, segredos
from app.main import GuardaDesktopTardia, app
from app.segredos import Segredos
from tests.test_desktop_boot import BACKEND, MIGRATIONS, _porta_livre, _segredos

SEGREDOS_PROIBIDOS = {
    "FINCONTROL_SECRET_KEY", "FINCONTROL_FERNET_KEY", "FINCONTROL_DESKTOP_TOKEN", "FINCONTROL_VAPID_PRIVATE",
}
CHAVE_VPS = "chave-de-teste-vps-" + "0" * 40


def _env_limpo(tmp_path, **extra) -> dict[str, str]:
    """Ambiente sem nenhuma FINCONTROL_*, com um app-data que NÃO existe ainda."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")}
    env["FINCONTROL_DATA"] = str(tmp_path / "dados")
    env.update(extra)
    return env


def _rodar(codigo: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", codigo], cwd=BACKEND, env=env, capture_output=True, timeout=60)


def _linhas_migradas(tmp_path) -> int:
    conn = sqlite3.connect(tmp_path / "dados" / "fincontrol.db")
    try:
        return conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Pureza do import
# ---------------------------------------------------------------------------

# `Mapping.get`, `in` e `dict(os.environ)` passam todos por `__getitem__`.
SCRIPT_IMPORT = """
import json, os
lidas = set()
tipo = type(os.environ)
original = tipo.__getitem__

def gravador(self, chave):
    if isinstance(chave, str) and chave.startswith("FINCONTROL_"):
        lidas.add(chave)
    return original(self, chave)

tipo.__getitem__ = gravador
import app.main
tipo.__getitem__ = original
dados = os.environ["FINCONTROL_DATA"]
print(json.dumps({
    "lidas": sorted(lidas),
    "dir": os.path.exists(dados),
    "db": os.path.exists(os.path.join(dados, "fincontrol.db")),
}))
"""


def _ambiente_dev(tmp_path):
    return _env_limpo(tmp_path, FINCONTROL_ENV="dev")


def _ambiente_producao(tmp_path):
    s = _segredos()
    return _env_limpo(tmp_path, FINCONTROL_ENV="production", FINCONTROL_SECRET_KEY=CHAVE_VPS,
                      FINCONTROL_FERNET_KEY=s["fernet_key"], FINCONTROL_COOKIE_SECURE="1")


def _ambiente_desktop(tmp_path):
    s = _segredos()
    return _env_limpo(tmp_path, FINCONTROL_MODO="desktop", FINCONTROL_SECRET_KEY=s["secret_key"],
                      FINCONTROL_FERNET_KEY=s["fernet_key"], FINCONTROL_DESKTOP_TOKEN=s["token"],
                      FINCONTROL_PORTA=str(_porta_livre()))


@pytest.mark.parametrize("ambiente", [_ambiente_dev, _ambiente_producao, _ambiente_desktop],
                         ids=["dev", "producao", "desktop"])
def test_import_nao_le_segredo_nem_cria_diretorio_ou_banco(tmp_path, ambiente):
    r = _rodar(SCRIPT_IMPORT, ambiente(tmp_path))

    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    saida = json.loads(r.stdout.decode().strip().splitlines()[-1])
    assert not set(saida["lidas"]) & SEGREDOS_PROIBIDOS, saida["lidas"]
    assert saida["dir"] is False and saida["db"] is False
    assert not (tmp_path / "dados").exists()


# ---------------------------------------------------------------------------
# Contrato de inicializar()
# ---------------------------------------------------------------------------


def test_inicializar_migra_uma_vez_mesmo_com_varias_chamadas_e_lifespans(monkeypatch):
    chamadas = []
    monkeypatch.setattr(segredos, "_cache", segredos._cache)  # inicializar() recarrega o retrato
    monkeypatch.setattr(inicializacao, "_feito", False)
    monkeypatch.setattr(inicializacao, "migrate", lambda: chamadas.append(1))

    inicializacao.inicializar()
    inicializacao.inicializar()
    with TestClient(app):  # o lifespan chama inicializar() de novo
        pass

    assert chamadas == [1]


def test_inicializar_que_falha_descarta_o_retrato_e_pode_ser_tentada_de_novo(monkeypatch):
    monkeypatch.setattr(segredos, "_cache", segredos._cache)
    monkeypatch.setattr(inicializacao, "_feito", False)

    def migrate_quebrado():
        raise RuntimeError("migração quebrada")

    monkeypatch.setattr(inicializacao, "migrate", migrate_quebrado)
    with pytest.raises(RuntimeError, match="migração quebrada"):
        inicializacao.inicializar()

    assert inicializacao._feito is False  # a flag só é marcada depois do sucesso
    assert segredos._cache is None  # retrato de configuração que falhou não fica de pé

    chamadas = []
    monkeypatch.setattr(inicializacao, "migrate", lambda: chamadas.append(1))
    inicializacao.inicializar()
    assert chamadas == [1] and inicializacao._feito is True


SCRIPT_PRODUCAO_SEM_SEGREDOS = """
import json, os
from app.main import app
from app import segredos
from app.inicializacao import inicializar
try:
    inicializar()
    erro = None
except RuntimeError as e:
    erro = str(e)
try:
    segredos.atual()
    depois = "leu"
except RuntimeError:
    depois = "levantou"
dados = os.environ["FINCONTROL_DATA"]
print(json.dumps({"erro": erro, "depois": depois, "dir": os.path.exists(dados)}))
"""


def test_inicializar_em_producao_sem_segredos_falha_antes_de_tocar_no_banco(tmp_path):
    env = _env_limpo(tmp_path, FINCONTROL_ENV="production")

    r = _rodar(SCRIPT_PRODUCAO_SEM_SEGREDOS, env)

    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    saida = json.loads(r.stdout.decode().strip().splitlines()[-1])
    assert saida["erro"].startswith("Configuração de produção inválida")
    assert "FINCONTROL_SECRET_KEY" in saida["erro"] and "FINCONTROL_FERNET_KEY" in saida["erro"]
    assert saida["dir"] is False  # validou ANTES de qualquer acesso ao banco
    assert saida["depois"] == "levantou"  # retrato descartado: os acessores estritos recusam


def test_inicializar_com_ambiente_ausente_falha_antes_de_tocar_no_banco(tmp_path):
    env = _env_limpo(tmp_path, FINCONTROL_SECRET_KEY=CHAVE_VPS)

    r = _rodar("from app.main import app\nfrom app.inicializacao import inicializar\ninicializar()\n", env)

    assert r.returncode != 0
    assert b"FINCONTROL_ENV ausente" in r.stderr
    assert CHAVE_VPS.encode() not in r.stderr
    assert not (tmp_path / "dados").exists()  # recusou ANTES de criar diretório ou banco


def test_ambiente_em_branco_conta_como_ausente(tmp_path):
    env = _env_limpo(tmp_path, FINCONTROL_ENV="   ", FINCONTROL_SECRET_KEY=CHAVE_VPS)

    r = _rodar("from app.main import app\nfrom app.inicializacao import inicializar\ninicializar()\n", env)

    assert r.returncode != 0
    assert b"FINCONTROL_ENV ausente" in r.stderr
    assert not (tmp_path / "dados").exists()


def test_modo_embutido_sem_ambiente_sobe(tmp_path):
    r = _rodar("from app.main import app\nfrom app.inicializacao import inicializar\ninicializar()\n",
               _ambiente_desktop(tmp_path))

    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert (tmp_path / "dados").exists()


def test_inicializar_com_segredos_validos_migra_ate_a_ultima_migration(tmp_path):
    s = _segredos()
    env = _env_limpo(tmp_path, FINCONTROL_ENV="production", FINCONTROL_SECRET_KEY=CHAVE_VPS,
                     FINCONTROL_FERNET_KEY=s["fernet_key"], FINCONTROL_COOKIE_SECURE="1")

    r = _rodar("from app.main import app\nfrom app.inicializacao import inicializar\ninicializar()\ninicializar()\n", env)

    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert _linhas_migradas(tmp_path) == len(MIGRATIONS)
    assert b"NENHUMA CONTA CONFIGURADA" in r.stderr  # produção sem conta avisa (uma vez só)
    assert r.stderr.count(b"NENHUMA CONTA CONFIGURADA") == 1


# ---------------------------------------------------------------------------
# Boot real do VPS: `uvicorn app.main:app` (o comando do systemd)
# ---------------------------------------------------------------------------

PRAZO_BOOT = 30


def _uvicorn(tmp_path, env: dict[str, str], porta: int):
    saida = tmp_path / f"uvicorn-{porta}.log"
    arquivo = open(saida, "wb")  # noqa: SIM115
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(porta)],
        cwd=BACKEND, env=env, stdout=arquivo, stderr=subprocess.STDOUT,
    )
    return proc, arquivo, saida


def test_boot_real_do_vps_migra_no_lifespan_antes_de_servir(tmp_path):
    porta = _porta_livre()
    env = _env_limpo(tmp_path, FINCONTROL_ENV="dev", FINCONTROL_SECRET_KEY=CHAVE_VPS, FINCONTROL_AGENDADOR="0")
    proc, arquivo, saida = _uvicorn(tmp_path, env, porta)
    try:
        inicio = time.monotonic()
        while True:
            assert proc.poll() is None, f"uvicorn saiu antes de ficar pronto:\n{saida.read_text('utf-8', 'replace')}"
            assert time.monotonic() - inicio < PRAZO_BOOT, saida.read_text("utf-8", "replace")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/health", timeout=1) as r:
                    assert json.loads(r.read()) == {"ok": True}
                    break
            except OSError:
                time.sleep(0.1)
        assert _linhas_migradas(tmp_path) == len(MIGRATIONS)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
        arquivo.close()


def test_boot_real_com_ambiente_ausente_sai_com_3_e_sem_banco(tmp_path):
    env = _env_limpo(tmp_path, FINCONTROL_SECRET_KEY=CHAVE_VPS, FINCONTROL_AGENDADOR="0")
    proc, arquivo, saida = _uvicorn(tmp_path, env, _porta_livre())
    try:
        codigo = proc.wait(timeout=PRAZO_BOOT)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        arquivo.close()

    texto = saida.read_text("utf-8", "replace")
    assert codigo == 3, texto
    assert "Application startup failed" in texto
    assert "FINCONTROL_ENV ausente" in texto and CHAVE_VPS not in texto
    assert not (tmp_path / "dados").exists()


def test_boot_real_em_producao_sem_segredos_sai_com_3_e_sem_banco(tmp_path):
    env = _env_limpo(tmp_path, FINCONTROL_ENV="production", FINCONTROL_AGENDADOR="0")
    proc, arquivo, saida = _uvicorn(tmp_path, env, _porta_livre())
    try:
        codigo = proc.wait(timeout=PRAZO_BOOT)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        arquivo.close()

    texto = saida.read_text("utf-8", "replace")
    assert codigo == 3, texto
    assert "Application startup failed" in texto
    assert "FINCONTROL_SECRET_KEY" in texto and CHAVE_VPS not in texto
    assert not (tmp_path / "dados").exists()


# ---------------------------------------------------------------------------
# Guarda tardia do modo desktop
# ---------------------------------------------------------------------------

TOKEN = "a" * 64
PORTA = 12345


async def _raiz(_req):
    return JSONResponse({"ok": 1})


def _app_com_guarda_tardia() -> Starlette:
    mini = Starlette(routes=[Route("/", _raiz)])
    mini.add_middleware(GuardaDesktopTardia, dev=False)
    return mini


def _retrato_desktop() -> Segredos:
    return Segredos(secret_key="x" * 40, chave_fernet=None, token_desktop=TOKEN,
                    porta_desktop=str(PORTA), vapid_privada=None)


def test_guarda_tardia_constroi_a_guarda_real_a_partir_do_retrato(monkeypatch):
    monkeypatch.setattr(segredos, "_cache", _retrato_desktop())
    cliente = TestClient(_app_com_guarda_tardia(), base_url=f"http://127.0.0.1:{PORTA}")

    assert cliente.get("/").status_code == 401
    assert cliente.get("/", headers={"X-FinControl-Token": "b" * 64}).status_code == 401
    ok = cliente.get("/", headers={"X-FinControl-Token": TOKEN})
    assert ok.status_code == 200 and ok.json() == {"ok": 1}
    assert TestClient(_app_com_guarda_tardia(), base_url="http://127.0.0.1:99").get(
        "/", headers={"X-FinControl-Token": TOKEN}).status_code == 400  # Host de outra porta


def test_guarda_tardia_sem_retrato_falha_fechada_na_requisicao_e_nao_no_lifespan(monkeypatch):
    monkeypatch.setattr(segredos, "_cache", None)
    monkeypatch.setenv("FINCONTROL_MODO", "desktop")

    with TestClient(_app_com_guarda_tardia(), base_url=f"http://127.0.0.1:{PORTA}") as cliente:
        with pytest.raises(RuntimeError, match="inicializar"):
            cliente.get("/", headers={"X-FinControl-Token": TOKEN})
