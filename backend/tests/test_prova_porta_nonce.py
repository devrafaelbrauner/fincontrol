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
from pathlib import Path

import pytest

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
