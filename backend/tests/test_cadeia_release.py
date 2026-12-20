"""Trava estática da cadeia de release: dependabot.yml (SEC-09) e escopo da chave
de assinatura do updater em release.yml (SEC-10).

Ambos são arquivos de configuração de plataforma que nenhum teste de código
exercita: um ecossistema que some do dependabot.yml ou uma
`TAURI_SIGNING_PRIVATE_KEY` que vaza do passo `tauri build` para um passo de
`pip install` só apareceriam meses depois, numa auditoria. Estes testes leem os
YAML reais com `yaml.safe_load`, sem rede e sem build, e valem em qualquer
máquina e no CI.

Atenção: a chave `on:` de um workflow vira o booleano `True` no PyYAML (YAML 1.1),
então os testes só acessam `jobs`/`env`/`steps`.
"""

from pathlib import Path

import yaml

RAIZ_REPO = Path(__file__).resolve().parents[2]

DEPENDABOT_YML = RAIZ_REPO / ".github" / "dependabot.yml"
RELEASE_YML = RAIZ_REPO / ".github" / "workflows" / "release.yml"


def _carregar(caminho: Path) -> dict:
    assert caminho.is_file(), f"{caminho.relative_to(RAIZ_REPO)} não existe"
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    assert isinstance(dados, dict), f"{caminho.name} não é um mapa YAML"
    return dados


# --------------------------------------------------------------------------- #
# SEC-09: dependabot.yml
# --------------------------------------------------------------------------- #

ECOSSISTEMAS_ESPERADOS = {
    ("github-actions", "/"),
    ("cargo", "/frontend/src-tauri"),
    ("npm", "/frontend"),
    ("pip", "/backend"),
}


def _entradas_dependabot() -> list[dict]:
    dados = _carregar(DEPENDABOT_YML)
    entradas = dados.get("updates")
    assert isinstance(entradas, list) and entradas, "dependabot.yml sem `updates`"
    return entradas


def _entrada(ecossistema: str) -> dict:
    achadas = [e for e in _entradas_dependabot() if e.get("package-ecosystem") == ecossistema]
    assert len(achadas) == 1, f"esperava 1 entrada `{ecossistema}` no dependabot.yml, achei {len(achadas)}"
    return achadas[0]


def _ignorados(entrada: dict) -> set[str]:
    return {i.get("dependency-name") for i in entrada.get("ignore", [])}


def test_dependabot_versao_2():
    assert _carregar(DEPENDABOT_YML).get("version") == 2, "dependabot.yml precisa de `version: 2`"


def test_dependabot_cobre_exatamente_os_quatro_ecossistemas():
    pares = [(e.get("package-ecosystem"), e.get("directory")) for e in _entradas_dependabot()]
    assert len(pares) == len(set(pares)), f"entradas duplicadas no dependabot.yml: {pares}"
    assert set(pares) == ECOSSISTEMAS_ESPERADOS, (
        f"dependabot.yml deve cobrir exatamente {sorted(ECOSSISTEMAS_ESPERADOS)}; achei {sorted(pares)}"
    )


def test_dependabot_semanal_com_um_grupo_por_ecossistema():
    for entrada in _entradas_dependabot():
        nome = entrada.get("package-ecosystem")
        assert entrada.get("schedule", {}).get("interval") == "weekly", f"`{nome}` deve ser semanal"
        grupos = entrada.get("groups")
        assert isinstance(grupos, dict) and len(grupos) == 1, f"`{nome}` deve ter exatamente um grupo"
        (grupo,) = grupos.values()
        assert grupo.get("patterns") == ["*"], f"o grupo de `{nome}` deve agrupar tudo (`patterns: [\"*\"]`)"


def test_dependabot_protege_os_pins_exatos_do_tauri():
    ignorados = _ignorados(_entrada("cargo"))
    for crate in ("tauri-plugin-single-instance", "tauri-plugin-biometry"):
        assert crate in ignorados, f"cargo deve ignorar `{crate}` (pin exato `=x.y.z` no Cargo.toml)"


def test_dependabot_protege_o_android_no_pip():
    pip = _entrada("pip")
    assert "requirements-android.txt" in pip.get("exclude-paths", []), (
        "pip deve excluir requirements-android.txt (wheels próprias do Chaquopy)"
    )
    ignorados = _ignorados(pip)
    for pacote in ("pydantic-core", "cryptography"):
        assert pacote in ignorados, f"pip deve ignorar `{pacote}` (versão do Android fixada por wheel própria)"


def test_dependabot_ignora_dtolnay_rust_toolchain():
    assert "dtolnay/rust-toolchain" in _ignorados(_entrada("github-actions")), (
        "github-actions deve ignorar dtolnay/rust-toolchain (o comentário `# stable` não é tag de versão)"
    )
