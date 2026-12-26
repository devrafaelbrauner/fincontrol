"""PATCH seguro: o nome da coluna nunca vem de fora.

Os PATCH montam o `UPDATE ... SET col = ?` por interpolação do nome da coluna.
`montar_set` fecha isso numa lista por tabela e RECUSA chave extra em vez de
ignorá-la em silêncio (o que escondia o erro). Aqui: o contrato do helper e, por
sítio, a injeção de uma coluna REAL (`versao`) — se o guard faltasse, a escrita
teria sucesso silencioso, o sinal mais forte de que o teste de fato barra.
"""

import ast
from pathlib import Path

import pytest

import app
from app.db import connect
from app.util import ColunaNaoPermitida, montar_set

from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.execute("DELETE FROM categorias WHERE nome LIKE 'patch-colunas-%'")
    conn.commit()
    conn.close()


# ---------- o helper ----------

def test_montar_set_preserva_ordem_e_valores():
    sets, valores = montar_set({"cor": "#aabbcc", "nome": "x"}, frozenset({"nome", "cor"}))
    assert sets == "cor = ?, nome = ?"
    assert valores == ("#aabbcc", "x")


def test_montar_set_vazio_devolve_vazio():
    assert montar_set({}, frozenset({"nome"})) == ("", ())


@pytest.mark.parametrize("chave", [
    "versao", "id", "atualizado_em", "nome = 'x', versao", "1=1; --",
])
def test_montar_set_recusa_chave_fora_da_lista(chave):
    campos = {"nome": "valido", chave: "SEGREDO-NO-VALOR"}
    with pytest.raises(ColunaNaoPermitida) as exc:
        montar_set(campos, frozenset({"nome"}))
    assert chave in str(exc.value)
    assert "SEGREDO-NO-VALOR" not in str(exc.value)


# ---------- injeção por sítio ----------

def _injetar_versao(monkeypatch, modelo, coluna="versao", valor=999):
    """Faz o `model_dump` do modelo devolver também uma coluna REAL fora da lista."""
    original = modelo.model_dump
    monkeypatch.setattr(modelo, "model_dump", lambda self, **kw: {**original(self, **kw), coluna: valor})


def _linha(db, tabela, id_):
    # tabela vem de literais dos testes abaixo, nunca de entrada
    return dict(db.execute(f"SELECT * FROM {tabela} WHERE id = ?", (id_,)).fetchone())


def test_categorias_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.categorias import CategoriaPatch

    cid = autenticado.post("/api/categorias", json={"nome": "patch-colunas-cat", "tipo": "variavel"}).json()["id"]
    antes = _linha(db, "categorias", cid)

    _injetar_versao(monkeypatch, CategoriaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/categorias/{cid}", json={"nome": "Novo nome"})

    depois = _linha(db, "categorias", cid)
    assert depois == antes
    db.execute("DELETE FROM categorias WHERE id = ?", (cid,))
    db.commit()


def test_compromissos_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.compromissos import CompromissoPatch

    cid = autenticado.post("/api/compromissos", json={"nome": "patch-colunas-comp"}).json()["id"]
    antes = _linha(db, "compromissos", cid)

    _injetar_versao(monkeypatch, CompromissoPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/compromissos/{cid}", json={"nome": "Novo nome"})

    assert _linha(db, "compromissos", cid) == antes


def _meta(autenticado):
    r = autenticado.post("/api/metas", json={"nome": "patch-colunas-meta", "valor_total_cents": 100_000,
                                             "prazo": "2027-12-31"})
    return r.json()["id"]


def test_lembrete_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.lembretes_pessoais import LembretePatch

    lid = autenticado.post("/api/lembretes", json={"titulo": "patch-colunas-lembrete"}).json()["id"]
    antes = _linha(db, "lembretes", lid)

    _injetar_versao(monkeypatch, LembretePatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/lembretes/{lid}", json={"titulo": "Novo título"})

    assert _linha(db, "lembretes", lid) == antes


def test_meta_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.metas import MetaPatch

    mid = _meta(autenticado)
    antes = _linha(db, "metas", mid)

    _injetar_versao(monkeypatch, MetaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/metas/{mid}", json={"nome": "Novo nome"})

    assert _linha(db, "metas", mid) == antes


def test_item_de_meta_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.metas import ItemPatch

    mid = _meta(autenticado)
    iid = autenticado.post(f"/api/metas/{mid}/itens", json={"nome": "item", "valor_cents": 10}).json()["id"]
    antes = _linha(db, "metas_itens", iid)

    _injetar_versao(monkeypatch, ItemPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/metas/{mid}/itens/{iid}", json={"nome": "Novo nome"})

    assert _linha(db, "metas_itens", iid) == antes


def _conta(autenticado, nome):
    r = autenticado.post("/api/contas-bancarias", json={"banco": "Banco", "nome": nome})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_contas_bancarias_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.contas_bancarias import ContaPatch

    cid = _conta(autenticado, "patch-colunas-conta")
    antes = _linha(db, "contas_bancarias", cid)

    _injetar_versao(monkeypatch, ContaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/contas-bancarias/{cid}", json={"nome": "Novo nome"})

    assert _linha(db, "contas_bancarias", cid) == antes


def test_contas_fixas_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.contas_fixas import ContaFixaPatch

    r = autenticado.post("/api/contas-fixas", json={"nome": "patch-colunas-fixa", "dia_vencimento": 10,
                                                    "valor_estimado_cents": 1000})
    cid = r.json()["id"]
    antes = _linha(db, "contas_fixas", cid)

    _injetar_versao(monkeypatch, ContaFixaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/contas-fixas/{cid}", json={"nome": "Novo nome"})

    assert _linha(db, "contas_fixas", cid) == antes


def test_regras_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.regras import RegraPatch

    r = autenticado.post("/api/regras", json={
        "nome": "patch-colunas-regra",
        "quando": [{"campo": "descricao", "op": "contem", "valor": "mercado"}],
        "acoes": {"descricao": "reescrita"},
    })
    rid = r.json()["id"]
    antes = _linha(db, "regras", rid)

    # `regras` não tem `versao`: a coluna real injetada é `criado_em`.
    _injetar_versao(monkeypatch, RegraPatch, coluna="criado_em", valor="1999-01-01 00:00:00")
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/regras/{rid}", json={"nome": "Novo nome"})

    assert _linha(db, "regras", rid) == antes


def test_transferencias_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.transferencias import TransferenciaPatch

    origem = _conta(autenticado, "patch-colunas-origem")
    destino = _conta(autenticado, "patch-colunas-destino")
    r = autenticado.post("/api/transferencias", json={
        "data": "2026-08-01", "valor_cents": 1000,
        "conta_origem_id": origem, "conta_destino_id": destino,
    })
    tid = r.json()["id"]
    antes = _linha(db, "transferencias", tid)

    _injetar_versao(monkeypatch, TransferenciaPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/transferencias/{tid}", json={"descricao": "Nova"})

    assert _linha(db, "transferencias", tid) == antes


def _variavel(autenticado, **extra):
    r = autenticado.post("/api/variaveis", json={"descricao": "patch-colunas-var", "valor_cents": 1000,
                                                 "data": "2026-08-01", **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_variaveis_recusa_chave_injetada(db, autenticado, monkeypatch):
    from app.routers.variaveis import VariavelPatch

    vid = _variavel(autenticado)
    antes = _linha(db, "lancamentos_variaveis", vid)

    _injetar_versao(monkeypatch, VariavelPatch)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.patch(f"/api/variaveis/{vid}", json={"descricao": "Nova"})

    assert _linha(db, "lancamentos_variaveis", vid) == antes


def _categoria(autenticado, nome):
    return autenticado.post("/api/categorias", json={"nome": nome, "tipo": "variavel"}).json()["id"]


def test_lote_recusa_chave_injetada_em_variaveis(db, autenticado, monkeypatch):
    from app.routers.lote import AlteracoesLote

    cat = _categoria(autenticado, "patch-colunas-lote-v")
    vid = _variavel(autenticado)
    antes = _linha(db, "lancamentos_variaveis", vid)

    _injetar_versao(monkeypatch, AlteracoesLote)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.post("/api/lote", json={"itens": [{"tabela": "variavel", "id": vid}],
                                            "alteracoes": {"categoria_id": cat}})

    assert _linha(db, "lancamentos_variaveis", vid) == antes


def test_lote_recusa_chave_injetada_em_entradas(db, autenticado, monkeypatch):
    from app.routers.lote import AlteracoesLote

    cat = _categoria(autenticado, "patch-colunas-lote-e")
    eid = autenticado.post("/api/entradas", json={"descricao": "patch-colunas-ent", "valor_cents": 1000,
                                                  "data": "2026-08-01"}).json()["id"]
    antes = _linha(db, "entradas", eid)

    _injetar_versao(monkeypatch, AlteracoesLote)
    with pytest.raises(ColunaNaoPermitida):
        autenticado.post("/api/lote", json={"itens": [{"tabela": "entrada", "id": eid}],
                                            "alteracoes": {"categoria_id": cat}})

    assert _linha(db, "entradas", eid) == antes


def test_lote_forma_pagamento_com_entrada_segue_422_do_router(db, autenticado):
    cat = _categoria(autenticado, "patch-colunas-lote-m")
    vid = _variavel(autenticado)
    eid = autenticado.post("/api/entradas", json={"descricao": "patch-colunas-ent", "valor_cents": 1000,
                                                  "data": "2026-08-01"}).json()["id"]
    antes_v = _linha(db, "lancamentos_variaveis", vid)
    antes_e = _linha(db, "entradas", eid)

    r = autenticado.post("/api/lote", json={
        "itens": [{"tabela": "variavel", "id": vid}, {"tabela": "entrada", "id": eid}],
        "alteracoes": {"categoria_id": cat, "forma_pagamento": "pix"},
    })

    assert r.status_code == 422
    assert _linha(db, "lancamentos_variaveis", vid) == antes_v
    assert _linha(db, "entradas", eid) == antes_e


def test_patch_legitimo_continua_funcionando(db, autenticado):
    cid = autenticado.post("/api/compromissos", json={"nome": "patch-colunas-ok"}).json()["id"]
    assert autenticado.patch(f"/api/compromissos/{cid}", json={"nome": "Outro"}).status_code == 200
    row = _linha(db, "compromissos", cid)
    assert row["nome"] == "Outro" and row["versao"] == 2

    mid = _meta(autenticado)
    assert autenticado.patch(f"/api/metas/{mid}", json={"ativa": False}).status_code == 200
    assert _linha(db, "metas", mid)["ativa"] == 0

    iid = autenticado.post(f"/api/metas/{mid}/itens", json={"nome": "i", "valor_cents": 1}).json()["id"]
    assert autenticado.patch(f"/api/metas/{mid}/itens/{iid}", json={"valor_cents": 7}).status_code == 200
    assert _linha(db, "metas_itens", iid)["valor_cents"] == 7

    conta = _conta(autenticado, "patch-colunas-ok")
    assert autenticado.patch(f"/api/contas-bancarias/{conta}", json={"nome": "Outra"}).status_code == 200
    assert _linha(db, "contas_bancarias", conta)["nome"] == "Outra"

    vid = _variavel(autenticado)
    cat = _categoria(autenticado, "patch-colunas-lote-ok")
    assert autenticado.patch(f"/api/variaveis/{vid}", json={"categoria_id": cat}).status_code == 200
    r = autenticado.post("/api/lote", json={"itens": [{"tabela": "variavel", "id": vid}],
                                            "alteracoes": {"forma_pagamento": "pix", "data": "2026-09-01"}})
    assert r.status_code == 200 and r.json() == {"alterados": 1}
    row = _linha(db, "lancamentos_variaveis", vid)
    assert (row["forma_pagamento"], row["data"], row["versao"]) == ("pix", "2026-09-01", 3)


# ---------- as listas igualam o schema ----------

def _sitios():
    """(tabela, lista permitida, modelo Patch, campos que o modelo NÃO precisa cobrir)."""
    from app.routers import (
        categorias, compromissos, contas_bancarias, contas_fixas, lembretes_pessoais, lote,
        metas, regras, transferencias, variaveis,
    )

    por_tabela = lote.COLUNAS_EDITAVEIS_POR_TABELA
    return [
        ("categorias", categorias.COLUNAS_EDITAVEIS, categorias.CategoriaPatch, set()),
        ("compromissos", compromissos.COLUNAS_EDITAVEIS, compromissos.CompromissoPatch, set()),
        ("contas_bancarias", contas_bancarias.COLUNAS_EDITAVEIS, contas_bancarias.ContaPatch, set()),
        ("contas_fixas", contas_fixas.COLUNAS_EDITAVEIS, contas_fixas.ContaFixaPatch, set()),
        # `concluido` não é coluna: vira `concluido_em` fora do helper.
        ("lembretes", lembretes_pessoais.COLUNAS_EDITAVEIS, lembretes_pessoais.LembretePatch, {"concluido"}),
        ("metas", metas.COLUNAS_EDITAVEIS_META, metas.MetaPatch, set()),
        ("metas_itens", metas.COLUNAS_EDITAVEIS, metas.ItemPatch, set()),
        ("regras", regras.COLUNAS_EDITAVEIS, regras.RegraPatch, set()),
        ("transferencias", transferencias.COLUNAS_EDITAVEIS, transferencias.TransferenciaPatch, set()),
        ("lancamentos_variaveis", variaveis.COLUNAS_EDITAVEIS, variaveis.VariavelPatch, set()),
        ("lancamentos_variaveis", por_tabela["lancamentos_variaveis"], lote.AlteracoesLote, set()),
        # `entradas` não tem `forma_pagamento`: o lote a recusa com 422 antes do helper.
        ("entradas", por_tabela["entradas"], lote.AlteracoesLote, {"forma_pagamento"}),
    ]


@pytest.mark.parametrize("indice", range(12))
def test_lista_permitida_igual_ao_schema_e_ao_modelo(db, indice):
    tabela, lista, modelo, sem_coluna = _sitios()[indice]
    # a tabela vem da lista fixa acima, nunca de entrada
    colunas = {r["name"] for r in db.execute(f"PRAGMA table_info({tabela})")}
    assert lista <= colunas, f"{tabela}: colunas inexistentes na lista: {sorted(lista - colunas)}"
    esperado = set(modelo.model_fields) - sem_coluna
    assert lista >= esperado, f"{tabela}: campo do modelo fora da lista: {sorted(esperado - lista)}"
    assert not lista & {"id", "versao", "atualizado_em", "criado_em"}


def test_lote_lista_por_tabela_cobre_as_duas_tabelas_do_laco():
    from app.routers.lote import COLUNAS_EDITAVEIS_POR_TABELA, TABELAS

    assert set(COLUNAS_EDITAVEIS_POR_TABELA) == set(TABELAS.values())


# ---------- guarda por AST: SET interpolado só com o helper ----------

def _termina_em_set_interpolado(juntado: ast.JoinedStr) -> bool:
    partes = juntado.values
    return any(
        isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.endswith("SET ")
        and isinstance(b, ast.FormattedValue)
        for a, b in zip(partes, partes[1:])
    )


def _chama_montar_set(funcao) -> bool:
    for no in ast.walk(funcao):
        if isinstance(no, ast.Call):
            f = no.func
            if (isinstance(f, ast.Name) and f.id == "montar_set") or (
                isinstance(f, ast.Attribute) and f.attr == "montar_set"
            ):
                return True
    return False


def funcoes_com_set_interpolado(codigo: str) -> list[tuple[str, bool]]:
    """(nome da função, chama montar_set?) para cada função com `... SET {…}` num f-string."""
    achadas = []
    for no in ast.walk(ast.parse(codigo)):
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(isinstance(n, ast.JoinedStr) and _termina_em_set_interpolado(n) for n in ast.walk(no)):
                achadas.append((no.name, _chama_montar_set(no)))
    return achadas


def sets_sem_helper(codigo: str) -> list[str]:
    return [nome for nome, usa in funcoes_com_set_interpolado(codigo) if not usa]


def test_guarda_ast_acusa_set_interpolado_sem_helper():
    sem = 'def editar(db, sets):\n    db.execute(f"UPDATE t SET {sets}, v = v + 1")\n'
    com = (
        "def editar(db, campos):\n"
        "    sets, valores = montar_set(campos, COLUNAS)\n"
        '    db.execute(f"UPDATE t SET {sets}, v = v + 1", valores)\n'
    )
    via_atributo = (
        "def editar(db, campos):\n"
        "    sets, valores = util.montar_set(campos, COLUNAS)\n"
        '    db.execute(f"UPDATE t SET {sets}", valores)\n'
    )
    literal = 'def editar(db):\n    db.execute("UPDATE t SET a = ?", (1,))\n    db.execute(f"UPDATE t SET a = ? WHERE id = {1}")\n'

    assert sets_sem_helper(sem) == ["editar"]
    assert sets_sem_helper(com) == []
    assert sets_sem_helper(via_atributo) == []
    assert funcoes_com_set_interpolado(literal) == []


def test_guarda_ast_todo_set_interpolado_do_backend_usa_montar_set():
    raiz = Path(app.__file__).parent
    todas = []
    for arquivo in sorted(raiz.rglob("*.py")):
        if "__pycache__" in arquivo.parts:
            continue
        todas += [(arquivo.name, nome, usa)
                  for nome, usa in funcoes_com_set_interpolado(arquivo.read_text(encoding="utf-8"))]

    sem_helper = [(arq, nome) for arq, nome, usa in todas if not usa]
    assert sem_helper == [], f"SET interpolado sem montar_set: {sem_helper}"
    # Não vacuosa: os 11 sítios conhecidos (lote conta como um só). Sítio novo
    # exige classificação consciente aqui, junto com a lista e o teste de injeção.
    assert len(todas) == 11, sorted((arq, nome) for arq, nome, _ in todas)
