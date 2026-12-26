"""Rota mutável de linha versionada TEM de conferir `If-Match`.

Hoje a regra "PATCH/DELETE de linha versionada confere a versão" é uma
convenção silenciosa: uma rota nova sem o cabeçalho passaria despercebida e
voltaria o last-write-wins que `conferir_versao` existe para impedir. Este
arquivo transforma a convenção em contrato verificado.

O cabeçalho continua OPCIONAL em runtime (é o que `test_concorrencia.py`
afirma); aqui só se garante que cada rota registrada o declara e que o handler
chama `conferir_versao` de verdade.

Por que não iterar `app.routes` direto: no FastAPI 0.165 o `include_router`
deixa objetos `_IncludedRouter` sem `.path` na lista, e uma varredura que lê
`.path` ali enxerga quase nada — fica verde sem checar coisa alguma. Por isso
a varredura usa `iter_route_contexts`, que achata a árvore, e um teste de
sanidade falha se ela voltar vazia.

Escopo: rota mutável = PATCH/PUT/DELETE, ou POST com parâmetro de caminho
(ação sobre linha existente). Criação de coleção (POST sem parâmetro de
caminho, p.ex. /api/categorias) não tem linha anterior para conferir e fica
fora da classificação; as duas rotas de coleção que ATUALIZAM linha versionada
(`categorizar-lote` e `lote`) estão listadas à mão em EXCECOES.

Limite conhecido: a associação rota -> tabela é o REGISTRO, escrito à mão
(nunca inferida do texto do caminho). O espião prova que o handler chama
`conferir_versao` com a tabela registrada; não prova que o UPDATE escreve nessa
mesma tabela — isso continua sendo revisão de código.
"""

import re
import sys

import pytest
from fastapi import APIRouter, FastAPI, Header
from fastapi.routing import APIRoute, iter_route_contexts

from app.db import connect
from app.main import app
from app.util import TABELAS_VERSIONADAS, ConflitoDeVersao

_METODOS_IGNORADOS = frozenset({"HEAD", "OPTIONS"})


# ---------- varredura achatada ----------

def rotas_efetivas(rotas=None):
    """Contextos de rota efetivos (caminho com prefixos, métodos, endpoint)."""
    rotas = app.routes if rotas is None else rotas
    return [c for c in iter_route_contexts(rotas) if isinstance(c.original_route, APIRoute)]


def chaves_da_rota(contexto):
    """`(método, caminho)` de cada método da rota, sem HEAD/OPTIONS."""
    return [(m, contexto.path) for m in sorted(contexto.methods) if m not in _METODOS_IGNORADOS]


def rotas_por_chave(contextos):
    return {chave: c for c in contextos for chave in chaves_da_rota(c)}


def declara_if_match(contexto):
    return "If-Match" in [p.alias for p in contexto.original_route.dependant.header_params]


def espionar_conferir_versao(monkeypatch, contexto):
    """Troca `conferir_versao` no módulo do handler por um espião que sempre conflita.

    `setattr` SEM `raising=False`: se o router deixar de importar o nome, o
    teste falha em vez de passar sem espionar nada.
    """
    chamadas = []

    def espiao(db, tabela, id_, if_match, coluna_id="id"):
        chamadas.append((tabela, id_, if_match, coluna_id))
        raise ConflitoDeVersao(7)

    modulo = sys.modules[contexto.endpoint.__module__]
    monkeypatch.setattr(modulo, "conferir_versao", espiao)
    return chamadas


def caminho_concreto(caminho, id_=1):
    return re.sub(r"\{[^}]+\}", str(id_), caminho)


# ---------- sanidade: a varredura enxerga as rotas de verdade ----------

def test_varredura_nao_e_vacua():
    por_chave = rotas_por_chave(rotas_efetivas())
    apis = {c for c in por_chave if c[1].startswith("/api/")}
    assert len(apis) > 60, f"varredura enxergou só {len(apis)} rotas de API (vacua?)"
    assert ("PATCH", "/api/compromissos/{compromisso_id}") in por_chave
    assert ("DELETE", "/api/orcamentos/{categoria_id}") in por_chave


# ---------- registro: rota -> tabela (mantido à mão) ----------

# Toda rota daqui declara `If-Match` e chama `conferir_versao` com a tabela ao
# lado. Rota nova de linha versionada: acrescente aqui (e ao handler).
REGISTRO = {
    ("PATCH", "/api/categorias/{categoria_id}"): "categorias",
    ("PATCH", "/api/contas-fixas/{conta_id}"): "contas_fixas",
    ("DELETE", "/api/contas-fixas/{conta_id}"): "contas_fixas",
    ("POST", "/api/contas-fixas/lancamentos/{lancamento_id}/pagar"): "lancamentos_fixos",
    ("PATCH", "/api/contas-fixas/lancamentos/{lancamento_id}/anexo"): "lancamentos_fixos",
    ("POST", "/api/contas-fixas/lancamentos/{lancamento_id}/desfazer-pagamento"): "lancamentos_fixos",
    ("PATCH", "/api/contas-bancarias/{conta_id}"): "contas_bancarias",
    ("DELETE", "/api/contas-bancarias/{conta_id}"): "contas_bancarias",
    ("PATCH", "/api/transferencias/{transferencia_id}"): "transferencias",
    ("DELETE", "/api/transferencias/{transferencia_id}"): "transferencias",
    ("PATCH", "/api/variaveis/parcelado/{parcelamento_id}"): "parcelamentos",
    ("DELETE", "/api/variaveis/parcelado/{parcelamento_id}"): "parcelamentos",
    ("PATCH", "/api/variaveis/{lancamento_id}"): "lancamentos_variaveis",
    ("DELETE", "/api/variaveis/{lancamento_id}"): "lancamentos_variaveis",
    ("POST", "/api/variaveis/{lancamento_id}/desdobrar"): "lancamentos_variaveis",
    ("POST", "/api/variaveis/{lancamento_id}/desfazer-desdobramento"): "lancamentos_variaveis",
    ("PATCH", "/api/entradas/{entrada_id}"): "entradas",
    ("DELETE", "/api/entradas/{entrada_id}"): "entradas",
    ("PATCH", "/api/metas/{meta_id}"): "metas",
    ("DELETE", "/api/metas/{meta_id}"): "metas",
    ("PATCH", "/api/metas/{meta_id}/itens/{item_id}"): "metas_itens",
    ("DELETE", "/api/metas/{meta_id}/itens/{item_id}"): "metas_itens",
    ("PATCH", "/api/compromissos/{compromisso_id}"): "compromissos",
    ("DELETE", "/api/compromissos/{compromisso_id}"): "compromissos",
    ("PUT", "/api/orcamentos/{categoria_id}"): "orcamentos",
    ("DELETE", "/api/orcamentos/{categoria_id}"): "orcamentos",
    ("PATCH", "/api/lembretes/{lembrete_id}"): "lembretes",
    ("DELETE", "/api/lembretes/{lembrete_id}"): "lembretes",
}

# `metas_aportes` é versionada, mas só existe o POST de criação (não há rota de
# edição nem de remoção que pudesse conferir versão).
SEM_ROTA_MUTAVEL = frozenset({"metas_aportes"})

# Categorias de exceção e o que cada uma exige da tabela citada.
CATEGORIAS_EXCECAO = frozenset({
    "tabela_nao_versionada", "sem_escrita_versionada", "filho_criado",
    "ia_adiado", "lote_versao_no_corpo",
})

# Rotas mutáveis (ou de coleção que atualizam linha versionada) que NÃO exigem
# If-Match, cada uma com categoria, tabela tocada e o motivo.
EXCECOES = {
    # -- tabela fora de TABELAS_VERSIONADAS (nada a conferir) --
    ("PATCH", "/api/auth/webauthn/credenciais/{cred_id}"): (
        "tabela_nao_versionada", "webauthn_credenciais", "renomear passkey; tabela sem coluna de versão"),
    ("DELETE", "/api/auth/webauthn/credenciais/{cred_id}"): (
        "tabela_nao_versionada", "webauthn_credenciais", "remover passkey; tabela sem coluna de versão"),
    ("POST", "/api/contas-bancarias/{conta_id}/saldos"): (
        "tabela_nao_versionada", "saldos_conta",
        "saldo por data; test_versao_da_linha_nao_e_a_data_do_saldo pina que a versão da conta não muda"),
    ("DELETE", "/api/contas-bancarias/{conta_id}/saldos/{saldo_id}"): (
        "tabela_nao_versionada", "saldos_conta", "remover saldo por data; a versão da conta não muda"),
    ("PATCH", "/api/regras/{regra_id}"): (
        "tabela_nao_versionada", "regras", "regras não são versionadas por decisão da fase 4"),
    ("DELETE", "/api/regras/{regra_id}"): (
        "tabela_nao_versionada", "regras", "regras não são versionadas por decisão da fase 4"),
    ("DELETE", "/api/anexos/{anexo_id}"): (
        "tabela_nao_versionada", "anexos", "anexo é blob imutável: só existe ou não existe"),
    ("PUT", "/api/ia/config"): (
        "tabela_nao_versionada", "config", "chave-valor de configuração, última gravação vence"),
    ("DELETE", "/api/ia/config"): (
        "tabela_nao_versionada", "config", "chave-valor de configuração"),
    ("POST", "/api/ia/extrair/{anexo_id}"): (
        "tabela_nao_versionada", "anexos", "grava o JSON extraído no anexo, que não é versionado"),
    ("POST", "/api/ia/insights/{competencia}"): (
        "tabela_nao_versionada", "insights_cache", "cache regenerável por competência"),
    ("DELETE", "/api/ia/conversa"): (
        "tabela_nao_versionada", "conversa_mensagens", "limpa o histórico do chat inteiro"),
    # -- só leitura de linha versionada: não grava nada --
    ("POST", "/api/ia/extrair-itens/{anexo_id}"): (
        "sem_escrita_versionada", None, "só devolve sugestões; não grava"),
    ("POST", "/api/ia/planejar-meta/{meta_id}"): (
        "sem_escrita_versionada", None, "só devolve sugestões; o usuário aceita as que quiser"),
    ("POST", "/api/ia/plano-compromisso/{compromisso_id}"): (
        "sem_escrita_versionada", None, "só devolve parcelas sugeridas; não grava"),
    # -- INSERT de linha filha: não toca a versão da linha-mãe --
    ("POST", "/api/metas/{meta_id}/itens"): (
        "filho_criado", "metas_itens", "só INSERT de item novo; a versão da meta não muda"),
    ("POST", "/api/metas/{meta_id}/aportes"): (
        "filho_criado", "metas_aportes", "só INSERT de aporte; a versão da meta não muda"),
    ("POST", "/api/compromissos/{compromisso_id}/pagamentos"): (
        "filho_criado", "lancamentos_variaveis", "só INSERT de lançamento; a versão do compromisso não muda"),
    # -- adiado: atualizam linha versionada sem If-Match (TAREFAS_PENDENTES: IA-VERSAO) --
    ("POST", "/api/ia/categorizar-lote"): (
        "ia_adiado", "lancamentos_variaveis", "UPDATE de categoria em lote; endurecimento adiado"),
    ("POST", "/api/ia/estrategia-meta/{meta_id}"): (
        "ia_adiado", "metas", "UPDATE do texto da estratégia; endurecimento adiado"),
    ("POST", "/api/ia/orientacao-compromisso/{compromisso_id}"): (
        "ia_adiado", "compromissos", "UPDATE do texto de orientação; endurecimento adiado"),
    # -- versão por item no corpo --
    ("POST", "/api/lote"): (
        "lote_versao_no_corpo", "lancamentos_variaveis", "versão por item em ItemLote.versao, conferida inline"),
}


# ---------- verificador (puro: devolve problemas, não afirma) ----------

def e_mutavel(metodo, caminho):
    return metodo in {"PATCH", "PUT", "DELETE"} or (metodo == "POST" and "{" in caminho)


def verificar(contextos, registro, excecoes, tabelas_versionadas, sem_rota):
    problemas = []
    por_chave = rotas_por_chave(contextos)

    for chave in sorted(por_chave):
        if e_mutavel(*chave) and chave not in registro and chave not in excecoes:
            problemas.append(f"classifique esta rota: {chave[0]} {chave[1]}")

    for nome, entradas in (("REGISTRO", registro), ("EXCECOES", excecoes)):
        for chave in sorted(entradas):
            if chave not in por_chave:
                problemas.append(f"entrada obsoleta em {nome}: {chave[0]} {chave[1]}")
    for chave in sorted(set(registro) & set(excecoes)):
        problemas.append(f"rota em REGISTRO e em EXCECOES: {chave[0]} {chave[1]}")

    for chave, tabela in sorted(registro.items()):
        if chave in por_chave and not declara_if_match(por_chave[chave]):
            problemas.append(f"sem If-Match: {chave[0]} {chave[1]}")
        if tabela not in tabelas_versionadas:
            problemas.append(f"tabela fora de TABELAS_VERSIONADAS: {chave[0]} {chave[1]} -> {tabela}")

    cobertas = set(registro.values()) | set(sem_rota)
    for chave, (categoria, tabela, _motivo) in sorted(excecoes.items()):
        rotulo = f"{chave[0]} {chave[1]}"
        versionada = tabela in tabelas_versionadas
        if categoria not in CATEGORIAS_EXCECAO:
            problemas.append(f"categoria de exceção desconhecida: {rotulo} -> {categoria}")
        elif categoria == "tabela_nao_versionada" and (tabela is None or versionada):
            problemas.append(f"exceção tabela_nao_versionada cita tabela versionada ou vazia: {rotulo} -> {tabela}")
        elif categoria == "sem_escrita_versionada" and versionada:
            problemas.append(f"exceção sem_escrita_versionada cita tabela versionada: {rotulo} -> {tabela}")
        elif categoria in {"filho_criado", "ia_adiado", "lote_versao_no_corpo"} and not versionada:
            problemas.append(f"exceção {categoria} precisa citar tabela versionada: {rotulo} -> {tabela}")
        if categoria in {"filho_criado", "ia_adiado"} and versionada:
            cobertas.add(tabela)

    for tabela in sorted(set(tabelas_versionadas) - cobertas):
        problemas.append(f"tabela versionada sem cobertura: {tabela}")
    for tabela in sorted(set(sem_rota) - set(tabelas_versionadas)):
        problemas.append(f"SEM_ROTA_MUTAVEL cita tabela não versionada: {tabela}")
    return problemas


def test_o_app_real_esta_totalmente_classificado():
    assert verificar(rotas_efetivas(), REGISTRO, EXCECOES, TABELAS_VERSIONADAS, SEM_ROTA_MUTAVEL) == []


def test_o_registro_tem_as_28_rotas_esperadas():
    assert len(REGISTRO) == 28


# ---------- controles negativos: o verificador acusa o que deve acusar ----------

def _app_sintetico():
    """App mínimo com os três defeitos possíveis de rota (montado via include_router, como o real)."""
    router = APIRouter(prefix="/itens")

    @router.patch("/{item_id}")
    def editar_sem_cabecalho(item_id: int):
        return {}

    @router.delete("/{item_id}")
    def remover_com_cabecalho(item_id: int, if_match: str | None = Header(default=None, alias="If-Match")):
        return {}

    @router.post("/{item_id}/acao")
    def acao(item_id: int):
        return {}

    sintetico = FastAPI()
    sintetico.include_router(router, prefix="/api")
    return sintetico


PATCH_SINT = ("PATCH", "/api/itens/{item_id}")
DELETE_SINT = ("DELETE", "/api/itens/{item_id}")
POST_SINT = ("POST", "/api/itens/{item_id}/acao")
VERSIONADAS_SINT = frozenset({"compromissos"})

# Classificação completa e correta do app sintético: o PATCH sem cabeçalho é
# uma exceção declarada, o DELETE está registrado.
REGISTRO_SINT = {DELETE_SINT: "compromissos"}
EXCECOES_SINT = {
    PATCH_SINT: ("tabela_nao_versionada", "regras", "sem versão"),
    POST_SINT: ("sem_escrita_versionada", None, "só lê"),
}


def _problemas_sinteticos(registro, excecoes, versionadas=VERSIONADAS_SINT, sem_rota=frozenset()):
    return verificar(rotas_efetivas(_app_sintetico().routes), registro, excecoes, versionadas, sem_rota)


def test_controle_app_sintetico_bem_classificado_nao_acusa_nada():
    assert _problemas_sinteticos(REGISTRO_SINT, EXCECOES_SINT) == []


@pytest.mark.parametrize(
    "registro, excecoes, versionadas, esperado",
    [
        pytest.param(
            {**REGISTRO_SINT, PATCH_SINT: "compromissos"},
            {POST_SINT: EXCECOES_SINT[POST_SINT]},
            VERSIONADAS_SINT,
            "sem If-Match: PATCH /api/itens/{item_id}",
            id="rota_registrada_sem_header",
        ),
        pytest.param(
            REGISTRO_SINT,
            {PATCH_SINT: EXCECOES_SINT[PATCH_SINT]},
            VERSIONADAS_SINT,
            "classifique esta rota: POST /api/itens/{item_id}/acao",
            id="rota_mutavel_nao_classificada",
        ),
        pytest.param(
            {**REGISTRO_SINT, ("PATCH", "/api/fantasma/{x}"): "compromissos"},
            EXCECOES_SINT,
            VERSIONADAS_SINT,
            "entrada obsoleta em REGISTRO: PATCH /api/fantasma/{x}",
            id="entrada_obsoleta_no_registro",
        ),
        pytest.param(
            REGISTRO_SINT,
            {**EXCECOES_SINT, ("DELETE", "/api/fantasma/{x}"): ("sem_escrita_versionada", None, "x")},
            VERSIONADAS_SINT,
            "entrada obsoleta em EXCECOES: DELETE /api/fantasma/{x}",
            id="entrada_obsoleta_nas_excecoes",
        ),
        pytest.param(
            {DELETE_SINT: "tabela_inventada"},
            EXCECOES_SINT,
            VERSIONADAS_SINT,
            "tabela fora de TABELAS_VERSIONADAS: DELETE /api/itens/{item_id} -> tabela_inventada",
            id="tabela_do_registro_nao_versionada",
        ),
        pytest.param(
            REGISTRO_SINT,
            {**EXCECOES_SINT, PATCH_SINT: ("tabela_nao_versionada", "compromissos", "agora é versionada")},
            VERSIONADAS_SINT,
            "exceção tabela_nao_versionada cita tabela versionada ou vazia: PATCH /api/itens/{item_id}",
            id="excecao_cita_tabela_que_virou_versionada",
        ),
        pytest.param(
            REGISTRO_SINT,
            EXCECOES_SINT,
            VERSIONADAS_SINT | {"metas"},
            "tabela versionada sem cobertura: metas",
            id="tabela_versionada_sem_cobertura",
        ),
    ],
)
def test_controle_verificador_acusa_o_defeito(registro, excecoes, versionadas, esperado):
    problemas = _problemas_sinteticos(registro, excecoes, versionadas)
    assert any(esperado in p for p in problemas), f"esperava acusar {esperado!r}; veio {problemas}"


# ---------- espião: o handler REALMENTE confere a versão ----------

# Corpos válidos para as rotas que falham a validação (422) antes do handler.
CORPOS = {
    ("PATCH", "/api/variaveis/parcelado/{parcelamento_id}"): {"categoria_id": None},
    ("POST", "/api/variaveis/{lancamento_id}/desdobrar"): {
        "parcelas": [{"valor_cents": 100}, {"valor_cents": 100}]},
    ("PATCH", "/api/entradas/{entrada_id}"): {"conta_id": None},
    ("PUT", "/api/orcamentos/{categoria_id}"): {"limite_cents": 100},
}


def _categoria_variavel():
    """O orçamento consulta a categoria ANTES de conferir a versão: precisa existir e ser variável."""
    conn = connect()
    try:
        return conn.execute("SELECT id FROM categorias WHERE tipo = 'variavel' ORDER BY id LIMIT 1").fetchone()["id"]
    finally:
        conn.close()


@pytest.mark.parametrize("chave", sorted(REGISTRO), ids=lambda c: f"{c[0]} {c[1]}")
def test_espiao_rota_registrada_confere_a_versao(chave, autenticado, monkeypatch):
    metodo, caminho = chave
    contexto = rotas_por_chave(rotas_efetivas())[chave]
    assert declara_if_match(contexto), f"{metodo} {caminho} não declara If-Match"

    id_ = _categoria_variavel() if caminho.startswith("/api/orcamentos/") else 1
    chamadas = espionar_conferir_versao(monkeypatch, contexto)
    r = autenticado.request(
        metodo, caminho_concreto(caminho, id_), json=CORPOS.get(chave, {}), headers={"If-Match": "9999"})

    assert r.status_code == 409, f"{metodo} {caminho}: {r.status_code} {r.text}"
    coluna = "categoria_id" if caminho.startswith("/api/orcamentos/") else "id"
    assert chamadas == [(REGISTRO[chave], id_, "9999", coluna)]
