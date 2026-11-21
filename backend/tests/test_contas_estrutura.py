"""Contas estruturais (migration 021): tipo, conta_id em lançamentos e fatura.

O que este arquivo protege:

* a migration 021 em banco VELHO — dados pré-existentes sobrevivem com
  `conta_id` NULL, sem backfill inventado;
* a regra contextual do cartão (dias só para 'cartao', e 'cartao' exige os
  dois), validada no router, não no CHECK;
* a contradição forma × conta: compra em cartão com 'pix'/'débito'/'dinheiro'
  não entra; conta comum com 'credito' entra (pode ser cartão ainda não
  cadastrado);
* a janela da fatura, incluindo os dois bordos que o dia de fechamento
  esconde: fechamento = 1 (a janela começa no dia 2 do mês anterior) e
  fechamento = 31 em fevereiro (encolhe para o último dia).
"""

import pytest

from app import db as db_mod
from app.db import connect

from .conftest import limpar_movimento


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()


def criar_conta(autenticado, banco="Nubank", nome="Conta padrão", **extra):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": banco, "nome": nome, **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def cartao(autenticado, fechamento=15, vencimento=5, nome="Cartão roxo"):
    return criar_conta(autenticado, nome=nome, tipo="cartao",
                       fechamento_dia=fechamento, vencimento_dia=vencimento)


def compra(autenticado, valor, data, conta=None, forma="credito", descricao="Mercado"):
    corpo = {"descricao": descricao, "valor_cents": valor, "data": data, "forma_pagamento": forma}
    if conta is not None:
        corpo["conta_id"] = conta
    r = autenticado.post("/api/variaveis", json=corpo)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- migration sobre banco velho ----------

def test_021_aplica_em_banco_velho_e_preserva_dados(tmp_path, monkeypatch):
    """Lançamento antigo sobrevive à migração sem conta — NULL, não 'adivinha'.

    Banco velho de verdade: migra só até a 020, insere dados, E SÓ ENTÃO aplica
    a 021. Se ela tentar NOT NULL sem default ou backfill, este teste é onde
    dói.
    """
    reais_dir = db_mod.MIGRATIONS_DIR
    reais = sorted(reais_dir.glob("*.sql"))
    velhas = [p for p in reais if p.name < "021_contas_estrutura.sql"]
    assert len(velhas) == 20, "a 021 deve ser a única migration nova deste bloco"

    migrations = tmp_path / "migrations"
    migrations.mkdir()
    for p in velhas:
        (migrations / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")

    monkeypatch.setattr(db_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db_mod, "DB_PATH", tmp_path / "fincontrol.db")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", migrations)
    db_mod.migrate()

    conn = db_mod.connect()
    try:
        conn.execute("INSERT INTO categorias (nome, tipo) VALUES ('Comida', 'variavel')")
        cur = conn.execute("INSERT INTO contas_bancarias (banco, nome) VALUES ('Itaú', 'Corrente')")
        conta_velha = cur.lastrowid
        cur = conn.execute("INSERT INTO lancamentos_variaveis (descricao, valor_cents, data) "
                           "VALUES ('Mercado antigo', 25_000, '2026-05-10')")
        lanc_id = cur.lastrowid
        cur = conn.execute("INSERT INTO entradas (descricao, valor_cents, data) "
                           "VALUES ('Salário antigo', 90_000, '2026-05-05')")
        entrada_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    # Agora o banco velho encara a 021 — e de novo, para provar idempotência.
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", reais_dir)
    db_mod.migrate()
    db_mod.migrate()

    conn = db_mod.connect()
    try:
        v = conn.execute("SELECT * FROM lancamentos_variaveis WHERE id = ?", (lanc_id,)).fetchone()
        e = conn.execute("SELECT * FROM entradas WHERE id = ?", (entrada_id,)).fetchone()
        assert v["conta_id"] is None and e["conta_id"] is None
        assert v["descricao"] == "Mercado antigo" and e["valor_cents"] == 90_000
        c = conn.execute("SELECT * FROM contas_bancarias WHERE id = ?", (conta_velha,)).fetchone()
        assert c["tipo"] == "corrente"          # default descreve o que ela já era
        assert c["fechamento_dia"] is None and c["vencimento_dia"] is None
    finally:
        conn.close()


# ---------- tipo e dias de ciclo ----------

def test_tipo_invalido_e_422(db, autenticado):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": "X", "nome": "Y", "tipo": "cheque ESPECIAL"})
    assert r.status_code == 422


def test_conta_nasce_corrente_sem_pedir_tipo(db, autenticado):
    conta = criar_conta(autenticado)
    item = autenticado.get("/api/contas-bancarias").json()["itens"][0]
    assert item["id"] == conta and item["tipo"] == "corrente"


def test_cartao_exige_os_dois_dias(db, autenticado):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": "Nubank", "nome": "Cartão", "tipo": "cartao",
                               "fechamento_dia": 15})
    assert r.status_code == 422
    assert "vencimento_dia" in r.json()["detail"]


@pytest.mark.parametrize("campo", ["fechamento_dia", "vencimento_dia"])
def test_dia_fora_de_1_a_31_e_422(db, autenticado, campo):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": "Nubank", "nome": "Cartão", "tipo": "cartao",
                               "fechamento_dia": 15, "vencimento_dia": 5, campo: 32})
    assert r.status_code == 422
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": "Nubank", "nome": "Cartão 2", "tipo": "cartao",
                               "fechamento_dia": 15, "vencimento_dia": 5, campo: 0})
    assert r.status_code == 422, f"{campo}=0"


def test_dias_em_conta_comum_sao_recusados(db, autenticado):
    """Número de ciclo órfão de cartão é o começo do dado contraditório."""
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": "Itaú", "nome": "Corrente", "fechamento_dia": 10})
    assert r.status_code == 422


def test_patch_cartao_vira_corrente_e_limpa_os_dias(db, autenticado):
    conta = cartao(autenticado)
    assert autenticado.patch(f"/api/contas-bancarias/{conta}", json={"tipo": "corrente"}).status_code == 200
    item = autenticado.get("/api/contas-bancarias?incluir_arquivadas=true").json()["itens"][0]
    assert item["tipo"] == "corrente"
    assert item["fechamento_dia"] is None and item["vencimento_dia"] is None
    # A versão subiu (padrão If-Match do repo):
    assert item["versao"] == 2


def test_patch_dia_explicito_em_conta_comum_e_422(db, autenticado):
    conta = criar_conta(autenticado, banco="Itaú", nome="Corrente")
    assert autenticado.patch(f"/api/contas-bancarias/{conta}", json={"fechamento_dia": 10}).status_code == 422


def test_patch_vira_cartao_sem_dias_e_422_mas_com_dias_no_mesmo_corpo_ok(db, autenticado):
    conta = criar_conta(autenticado, banco="Santander", nome="Corrente")
    assert autenticado.patch(f"/api/contas-bancarias/{conta}", json={"tipo": "cartao"}).status_code == 422
    r = autenticado.patch(f"/api/contas-bancarias/{conta}",
                          json={"tipo": "cartao", "fechamento_dia": 3, "vencimento_dia": 10})
    assert r.status_code == 200, r.text
    item = autenticado.get("/api/contas-bancarias").json()["itens"][0]
    assert (item["tipo"], item["fechamento_dia"], item["vencimento_dia"]) == ("cartao", 3, 10)


# ---------- vínculo de lançamentos ----------

def test_variavel_com_conta_valida_lista_conta_nome(db, autenticado):
    conta = criar_conta(autenticado, banco="Itaú", nome="Corrente")
    id_ = compra(autenticado, 10_000, "2026-07-10", conta=conta, forma="pix")
    item = autenticado.get("/api/variaveis?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["id"] == id_
    assert item["conta_id"] == conta
    assert item["conta_nome"] == "Corrente"


def test_variavel_sem_conta_nao_ganha_nome_fantasma(db, autenticado):
    id_ = compra(autenticado, 5_000, "2026-07-10")
    item = autenticado.get("/api/variaveis?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["id"] == id_
    assert item["conta_id"] is None and item["conta_nome"] is None


def test_conta_inexistente_e_erro_de_fk_como_as_outras(db, autenticado):
    """Mesma regra do app: FK inexistente é erro do chamador, não 500."""
    r = autenticado.post("/api/variaveis", json={
        "descricao": "X", "valor_cents": 1, "data": "2026-07-01", "conta_id": 99999})
    assert r.status_code == 400, r.text
    assert "conta_id" in r.json()["detail"]


def test_cartao_com_forma_incompativel_e_422_legivel(db, autenticado):
    conta = cartao(autenticado)
    for forma in ("pix", "dinheiro", "debito"):
        r = autenticado.post("/api/variaveis", json={
            "descricao": "Farmácia", "valor_cents": 8_000, "data": "2026-07-10",
            "forma_pagamento": forma, "conta_id": conta})
        assert r.status_code == 422, forma
        assert "credito" in r.json()["detail"]


def test_cartao_com_credito_ou_sem_forma_entra(db, autenticado):
    conta = cartao(autenticado)
    assert compra(autenticado, 8_000, "2026-07-10", conta=conta, forma="credito")
    r = autenticado.post("/api/variaveis", json={
        "descricao": "Sem forma", "valor_cents": 1_000, "data": "2026-07-10", "conta_id": conta})
    assert r.status_code == 201, r.text


def test_conta_comum_com_credito_e_aceita(db, autenticado):
    """Pode ser cartão ainda não cadastrado — travar inverteria a fila certa."""
    conta = criar_conta(autenticado, banco="Bradesco", nome="Corrente B")
    assert compra(autenticado, 2_000, "2026-07-10", conta=conta, forma="credito")


def test_regra_de_automacao_nao_fura_a_validacao_cartao(db, autenticado):
    """A regra escreve 'pix' na categoria... a conferência roda no resultado."""
    conta = cartao(autenticado)
    r = autenticado.post("/api/regras", json={
        "nome": "farmacia vira pix", "ativa": True,
        "quando": [{"campo": "descricao", "op": "contem", "valor": "farmácia"}],
        "acoes": {"forma_pagamento": "pix"},
    })
    assert r.status_code == 201, r.text
    r = autenticado.post("/api/variaveis", json={
        "descricao": "Farmácia Central", "valor_cents": 9_000, "data": "2026-07-10",
        "forma_pagamento": "credito", "conta_id": conta})
    assert r.status_code == 422, r.text


def test_patch_troca_conta_e_desvincula(db, autenticado):
    a = criar_conta(autenticado, banco="A", nome="Conta A")
    b = criar_conta(autenticado, banco="B", nome="Conta B")
    id_ = compra(autenticado, 1_000, "2026-07-10", conta=a, forma="pix")

    assert autenticado.patch(f"/api/variaveis/{id_}", json={"conta_id": b}).status_code == 200
    item = autenticado.get("/api/variaveis?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["conta_nome"] == "Conta B"

    assert autenticado.patch(f"/api/variaveis/{id_}", json={"conta_id": None}).status_code == 200
    item = autenticado.get("/api/variaveis?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["conta_id"] is None and item["conta_nome"] is None


def test_patch_mudar_para_cartao_com_forma_pix_existente_e_422(db, autenticado):
    """A contradição pode nascer da diagonal: conta nova + forma velha."""
    id_ = compra(autenticado, 1_000, "2026-07-10", forma="pix")
    conta = cartao(autenticado)
    r = autenticado.patch(f"/api/variaveis/{id_}", json={"conta_id": conta})
    assert r.status_code == 422, r.text
    # nada foi gravado:
    item = autenticado.get("/api/variaveis?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["conta_id"] is None


def test_patch_conta_inexistente_em_variavel_e_400(db, autenticado):
    id_ = compra(autenticado, 1_000, "2026-07-10")
    assert autenticado.patch(f"/api/variaveis/{id_}", json={"conta_id": 99999}).status_code == 400


# ---------- entradas ----------

def test_entrada_com_conta_lista_nome_e_patch_vincula(db, autenticado):
    conta = criar_conta(autenticado, banco="Itaú", nome="Poupança", tipo="poupanca")
    r = autenticado.post("/api/entradas", json={
        "descricao": "Salário", "valor_cents": 90_000, "data": "2026-07-05", "conta_id": conta})
    assert r.status_code == 201, r.text
    id_ = r.json()["id"]

    item = autenticado.get("/api/entradas?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["conta_id"] == conta and item["conta_nome"] == "Poupança"

    assert autenticado.patch(f"/api/entradas/{id_}", json={"conta_id": None}).status_code == 200
    item = autenticado.get("/api/entradas?de=2026-07-01&ate=2026-07-31").json()["itens"][0]
    assert item["conta_nome"] is None

    assert autenticado.patch(f"/api/entradas/{id_}", json={"conta_id": 99999}).status_code == 400
    assert autenticado.patch(f"/api/entradas/99999", json={"conta_id": conta}).status_code == 404


def test_entrada_estorno_em_cartao_aceito(db, autenticado):
    """Entrada em cartão existe (cashback/estorno) — a regra de forma é do gasto."""
    conta = cartao(autenticado)
    r = autenticado.post("/api/entradas", json={
        "descricao": "Cashback", "valor_cents": 3_000, "data": "2026-07-05", "conta_id": conta})
    assert r.status_code == 201, r.text


def test_reconciliacao_continua_ignorando_conta_id(db, autenticado):
    """Preservar o endpoint: a conta do lançamento não muda a matemática."""
    conta = criar_conta(autenticado, banco="Itaú", nome="Corrente")
    assert autenticado.get("/api/contas-bancarias/reconciliacao/2026-07").status_code == 200
    compra(autenticado, 10_000, "2026-07-10", conta=conta, forma="pix")
    r2 = autenticado.get("/api/contas-bancarias/reconciliacao/2026-07").json()
    assert r2["detalhe"]["variaveis_cents"] == 10_000


# ---------- fatura ----------

def fatura(autenticado, conta, competencia):
    return autenticado.get(f"/api/contas-bancarias/{conta}/fatura",
                           params={"competencia": competencia})


def test_fatura_janela_normal(db, autenticado):
    """fechamento 15: a fatura de julho/2026 vai de 16/06 a 15/07, inclusive."""
    conta = cartao(autenticado, fechamento=15, vencimento=5)
    dentro = [
        compra(autenticado, 1_000, "2026-06-16", conta=conta),   # primeiro dia da janela
        compra(autenticado, 2_000, "2026-07-15", conta=conta),   # último dia (fechado)
    ]
    fora = [
        compra(autenticado, 4_000, "2026-06-15", conta=conta),   # dia do fechamento ANTERIOR
        compra(autenticado, 8_000, "2026-07-16", conta=conta),   # depois do fechamento
    ]
    r = fatura(autenticado, conta, "2026-07")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["janela"] == {"inicio": "2026-06-16", "fim": "2026-07-15"}
    assert corpo["subtotal_cents"] == 3_000
    assert corpo["vencimento"] == "2026-07-05"
    assert [c["id"] for c in corpo["compras"]] == dentro
    assert corpo["fechamento_dia"] == 15 and corpo["conta_nome"] == "Cartão roxo"
    assert fora[0] and fora[1]


def test_fatura_fechamento_um_wrap_mensal(db, autenticado):
    """Bordo pedido: fechamento dia 1 → janela de julho começa em 2 de junho."""
    conta = cartao(autenticado, fechamento=1, vencimento=10)
    a = compra(autenticado, 100, "2026-06-01", conta=conta)  # fecha JUNHO
    b = compra(autenticado, 200, "2026-06-02", conta=conta)  # abre JULHO
    c = compra(autenticado, 300, "2026-07-01", conta=conta)  # fecha JULHO
    d = compra(autenticado, 400, "2026-07-02", conta=conta)  # abre AGOSTO
    corpo = fatura(autenticado, conta, "2026-07").json()
    assert corpo["janela"] == {"inicio": "2026-06-02", "fim": "2026-07-01"}
    assert [x["id"] for x in corpo["compras"]] == [b, c]
    corpo = fatura(autenticado, conta, "2026-06").json()
    assert corpo["janela"] == {"inicio": "2026-05-02", "fim": "2026-06-01"}
    assert [x["id"] for x in corpo["compras"]] == [a]


def test_fatura_fechamento_31_em_fevereiro_clampa(db, autenticado):
    """Dia 31 não existe em fevereiro: janela encolhe para o último dia, sem furo."""
    conta = cartao(autenticado, fechamento=31, vencimento=31)
    jan31 = compra(autenticado, 100, "2026-01-31", conta=conta)  # fecha janeiro
    fev28 = compra(autenticado, 200, "2026-02-28", conta=conta)  # último dia de fev
    mar01 = compra(autenticado, 300, "2026-03-01", conta=conta)  # abre março
    corpo = fatura(autenticado, conta, "2026-02").json()
    assert corpo["janela"] == {"inicio": "2026-02-01", "fim": "2026-02-28"}
    assert [x["id"] for x in corpo["compras"]] == [fev28]
    assert corpo["vencimento"] == "2026-02-28"
    corpo = fatura(autenticado, conta, "2026-03").json()
    assert corpo["janela"] == {"inicio": "2026-03-01", "fim": "2026-03-31"}
    assert [x["id"] for x in corpo["compras"]] == [mar01]
    # 31/01 fechou a fatura de JANEIRO (dia 31 existia lá) — não some da conta:
    corpo = fatura(autenticado, conta, "2026-01").json()
    assert corpo["janela"] == {"inicio": "2026-01-01", "fim": "2026-01-31"}
    assert [x["id"] for x in corpo["compras"]] == [jan31]


def test_fatura_so_do_cartao_e_so_das_compras_dele(db, autenticado):
    """Só compras VINCULADAS àquela conta, na janela — o resto não é fatura minha."""
    conta = cartao(autenticado, fechamento=20)
    outra = cartao(autenticado, fechamento=20, nome="Cartão de outro")
    minha = compra(autenticado, 500, "2026-07-10", conta=conta)
    compra(autenticado, 700, "2026-07-10", conta=outra)
    compra(autenticado, 900, "2026-07-10")  # sem conta nenhuma
    corpo = fatura(autenticado, conta, "2026-07").json()
    assert [x["id"] for x in corpo["compras"]] == [minha]


def test_fatura_com_categoria_na_compra(db, autenticado):
    conta = cartao(autenticado)
    cat = next(c["id"] for c in autenticado.get("/api/categorias").json()
               if c["tipo"] == "variavel" and c["ativa"])
    id_ = autenticado.post("/api/variaveis", json={
        "descricao": "Mercado", "valor_cents": 1_500, "data": "2026-07-10",
        "forma_pagamento": "credito", "conta_id": conta, "categoria_id": cat}).json()["id"]
    compra_ = fatura(autenticado, conta, "2026-07").json()["compras"][0]
    assert compra_["id"] == id_ and compra_["valor_cents"] == 1_500
    assert "categoria_nome" in compra_


def test_fatura_em_conta_nao_cartao_e_422(db, autenticado):
    conta = criar_conta(autenticado, banco="Itaú", nome="Corrente")
    r = fatura(autenticado, conta, "2026-07")
    assert r.status_code == 422
    assert "cartao" in r.json()["detail"]


def test_fatura_borda_de_erros(db, autenticado):
    conta = cartao(autenticado)
    assert fatura(autenticado, conta, "2026-13").status_code == 400
    assert fatura(autenticado, 99999, "2026-07").status_code == 404


def test_fatura_sem_fechamento_cadastrado_e_422_e_nao_500(db, autenticado):
    """Estado que o router não produz (cartão exige o dia), mas uma linha
    mexida à mão pode ter: a rota diz o que falta em vez de explodir."""
    conta = cartao(autenticado)
    db.execute("UPDATE contas_bancarias SET fechamento_dia = NULL WHERE id = ?", (conta,))
    db.commit()
    r = fatura(autenticado, conta, "2026-07")
    assert r.status_code == 422, r.text


# ---------- exclusão com vínculos ----------

def test_excluir_conta_com_lancamento_vinculado_e_409(db, autenticado):
    """Sem ON DELETE na 021: excluir a conta falharia na FK (500). O 409
    honesto é a resposta do servidor — e o DELETE volta a funcionar depois de
    desvincular."""
    conta = criar_conta(autenticado, banco="Itaú", nome="Corrente")
    id_ = compra(autenticado, 1_000, "2026-07-10", conta=conta, forma="pix")
    r = autenticado.delete(f"/api/contas-bancarias/{conta}")
    assert r.status_code == 409, r.text
    assert autenticado.patch(f"/api/variaveis/{id_}", json={"conta_id": None}).status_code == 200
    assert autenticado.delete(f"/api/contas-bancarias/{conta}").status_code == 200
