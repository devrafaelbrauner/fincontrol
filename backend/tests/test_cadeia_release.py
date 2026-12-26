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

import copy
import re
from pathlib import Path

import pytest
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
        assert grupo.get("patterns") == ["*"], f'o grupo de `{nome}` deve agrupar tudo (`patterns: ["*"]`)'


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


# --------------------------------------------------------------------------- #
# SEC-10: a chave de assinatura do updater só existe no passo `tauri build`
# --------------------------------------------------------------------------- #

# As duas variáveis que o `tauri build` lê para assinar o bundle do updater.
CHAVES_ASSINATURA = ("TAURI_SIGNING_PRIVATE_KEY", "TAURI_SIGNING_PRIVATE_KEY_PASSWORD")

# Jobs que nunca recebem a chave: `guarda` só confere versão; `release` publica artefatos
# (e a publicação não assina nada, o `.sig` já vem pronto do `build`).
JOBS_SEM_CHAVE = ("guarda", "release")

# Instalar pacotes nunca divide passo com a chave: o `pip install` executa código de terceiros.
INSTALA_PACOTES = re.compile(r"pip\s+install|pyinstaller", re.IGNORECASE)
TOJSON_SECRETS = re.compile(r"toJSON\(\s*secrets\s*\)", re.IGNORECASE)


def _varrer(no, caminho=()):
    """Gera o caminho de tudo que toca a chave: chave de mapa, valor string, `toJSON(secrets)`
    ou `secrets: inherit` (que repassa todos os secrets a um workflow reutilizável)."""
    if isinstance(no, dict):
        for k, v in no.items():
            if "TAURI_SIGNING" in str(k):
                yield caminho + (k,), f"a chave `{k}`"
            if k == "secrets" and v == "inherit":
                yield caminho + (k,), "`secrets: inherit`"
            yield from _varrer(v, caminho + (k,))
    elif isinstance(no, list):
        for i, v in enumerate(no):
            yield from _varrer(v, caminho + (i,))
    elif isinstance(no, str):
        if "TAURI_SIGNING" in no:
            yield caminho, "uma referência a TAURI_SIGNING"
        if TOJSON_SECRETS.search(no):
            yield caminho, "`toJSON(secrets)`"


def _passo_em(wf: dict, caminho: tuple) -> dict | None:
    """O passo `jobs.<job>.steps[<i>]` que contém o caminho, ou None se não é de um passo."""
    if len(caminho) >= 4 and caminho[0] == "jobs" and caminho[2] == "steps":
        try:
            passo = wf["jobs"][caminho[1]]["steps"][caminho[3]]
        except (KeyError, IndexError, TypeError):
            return None
        return passo if isinstance(passo, dict) else None
    return None


def _aceito(wf: dict, caminho: tuple) -> bool:
    """Único lugar permitido: `jobs.<job>.steps[<i>].env.<CHAVE>` num passo `tauri build`
    (e só nele), fora dos jobs que nunca recebem a chave."""
    if len(caminho) != 6 or caminho[4] != "env" or caminho[5] not in CHAVES_ASSINATURA:
        return False
    if caminho[1] in JOBS_SEM_CHAVE:
        return False
    passo = _passo_em(wf, caminho)
    run = passo.get("run") if passo else None
    return isinstance(run, str) and "tauri build" in run and not INSTALA_PACOTES.search(run)


def violacoes(wf: dict) -> list[str]:
    """Mensagens (em português, com o caminho e a correção) para cada uso fora do lugar."""
    achadas = []
    vistos = set()
    for caminho, o_que in _varrer(wf):
        if caminho in vistos or _aceito(wf, caminho):
            continue
        vistos.add(caminho)
        onde = ".".join(str(p) for p in caminho)
        achadas.append(
            f"{o_que} em `{onde}` fora do lugar: a chave de assinatura só pode estar em "
            f"`jobs.<job>.steps[*].env` de um passo cujo `run` tem `tauri build` e não tem "
            f"`pip install`/`pyinstaller` (nem em env de workflow/job, with, run, smoke ou job `release`)"
        )
    return achadas


def _passos(wf: dict):
    """(job, índice, passo) de todos os passos do workflow."""
    for job, definicao in wf["jobs"].items():
        for i, passo in enumerate(definicao.get("steps", [])):
            yield job, i, passo


def _passo_run(wf: dict, *trechos: str) -> tuple[str, int, dict]:
    """Localiza por conteúdo do `run` (não por índice: sobrevive a reordenação)."""
    achados = [
        (job, i, passo)
        for job, i, passo in _passos(wf)
        if isinstance(passo.get("run"), str) and all(t in passo["run"] for t in trechos)
    ]
    assert achados, f"nenhum passo com run contendo {trechos} no release.yml"
    return achados[0]


@pytest.fixture
def release() -> dict:
    return _carregar(RELEASE_YML)


def test_assinatura_release_real_sem_violacoes(release):
    assert violacoes(release) == []


def test_assinatura_nao_passa_no_vacuo(release):
    # Passo do backend: pip install + pyinstaller, sem a chave.
    _, _, pip = _passo_run(release, "pip install", "pyinstaller")
    assert not any("TAURI_SIGNING" in str(k) for k in pip.get("env", {}))
    # Smoke do sidecar: existe e não recebe a chave.
    _, _, smoke = _passo_run(release, "/api/health")
    assert not any("TAURI_SIGNING" in str(k) for k in smoke.get("env", {}))
    # Pelo menos dois `tauri build` (macOS e Windows), cada um com a chave e a senha no env.
    builds = [
        passo for _, _, passo in _passos(release) if isinstance(passo.get("run"), str) and "tauri build" in passo["run"]
    ]
    assert len(builds) >= 2, f"esperava >= 2 passos `tauri build`, achei {len(builds)}"
    for passo in builds:
        for chave in CHAVES_ASSINATURA:
            assert chave in passo.get("env", {}), f"o passo `{passo.get('name')}` perdeu {chave}"


def test_assinatura_jobs_release_e_guarda_sem_a_chave(release):
    for job in JOBS_SEM_CHAVE:
        assert job in release["jobs"], f"o job `{job}` sumiu do release.yml"
        assert "TAURI_SIGNING" not in yaml.safe_dump(release["jobs"][job]), f"o job `{job}` não pode ver a chave"


def _mut_env_workflow(wf):
    wf.setdefault("env", {})["TAURI_SIGNING_PRIVATE_KEY"] = "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"


def _mut_env_job_build(wf):
    wf["jobs"]["build"].setdefault("env", {})["TAURI_SIGNING_PRIVATE_KEY"] = "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"


def _mut_env_passo_pip(wf):
    _, _, passo = _passo_run(wf, "pip install", "pyinstaller")
    passo.setdefault("env", {})["TAURI_SIGNING_PRIVATE_KEY"] = "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"


def _mut_env_passo_smoke(wf):
    _, _, passo = _passo_run(wf, "/api/health")
    passo.setdefault("env", {})["TAURI_SIGNING_PRIVATE_KEY_PASSWORD"] = "x"


def _mut_with_de_passo(wf):
    _, _, passo = _passo_run(wf, "npm ci")
    passo["with"] = {"chave": "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"}


def _mut_referencia_no_run(wf):
    _, _, passo = _passo_run(wf, "pip install", "pyinstaller")
    passo["run"] += '\necho "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"\n'


def _mut_chave_no_job_release(wf):
    wf["jobs"]["release"]["steps"][0]["env"] = {"TAURI_SIGNING_PRIVATE_KEY": "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"}


def _mut_env_job_release(wf):
    wf["jobs"]["release"]["env"] = {"TAURI_SIGNING_PRIVATE_KEY": "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"}


def _mut_secrets_inherit(wf):
    wf["jobs"]["release"]["secrets"] = "inherit"


def _mut_tojson_secrets(wf):
    wf["jobs"]["build"].setdefault("env", {})["TODOS"] = "${{ toJSON(secrets) }}"


def _mut_run_tauri_com_pip_install(wf):
    _, _, passo = _passo_run(wf, "tauri build")
    passo["run"] += "\npip install -r x\n"


def _mut_run_tauri_com_pyinstaller(wf):
    _, _, passo = _passo_run(wf, "tauri build")
    passo["run"] = "pyinstaller backend/desktop.spec && " + passo["run"]


def _mut_chave_em_passo_sem_tauri_build(wf):
    _, _, passo = _passo_run(wf, "npm ci")
    passo.setdefault("env", {})["TAURI_SIGNING_PRIVATE_KEY"] = "${{ secrets.TAURI_SIGNING_PRIVATE_KEY }}"


@pytest.mark.parametrize(
    "mutante",
    [
        _mut_env_workflow,
        _mut_env_job_build,
        _mut_env_passo_pip,
        _mut_env_passo_smoke,
        _mut_with_de_passo,
        _mut_referencia_no_run,
        _mut_chave_no_job_release,
        _mut_env_job_release,
        _mut_secrets_inherit,
        _mut_tojson_secrets,
        _mut_run_tauri_com_pip_install,
        _mut_run_tauri_com_pyinstaller,
        _mut_chave_em_passo_sem_tauri_build,
    ],
    ids=lambda f: f.__name__.removeprefix("_mut_"),
)
def test_assinatura_reprova_mutantes(release, mutante):
    assert violacoes(release) == [], "o workflow real deveria estar limpo antes do mutante"
    mutado = copy.deepcopy(release)
    mutante(mutado)
    assert violacoes(mutado), f"{mutante.__name__}: o verificador deixou passar uma violação real"
