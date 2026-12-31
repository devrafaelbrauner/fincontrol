"""`deploy/Caddyfile` e a documentação da integração com o Jarvis (provas de TEXTO).

O `caddy` não roda na suíte: a validação real é a do `deploy/deploy.sh` na VPS. O que dá para
provar aqui é a estrutura: a linha de `import` fora de qualquer bloco, a recusa pública da
integração antes do `@backend` e a ordem de operação que a documentação manda seguir.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CADDYFILE = RAIZ / "deploy" / "Caddyfile"
DOC = RAIZ / "docs" / "integracao-jarvis.md"


def linhas_com_profundidade():
    """(número, texto, profundidade de chaves ANTES da linha), sem comentários nem vazias."""
    profundidade = 0
    for n, bruta in enumerate(CADDYFILE.read_text(encoding="utf-8").splitlines(), start=1):
        texto = bruta.strip()
        if not texto or texto.startswith("#"):
            continue
        yield n, texto, profundidade
        # Chaves de placeholders (`{$VAR}`, `{path}`) abrem e fecham na mesma palavra.
        sem_placeholders = re.sub(r"\{[^{}\s]*\}", "", texto)
        profundidade += sem_placeholders.count("{") - sem_placeholders.count("}")


def primeira(prefixo):
    return next(n for n, t, _ in linhas_com_profundidade() if t.startswith(prefixo))


def test_o_import_do_jarvis_esta_fora_dos_blocos_entre_as_opcoes_globais_e_o_site():
    imports = [(n, d) for n, t, d in linhas_com_profundidade() if t == "import /etc/caddy/sites/*.caddy"]
    assert len(imports) == 1
    n, profundidade = imports[0]
    assert profundidade == 0
    # Depois do bloco de opções globais (que tem de ser o primeiro) e antes do site.
    assert primeira("{") < n < primeira("{$FINCONTROL_DOMAIN}")
    # Um único `import` no arquivo: nada além do glob do Jarvis.
    assert sum(1 for _, t, _ in linhas_com_profundidade() if t.startswith("import ")) == 1


def test_o_arquivo_fecha_todas_as_chaves():
    ultimas = list(linhas_com_profundidade())
    n, texto, profundidade = ultimas[-1]
    assert texto == "}" and profundidade == 1


def test_integracao_e_recusada_com_404_antes_do_backend():
    linhas = list(linhas_com_profundidade())
    textos = {t: n for n, t, _ in linhas}

    matcher = next(t for t in textos if t.startswith("@integracao path"))
    caminhos = matcher.split()[2:]
    # O prefixo e a raiz sem barra final: a rota exata também não passa.
    assert "/api/integracao/*" in caminhos and "/api/integracao" in caminhos
    # Sem `%` no padrão: com ele o Caddy compara o caminho ESCAPADO e `/api/%69ntegracao` passaria.
    assert not any("%" in c or "//" in c for c in caminhos)
    assert textos["handle @integracao {"] < textos["handle @backend {"]
    assert textos[matcher] < textos["handle @backend {"]

    # O handle responde 404 e mais nada.
    inicio = textos["handle @integracao {"]
    corpo = [t for n, t, _ in linhas if inicio < n < inicio + 4]
    assert corpo[0] == "respond 404" and corpo[1] == "}"

    # O backend continua recebendo /api/* e /calendar/*.
    backend = next(t for t in textos if t.startswith("@backend path"))
    assert backend.split()[2:] == ["/api/*", "/calendar/*"]


def test_nenhum_outro_handle_passa_a_integracao_antes_da_recusa():
    # `handle` é avaliado na ordem do arquivo: nada que case /api/integracao vem antes do 404.
    antes = []
    for n, t, d in linhas_com_profundidade():
        if t == "handle @integracao {":
            break
        if d == 1 and (t.startswith("handle") or t.startswith("reverse_proxy") or t.startswith("route")):
            antes.append(t)
    assert antes == []


def test_documentacao_manda_copiar_o_caddyfile_antes_do_deploy():
    doc = DOC.read_text(encoding="utf-8")
    bloco = re.search(r"```bash\n(cd /opt/fincontrol\n.*?)```", doc, re.S)
    assert bloco, "a seção de atualização da VPS tem de ter o bloco de comandos"
    comandos = bloco.group(1)
    pull = comandos.index("git pull --ff-only")
    copia = comandos.index("cp deploy/Caddyfile /etc/caddy/Caddyfile")
    deploy = comandos.index("./deploy/deploy.sh")
    assert pull < copia < deploy
    # E a doc avisa o que acontece se o cp for esquecido, e o caminho do arquivo personalizado.
    assert "FALHA: aplique com" in doc
    assert "FINCONTROL_CADDY_MANUAL=1" in doc
    assert doc.count("Caddyfile") >= 2


def test_documentacao_diz_que_o_pr_de_integracao_nao_remove_nada_e_a_ordem_da_remocao():
    doc = " ".join(DOC.read_text(encoding="utf-8").split())  # quebras de linha não contam
    assert "Não remove nada" in doc
    assert "importar, conferir, só então mesclar a remoção da tela" in doc.lower()
    assert "importar antes de mesclar" not in doc.lower()


def test_documentacao_cita_variavel_comandos_e_import():
    doc = DOC.read_text(encoding="utf-8")
    for texto in (
        "FINCONTROL_AVISOS_VENCIMENTO",
        "python -m app.token_integracao",
        "python -m app.exportar_lembretes_pessoais",
        "/etc/caddy/sites/*.caddy",
        "avisos_vencimento_ativos",
        "variavel_avisos_vencimento_ligada",
    ):
        assert texto in doc


def test_documentacao_e_exemplos_nao_trazem_token_nem_dado_real():
    for arquivo in (DOC, RAIZ / "CHANGELOG.md", RAIZ / "docs" / "contratos" / "lembretes-pessoais-v1.json"):
        assert not re.search(r"fcint_[A-Za-z0-9_-]{43}", arquivo.read_text(encoding="utf-8")), arquivo.name
    assert "fcint_<token>" in DOC.read_text(encoding="utf-8")


def test_comandos_do_token_carregam_o_env():
    """Sem o `.env` o comando recusa com `FINCONTROL_ENV ausente`: os três levam o `set -a`."""
    linhas = [l for l in DOC.read_text(encoding="utf-8").splitlines() if "-m app.token_integracao" in l]
    assert {l.split("token_integracao ")[1].split()[0].strip("'") for l in linhas} == {"criar", "listar", "revogar"}
    for linha in linhas:
        assert "set -a; . ./.env; set +a;" in linha, linha


def test_voltar_atras_religa_o_fincontrol_antes_de_tirar_o_dia_de_corte():
    """Tirar o dia de corte do Jarvis antes de religar o FinControl deixa um intervalo sem aviso."""
    doc = " ".join(DOC.read_text(encoding="utf-8").split())
    assert "religue o FinControl primeiro" in doc
    assert doc.index("religue o FinControl primeiro") < doc.index("só então tire o dia de corte")
    assert "desligar os avisos no Jarvis" not in doc
