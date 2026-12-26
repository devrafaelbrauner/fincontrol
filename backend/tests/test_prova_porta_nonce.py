"""Guarda de deriva do protocolo de prova do sidecar (SEC-12).

A prova do `/api/health` é `HMAC-SHA256(token, "{porta}:{nonce}")` e existe em quatro
lugares: a guarda Python (`app/desktop_guard.py`), o verificador Rust
(`frontend/src-tauri/src/sidecar.rs`), o verificador Kotlin do APK `local`
(`RuntimeBackend.kt`) e o smoke do `release.yml`. O Rust e o Kotlin não rodam aqui;
este arquivo cruza o texto deles com o que o Python calcula.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import shlex
import socket
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from app.desktop_guard import prova_de

RAIZ_REPO = Path(__file__).resolve().parents[2]
SIDECAR_RS = RAIZ_REPO / "frontend" / "src-tauri" / "src" / "sidecar.rs"

TOKEN = "0123456789abcdef" * 4
NONCE = "00112233445566778899aabbccddeeff"

# (nome da constante em sidecar.rs, porta)
VETORES_RUST = [
    ("PROVA", 52431),
    ("PROVA_49152", 49152),
    ("PROVA_1", 1),
    ("PROVA_65535", 65535),
]


def _constante_rust(fonte: str, nome: str) -> str:
    achado = re.search(rf'const {nome}: &str = "([0-9a-f]+)";', fonte)
    assert achado, f"constante {nome} ausente em sidecar.rs"
    return achado.group(1)


@pytest.mark.parametrize(("nome", "porta"), VETORES_RUST)
def test_rust_vetor_da_porta_igual_ao_python(nome: str, porta: int) -> None:
    fonte = SIDECAR_RS.read_text(encoding="utf-8")
    assert _constante_rust(fonte, nome) == prova_de(TOKEN, NONCE, porta)


def test_rust_prova_antiga_e_a_formula_so_do_nonce() -> None:
    fonte = SIDECAR_RS.read_text(encoding="utf-8")
    antiga = hmac.new(TOKEN.encode(), NONCE.encode(), hashlib.sha256).hexdigest()
    assert _constante_rust(fonte, "PROVA_ANTIGA") == antiga
    # o protocolo antigo tem de ser distinto do novo, senão o teste de recusa é vazio
    assert antiga not in {prova_de(TOKEN, NONCE, porta) for _, porta in VETORES_RUST}


def test_rust_prova_valida_monta_porta_dois_pontos_nonce() -> None:
    fonte = SIDECAR_RS.read_text(encoding="utf-8")
    corpo = re.search(r"fn prova_valida\([^)]*\) -> bool \{(.*?)\n\}\n", fonte, re.S)
    assert corpo, "fn prova_valida não encontrada"
    assert 'format!("{porta}:{nonce}")' in corpo.group(1)
    assert "mac.update(nonce.as_bytes())" not in corpo.group(1)
    assert "verify_slice" in corpo.group(1)


def test_rust_assinatura_leva_a_porta() -> None:
    fonte = SIDECAR_RS.read_text(encoding="utf-8")
    assert re.search(r"fn prova_valida\(token: &str, porta: u16, nonce: &str, prova: &str\)", fonte)
    assert re.search(r"fn resposta_valida\(corpo: &str, token: &str, porta: u16, nonce: &str\)", fonte)
    assert "resposta_valida(corpo, token, porta, &nonce)" in fonte


KOTLIN_LOCAL = (
    RAIZ_REPO
    / "frontend"
    / "android"
    / "app"
    / "src"
    / "local"
    / "java"
    / "com"
    / "rafaelbrauner"
    / "fincontrol"
    / "RuntimeBackend.kt"
)


def test_kotlin_calcula_a_prova_sobre_porta_dois_pontos_nonce() -> None:
    fonte = KOTLIN_LOCAL.read_text(encoding="utf-8")
    assert fonte.count('mac.doFinal("$porta:$nonce".toByteArray(Charsets.UTF_8))') == 1
    # a fórmula antiga (HMAC só do nonce) não pode sobrar
    assert "doFinal(nonce.toByteArray" not in fonte


def test_kotlin_documenta_a_mensagem_canonica() -> None:
    fonte = KOTLIN_LOCAL.read_text(encoding="utf-8")
    assert "HMAC-SHA256(token, nonce)" not in fonte
    assert "prova HMAC do nonce" not in fonte
    assert fonte.count("$porta:$nonce") >= 2  # o cálculo e a documentação
    # vetor de referência no comentário, igual ao que o Python calcula
    assert prova_de(TOKEN, NONCE, 52431) in fonte


RELEASE_YML = RAIZ_REPO / ".github" / "workflows" / "release.yml"
PORTA_SMOKE = 52431


def _passos_do_build() -> list[dict]:
    # `yaml.safe_load` lê a chave `on` como True (YAML 1.1): aqui só se usa `jobs`.
    return yaml.safe_load(RELEASE_YML.read_text(encoding="utf-8"))["jobs"]["build"]["steps"]


def _passo_do_smoke() -> dict:
    achados = [p for p in _passos_do_build() if p.get("name", "").startswith("Smoke do backend")]
    assert len(achados) == 1
    return achados[0]


def _payload_da_prova(run: str) -> str:
    """O `python -c "..."` do smoke que confere a prova, como código Python."""
    linhas = [linha for linha in run.splitlines() if "hmac.new(sys.argv[1]" in linha]
    assert len(linhas) == 1, "esperava uma única linha de conferência da prova"
    partes = shlex.split(linhas[0])
    assert partes[:2] == ["python", "-c"]
    # argumentos que o shell passaria: token, nonce, arquivo do corpo, porta
    assert partes[3:] == ["$token", "$nonce", "$dados/prova", "$porta"]
    return partes[2]


def _payload_do_bind(run: str) -> str:
    achado = re.search(r"<<'PY_BIND'[^\n]*\n(.*?)\n\s*PY_BIND\n", run, re.S)
    assert achado, "heredoc PY_BIND ausente"
    return achado.group(1)


def _confere_prova(tmp_path: Path, corpo: str) -> subprocess.CompletedProcess[str]:
    arquivo = tmp_path / "prova"
    arquivo.write_text(corpo, encoding="utf-8")
    codigo = _payload_da_prova(_passo_do_smoke()["run"])
    return subprocess.run(
        [sys.executable, "-c", codigo, TOKEN, NONCE, str(arquivo), str(PORTA_SMOKE)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_smoke_aceita_a_prova_com_porta(tmp_path: Path) -> None:
    corpo = f'{{"ok": true, "prova": "{prova_de(TOKEN, NONCE, PORTA_SMOKE)}"}}'
    assert _confere_prova(tmp_path, corpo).returncode == 0


@pytest.mark.parametrize(
    "prova",
    [
        hmac.new(TOKEN.encode(), NONCE.encode(), hashlib.sha256).hexdigest(),  # protocolo antigo
        prova_de(TOKEN, NONCE, 49152),  # prova de outra porta
        "",
    ],
    ids=["antiga", "outra_porta", "vazia"],
)
def test_smoke_recusa_prova_errada(tmp_path: Path, prova: str) -> None:
    resultado = _confere_prova(tmp_path, f'{{"ok": true, "prova": "{prova}"}}')
    assert resultado.returncode != 0
    assert "prova" in resultado.stderr


def test_smoke_recusa_corpo_sem_prova(tmp_path: Path) -> None:
    assert _confere_prova(tmp_path, '{"ok": true}').returncode != 0


def _roda_bind(porta: int) -> subprocess.CompletedProcess[str]:
    codigo = _payload_do_bind(_passo_do_smoke()["run"])
    return subprocess.run([sys.executable, "-", str(porta)], input=codigo, capture_output=True, text=True, check=False)


def test_smoke_2o_bind_falhando_com_a_porta_escutando_passa() -> None:
    with socket.socket() as sidecar:
        sidecar.bind(("127.0.0.1", 0))
        sidecar.listen()
        assert _roda_bind(sidecar.getsockname()[1]).returncode == 0


def test_smoke_2o_bind_com_sucesso_reprova() -> None:
    with socket.socket() as livre:
        livre.bind(("127.0.0.1", 0))
        porta = livre.getsockname()[1]
    resultado = _roda_bind(porta)  # ninguém escutando: o 2º bind tem sucesso
    assert resultado.returncode != 0
    assert "2º bind" in resultado.stderr


def test_smoke_continua_sem_env_e_antes_do_build_do_tauri() -> None:
    passos = _passos_do_build()
    smoke = _passo_do_smoke()
    assert "env" not in smoke  # sem segredos no passo
    nomes = [p.get("name", "") for p in passos]
    indice = passos.index(smoke)
    for i, nome in enumerate(nomes):
        if nome.startswith("Build ("):
            assert indice < i, f"o smoke tem de vir antes de `{nome}`"
    assert any(n.startswith("Build (") for n in nomes)
    # bind exclusivo: heredoc aberto e fechado uma vez cada
    assert smoke["run"].count("PY_BIND") == 2
