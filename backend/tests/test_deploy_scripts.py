"""Guarda dos scripts de deploy: preflight, instalação com hashes e sintaxe bash.

O `deploy/preflight.sh check` é a última barreira antes de um deploy de produção:
ele roda ANTES do `git pull` (ver `deploy/deploy.sh`) e decide se a VPS está
configurada. Sem a chave pública `age` o `backup.sh` não cifra o snapshot do
SQLite, e um backup em claro sai da máquina para o offsite — por isso a chave é
obrigatória, sem exceção de ambiente.

Os testes de preflight copiam o script para uma árvore temporária (a raiz vem de
`BASH_SOURCE`) com um `backend/.env` sintético, então nunca tocam o `.env` real.
Rodam sem rede e sem `age` instalado: um `age` falso entra no PATH quando o caso
exige o binário, e some do PATH quando o caso exige a ausência dele.
"""

import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

RAIZ_REPO = Path(__file__).resolve().parents[2]

PREFLIGHT = RAIZ_REPO / "deploy" / "preflight.sh"
DEPLOY = RAIZ_REPO / "deploy" / "deploy.sh"
ENV_EXAMPLE = RAIZ_REPO / "deploy" / ".env.example"
VERSAO_SH = RAIZ_REPO / "scripts" / "versao.sh"

BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="bash indisponível nesta máquina")

# age clássico: age1 + 58 caracteres bech32. Pós-quântico (age 1.4): age1pq1 + ~1950.
CHAVE_CLASSICA = "age1" + "q" * 58
CHAVE_POS_QUANTICA = "age1pq1" + "qpzry9x8gf2tvdw0s3jn54khce6mua7l" * 60

LINHA_PUBKEY = "FINCONTROL_BACKUP_PUBKEY"


def _env_valido(*extra: str, secret: str | None = None) -> str:
    """Conteúdo de um backend/.env válido (sem a PUBKEY), mais as linhas extras."""
    linhas = [
        "FINCONTROL_ENV=production",
        f"FINCONTROL_SECRET_KEY={secret if secret is not None else 'a' * 64}",
        f"FINCONTROL_FERNET_KEY={Fernet.generate_key().decode()}",
        "FINCONTROL_COOKIE_SECURE=1",
        *extra,
    ]
    return "\n".join(linhas) + "\n"


def _executavel(caminho: Path, conteudo: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(conteudo)
    caminho.chmod(caminho.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _arvore(tmp_path: Path, env: str | None) -> Path:
    """Árvore mínima: deploy/preflight.sh copiado e backend/.env sintético."""
    (tmp_path / "deploy").mkdir()
    (tmp_path / "backend").mkdir()
    shutil.copy(PREFLIGHT, tmp_path / "deploy" / "preflight.sh")
    if env is not None:
        (tmp_path / "backend" / ".env").write_text(env)
    return tmp_path


def _ambiente_base() -> dict[str, str]:
    """os.environ sem nenhuma FINCONTROL_*: o preflight lê só o arquivo."""
    return {k: v for k, v in os.environ.items() if not k.startswith("FINCONTROL_")}


def _rodar(
    raiz: Path,
    modo: str,
    *,
    path: str,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = _ambiente_base()
    env["PATH"] = path
    env.update(extra_env or {})
    return subprocess.run(
        [BASH, str(raiz / "deploy" / "preflight.sh"), modo],
        capture_output=True,
        text=True,
        env=env,
        cwd=raiz,
        timeout=60,
    )


def _path_com_age_falso(raiz: Path) -> str:
    """PATH com um `age` falso à frente e o Python do venv (cryptography) acessível."""
    _executavel(raiz / "bin" / "age", "#!/bin/sh\nexit 0\n")
    return os.pathsep.join(
        [str(raiz / "bin"), str(Path(sys.executable).parent), os.environ.get("PATH", "")]
    )


def _check_com_age(tmp_path: Path, env: str) -> subprocess.CompletedProcess[str]:
    raiz = _arvore(tmp_path, env)
    return _rodar(raiz, "check", path=_path_com_age_falso(raiz))


# ── SEC-05: FINCONTROL_BACKUP_PUBKEY obrigatória ─────────────────────────────


def test_preflight_baseline_valido_passa(tmp_path):
    """Sanidade do harness: .env completo com PUBKEY clássica sai com 0."""
    r = _check_com_age(tmp_path, _env_valido(f"{LINHA_PUBKEY}={CHAVE_CLASSICA}"))
    assert r.returncode == 0, r.stderr + r.stdout


def test_preflight_pubkey_ausente_falha_e_cita_a_variavel(tmp_path):
    r = _check_com_age(tmp_path, _env_valido())
    assert r.returncode == 1, r.stdout
    assert LINHA_PUBKEY in r.stderr


@pytest.mark.parametrize(
    "linha",
    [
        f"{LINHA_PUBKEY}=",
        f"{LINHA_PUBKEY}=notakey",
        f"{LINHA_PUBKEY}=age1ABC",  # maiúsculas não existem no alfabeto bech32 do age
        f"{LINHA_PUBKEY}=age1 {'q' * 58}",
        f"# {LINHA_PUBKEY}={CHAVE_CLASSICA}",
        f"#{LINHA_PUBKEY}={CHAVE_CLASSICA}",
    ],
    ids=["vazia", "sem-formato", "maiuscula", "espaco", "comentada", "comentada-colada"],
)
def test_preflight_pubkey_invalida_ou_comentada_falha(tmp_path, linha):
    r = _check_com_age(tmp_path, _env_valido(linha))
    assert r.returncode == 1, r.stdout
    assert LINHA_PUBKEY in r.stderr


def test_preflight_pubkey_so_no_ambiente_do_processo_falha(tmp_path):
    """O preflight audita o ARQUIVO: a variável exportada não vale."""
    raiz = _arvore(tmp_path, _env_valido())
    r = _rodar(
        raiz,
        "check",
        path=_path_com_age_falso(raiz),
        extra_env={LINHA_PUBKEY: CHAVE_CLASSICA},
    )
    assert r.returncode == 1, r.stdout
    assert LINHA_PUBKEY in r.stderr


@pytest.mark.parametrize(
    "valor",
    [
        CHAVE_CLASSICA,
        CHAVE_POS_QUANTICA,
        f'"{CHAVE_CLASSICA}"',
        f"'{CHAVE_CLASSICA}'",
        f'"{CHAVE_POS_QUANTICA}"',
    ],
    ids=["classica", "pos-quantica", "aspas-duplas", "aspas-simples", "pos-quantica-aspas"],
)
def test_preflight_pubkey_valida_passa(tmp_path, valor):
    r = _check_com_age(tmp_path, _env_valido(f"{LINHA_PUBKEY}={valor}"))
    assert r.returncode == 0, r.stderr + r.stdout


def test_preflight_nao_imprime_o_valor_da_chave(tmp_path):
    r = _check_com_age(tmp_path, _env_valido(f"{LINHA_PUBKEY}=notakey-segredo"))
    assert r.returncode == 1
    assert "notakey-segredo" not in r.stderr + r.stdout


def test_preflight_acumula_erros_com_pubkey_valida(tmp_path):
    r = _check_com_age(
        tmp_path, _env_valido(f"{LINHA_PUBKEY}={CHAVE_CLASSICA}", secret="curta")
    )
    assert r.returncode == 1
    assert "FINCONTROL_SECRET_KEY" in r.stderr
    assert LINHA_PUBKEY not in r.stderr


def test_preflight_acumula_erros_com_pubkey_ausente(tmp_path):
    r = _check_com_age(tmp_path, _env_valido(secret="curta"))
    assert r.returncode == 1
    assert "FINCONTROL_SECRET_KEY" in r.stderr
    assert LINHA_PUBKEY in r.stderr


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl indisponível")
def test_preflight_gen_orienta_age_keygen(tmp_path):
    raiz = _arvore(tmp_path, None)
    r = _rodar(raiz, "gen", path=os.environ.get("PATH", ""))
    assert r.returncode == 0, r.stderr
    saida = r.stdout + r.stderr
    assert "age-keygen" in saida
    assert LINHA_PUBKEY in saida


# ── SEC-05: binário `age` obrigatório no PATH ────────────────────────────────

# Ferramentas externas que o `check` chama (builtins do bash não entram).
FERRAMENTAS_CHECK = ("dirname", "grep", "tail", "cut")


def _path_sem_age(raiz: Path) -> str:
    """PATH sem `age`: symlinks só das ferramentas do script + venv do Python."""
    destino = raiz / "bin_sem_age"
    destino.mkdir()
    for nome in FERRAMENTAS_CHECK:
        real = shutil.which(nome)
        assert real, f"ferramenta {nome} indisponível para montar o PATH do teste"
        (destino / nome).symlink_to(real)
    path = os.pathsep.join([str(destino), str(Path(sys.executable).parent)])
    # Falha (não pula) se não conseguir isolar: senão o teste passaria sem provar nada.
    assert shutil.which("age", path=path) is None, (
        "não foi possível montar um PATH sem `age`: o diretório do Python do venv o contém"
    )
    return path


def test_preflight_sem_binario_age_falha_e_cita_age(tmp_path):
    raiz = _arvore(tmp_path, _env_valido(f"{LINHA_PUBKEY}={CHAVE_CLASSICA}"))
    r = _rodar(raiz, "check", path=_path_sem_age(raiz))
    assert r.returncode == 1, r.stdout
    assert re.search(r"\bage\b", r.stderr), r.stderr
    assert LINHA_PUBKEY not in r.stderr


def test_preflight_com_binario_age_passa(tmp_path):
    r = _check_com_age(tmp_path, _env_valido(f"{LINHA_PUBKEY}={CHAVE_CLASSICA}"))
    assert r.returncode == 0, r.stderr + r.stdout


def test_preflight_sem_age_e_pubkey_invalida_mostra_as_duas_mensagens(tmp_path):
    raiz = _arvore(tmp_path, _env_valido(f"{LINHA_PUBKEY}=notakey"))
    r = _rodar(raiz, "check", path=_path_sem_age(raiz))
    assert r.returncode == 1
    assert LINHA_PUBKEY in r.stderr
    assert re.search(r"binário `?age`?|\bage\b não", r.stderr), r.stderr


def test_env_example_traz_a_pubkey_como_placeholder_invalido():
    """A linha obrigatória existe e ativa, mas o exemplo nunca vira chave válida."""
    ativas = [
        linha
        for linha in ENV_EXAMPLE.read_text().splitlines()
        if linha.startswith(f"{LINHA_PUBKEY}=")
    ]
    assert len(ativas) == 1, "deploy/.env.example precisa de uma linha ativa FINCONTROL_BACKUP_PUBKEY="
    valor = ativas[0].split("=", 1)[1]
    assert not re.fullmatch(r"age1[0-9a-z]+", valor), (
        "o exemplo de FINCONTROL_BACKUP_PUBKEY não pode ser uma chave válida: "
        "quem copiar o .env.example sem trocar a chave passaria no preflight"
    )


# ── SEC-08: a VPS só instala dependências verificadas por hash ───────────────


def _linhas_pip_install(texto: str) -> list[str]:
    """Linhas de comando (não comentários) que chamam `pip install`."""
    return [
        linha
        for linha in texto.splitlines()
        if "pip install" in linha and not linha.lstrip().startswith("#")
    ]


def test_deploy_lock_instala_com_require_hashes():
    instalacoes = [
        linha
        for linha in _linhas_pip_install(DEPLOY.read_text())
        if "--upgrade pip" not in linha
    ]
    assert instalacoes, "deploy.sh não instala as dependências do backend"
    for linha in instalacoes:
        assert "--require-hashes" in linha, (
            f"instalação sem verificação de hash em deploy.sh: {linha.strip()!r}. "
            "Use: pip install -q --require-hashes -r requirements.lock"
        )
        assert "requirements.lock" in linha, linha.strip()
        assert not re.search(r"requirements\.txt", linha), (
            f"deploy.sh voltou a instalar o requirements.txt sem hash: {linha.strip()!r}"
        )


ARQUIVOS_BASH = sorted(
    [*(RAIZ_REPO / "deploy").glob("*.sh"), VERSAO_SH], key=lambda p: p.name
)


def test_arquivos_bash_conhecidos_existem():
    nomes = {p.name for p in ARQUIVOS_BASH}
    assert {"preflight.sh", "deploy.sh", "backup.sh", "versao.sh"} <= nomes


@pytest.mark.parametrize("script", ARQUIVOS_BASH, ids=lambda p: p.name)
def test_sintaxe_bash(script):
    r = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, f"erro de sintaxe em {script}: bash -n {script}\n{r.stderr}"
