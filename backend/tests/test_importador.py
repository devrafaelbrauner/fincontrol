"""Importador OFX/CSV determinístico: parsing, dedupe por origem_hash e regras.

O que este arquivo protege:

* as duas famílias de OFX que existem no mundo — 1.x SGML sem tags fechadas
  (header OFXHEADER) e 2.x XML bem-formado — e os formatos de data/valor que
  os bancos brasileiros colocam em CSV (DD/MM/AAAA, vírgula decimal, R$,
  parênteses contábil, separador ';');
* o dedupe nos três lugares onde ele precisa valer: entre execuções (confirmar
  duas vezes não insere nada na segunda), dentro do mesmo arquivo (segunda
  ocorrência marcada 'arquivo') e entre o analisar e o confirmar (fail-safe:
  o que virou duplicado no meio do caminho é PULADO, não inserido);
* as regras de automação aplicadas no analisar (mostradas) E reaplicadas no
  confirmar (defesa), com o INSERT gravando origem_hash;
* a disciplina de lote: tudo-ou-nada num erro verdadeiro, pulo silencioso
  contado na resposta, e histórico em `importacoes`.
"""

import pytest

from app.db import connect
from app.routers.importador import parse_data_arquivo, parse_valor_brl

from .conftest import limpar_movimento

# ---------- fixtures de arquivo (strings embutidas: o formato É o teste) ----------

# OFX 1.x SGML de verdade: tags sem fechamento, hora e tz grudadas na data.
OFX_HEADER = """OFXHEADER:100
DATA:OFXSGML
VERSION:102
SECURITY:NONE
ENCODING:USASCII
CHARSET:1252
COMPRESSION:NONE
RETURNCODE:0

<OFX><SIGNONMSGSRSV1><SONRS><STATUS><CODE>0<SEVERITY>INFO
<BANKMSGSRSV1><STMTTRNRS><TRNUID>1001<STMTRS><CURDEF>BRL
<BANKACCTFROM><BANKID>2602<BACCTID>0001<ACCTTYPE>CHECKING
<BANKTRANLIST><DTSTART>20261101<DTEND>20261110
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261102T120000[-03:00]<TRNAMT>-45.90<FITID>AAA1<NAME>UBER *TRIP
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261103T090000<TRNAMT>5000.00<FITID>AAA2<NAME>SALARIO ACME
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261104<TRNAMT>-1234.56<FITID>AAA3<NAME>MERCADO SAO PAULO
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

# OFX 2.x XML: tudo fechado — caminho xml.etree, que tem de funcionar sozinho.
OFX_XML = """<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261105</DTPOSTED><TRNAMT>-10.00</TRNAMT><NAME>FEIRA</NAME></STMTTRN>
<STMTTRN><TRNTYPE>CREDIT</TRNTYPE><DTPOSTED>20261106</DTPOSTED><TRNAMT>88.00</TRNAMT><NAME>PIX RECEBIDO</NAME></STMTTRN>
</BANKTRANLIST></OFX>"""

# OFX com NAME vazio: a descrição cai no MEMO (regra NAME-ou-MEMO do parser).
OFX_MEMO = """OFXHEADER:100
DATA:OFXSGML
<OFX><STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261107<TRNAMT>-7.00<FITID>B1<NAME><MEMO>PADARIA DO ZÉ
</STMTTRN></OFX>"""

CSV_PTBR = """Data;Descrição;Valor
02/11/2026;Mercado São Paulo;"-R$ 1.234,56"
03-11-2026;Salário;5.000,00
05/11/2026;Conta de luz;(45,00)
06/11/2026;Café;-7,90
"""

# Mesmo CSV sem cabeçalho — mapeamento cai por índice.
CSV_SEM_CABECALHO = "02/11/2026;Uber trip;12,50\n03/11/2026;Aluguel;1500,00\n"


@pytest.fixture(autouse=True)
def _limpo():
    """Motor zerado: lançamentos, contas, regras e importações de outros arquivos fora.

    importacoes NÃO vem em limpar_movimento por natureza (tabela deste recurso);
    limpa-se junto para nenhum teste contar histórico alheio.
    """
    conn = connect()
    limpar_movimento(conn)
    conn.execute("DELETE FROM importacoes")
    conn.commit()
    conn.close()


@pytest.fixture
def db():
    conn = connect()
    yield conn
    conn.close()


def analisar(autenticado, conteudo: bytes, nome="extrato.ofx", **campos):
    parts = {"arquivo": (nome, conteudo, "application/octet-stream")}
    data = {k: str(v) for k, v in campos.items() if v is not None and v != ""}
    return autenticado.post("/api/importar/analisar", files=parts, data=data)


def confirmar(autenticado, linhas, nome="extrato.ofx", formato="ofx"):
    return autenticado.post("/api/importar/confirmar",
                            json={"arquivo": nome, "formato": formato, "linhas": linhas})


def corpo_linha(linha):
    """A linha do analisar de volta para o confirmar, sem a seleção da tela."""
    return {k: linha[k] for k in ("data", "valor_cents", "descricao", "sinal", "conta_id")}


def criar_conta(autenticado, nome="Nubank", tipo="corrente", **extra):
    r = autenticado.post("/api/contas-bancarias",
                         json={"banco": nome, "nome": nome, "tipo": tipo, **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- parse_valor_brl / parse_data_arquivo (unidade) ----------

@pytest.mark.parametrize(("texto", "esperado"), [
    ("1.234,56", 123456),        # milhar ponto, decimal vírgula
    ("1234,56", 123456),
    ("-1234.56", -123456),       # decimal ponto com sinal
    ("R$ 1.234,56", 123456),     # símbolo grudado
    ("(1.234,56)", -123456),     # contábil entre parênteses
    ("R$-45,90", -4590),
    ("45,90-", -4590),
    ("1,234.56", 123456),        # US: milhar vírgula, decimal ponto
    ("1.234", 123400),           # só ponto em grupos de 3 = milhar BR
    ("12.34", 1234),             # só ponto com 2 casas = decimal
    ("0,005", 1),                # meia casa para cima
    ("-0,00", 0),
])
def test_parse_valor_brl(texto, esperado):
    assert parse_valor_brl(texto) == esperado


@pytest.mark.parametrize("texto", ["", "abc", "1.2,3,4", "--", "1,2.3.4"])
def test_parse_valor_brl_invalido(texto):
    with pytest.raises(ValueError):
        parse_valor_brl(texto)


@pytest.mark.parametrize(("texto", "esperado"), [
    ("02/11/2026", "2026-11-02"),
    ("2/11/2026", "2026-11-02"),
    ("02-11-2026", "2026-11-02"),
    ("2026-11-02", "2026-11-02"),
    ("20261102", "2026-11-02"),
])
def test_parse_data_ok(texto, esperado):
    assert parse_data_arquivo(texto) == esperado


@pytest.mark.parametrize("texto", ["", "31/02/2026", "13/13/2026", "2026-02-30", "11/2026"])
def test_parse_data_invalido(texto):
    with pytest.raises(ValueError):
        parse_data_arquivo(texto)


# ---------- OFX ----------

def test_ofx_header_sgml_analisar(autenticado):
    r = analisar(autenticado, OFX_HEADER.encode())
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "ofx"
    assert corpo["resumo"] == {"total": 3, "duplicadas": 0, "despesas": 2, "receitas": 1}
    primeiras = corpo["linhas"]
    assert primeiras[0]["descricao"] == "UBER *TRIP"
    assert primeiras[0]["data"] == "2026-11-02"
    assert primeiras[0]["valor_cents"] == 4590
    assert primeiras[0]["sinal"] == "despesa"
    assert primeiras[1]["sinal"] == "receita"
    assert primeiras[1]["valor_cents"] == 500000


OFX_XXE = """<?xml version="1.0"?>
<!DOCTYPE OFX [<!ENTITY segredo SYSTEM "file:///etc/hostname">]>
<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261105</DTPOSTED><TRNAMT>-10.00</TRNAMT><NAME>&segredo;</NAME></STMTTRN>
</BANKTRANLIST></OFX>"""

OFX_BILHAO = """<?xml version="1.0"?>
<!DOCTYPE OFX [
<!ENTITY a "aaaaaaaaaa">
<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">
<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">
<!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;&c;&c;">
]>
<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261105</DTPOSTED><TRNAMT>-10.00</TRNAMT><NAME>&d;</NAME></STMTTRN>
</BANKTRANLIST></OFX>"""


@pytest.mark.parametrize("ofx", [OFX_XXE, OFX_BILHAO], ids=["entidade-externa", "bilhao-de-risadas"])
def test_ofx_com_dtd_ou_entidade_e_recusado_sem_expandir(autenticado, ofx):
    r = analisar(autenticado, ofx.encode("utf-8"), nome="x.ofx")
    assert r.status_code == 422, r.text
    assert "DTD ou entidades" in r.json()["detail"]
    # Nada do conteúdo expandido vaza na resposta nem vira lançamento.
    assert "aaaaaaaaaa" not in r.text


def test_ofx_xml_bem_formado(autenticado):
    r = analisar(autenticado, OFX_XML.encode("utf-8"), nome="x.ofx")
    assert r.status_code == 200, r.text
    linhas = r.json()["linhas"]
    assert [(l["descricao"], l["valor_cents"], l["sinal"]) for l in linhas] == [
        ("FEIRA", 1000, "despesa"), ("PIX RECEBIDO", 8800, "receita"),
    ]


def test_ofx_nome_vazio_cai_no_memo(autenticado):
    r = analisar(autenticado, OFX_MEMO.encode("utf-8"))
    assert r.json()["linhas"][0]["descricao"] == "PADARIA DO ZÉ"


def test_ofx_confirmar_grava_nas_tabelas_certas(autenticado, db):
    r = analisar(autenticado, OFX_HEADER.encode())
    assert r.status_code == 200
    linhas = r.json()["linhas"]
    c = confirmar(autenticado, [corpo_linha(l) for l in linhas])
    assert c.status_code == 200, c.text
    corpo = c.json()
    assert corpo["inseridos"] == 3 and corpo["pulados_duplicados"] == 0
    var = db.execute("SELECT descricao, valor_cents, data, forma_pagamento, origem_hash"
                     " FROM lancamentos_variaveis ORDER BY id").fetchall()
    ent = db.execute("SELECT descricao, valor_cents FROM entradas").fetchall()
    assert [(v["descricao"], v["valor_cents"]) for v in var] == [
        ("UBER *TRIP", 4590), ("MERCADO SAO PAULO", 123456)]
    assert [(e["descricao"], e["valor_cents"]) for e in ent] == [("SALARIO ACME", 500000)]
    # Forma NÃO inventada: importação chega sem forma, e fica NULL (mesmo com
    # a conta sendo cartão na tela — aqui sem conta, mas a coluna é a prova).
    assert all(v["forma_pagamento"] is None for v in var)
    assert all(v["origem_hash"] for v in var)


# ---------- CSV ----------

def test_csv_ptbr_com_mapeamento_por_nome(autenticado):
    mapa = '{"data": "Data", "valor": "Valor", "descricao": "Descrição"}'
    r = analisar(autenticado, CSV_PTBR.encode("utf-8"), nome="mov.csv",
                 separador=";", mapeamento=mapa)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "csv"
    d = {l["descricao"]: l for l in corpo["linhas"]}
    assert d["Mercado São Paulo"]["valor_cents"] == 123456
    assert d["Mercado São Paulo"]["sinal"] == "despesa"  # "-R$ ..." é gasto
    assert d["Conta de luz"]["sinal"] == "despesa"   # (45,00) entre parênteses
    assert d["Salário"]["sinal"] == "receita"
    assert d["Café"]["data"] == "2026-11-06"
    assert corpo["resumo"] == {"total": 4, "duplicadas": 0, "despesas": 3, "receitas": 1}


def test_csv_sem_cabecalho_mapeamento_por_indice(autenticado):
    mapa = '{"data": 0, "valor": 2, "descricao": 1}'
    r = analisar(autenticado, CSV_SEM_CABECALHO.encode("utf-8"), nome="m.csv",
                 separador=";", mapeamento=mapa)
    assert r.status_code == 200, r.text
    linhas = r.json()["linhas"]
    assert [(l["descricao"], l["valor_cents"]) for l in linhas] == [("Uber trip", 1250), ("Aluguel", 150000)]


def test_csv_mapeamento_com_acento_na_tela_e_no_arquivo(autenticado):
    """Nome de coluna fora do caixa/acento casa: é a mesma normalização da busca."""
    mapa = '{"data": "data", "valor": "VALOR", "descricao": "descricao"}'
    r = analisar(autenticado, CSV_PTBR.encode("utf-8"), nome="m.csv",
                 separador=";", mapeamento=mapa)
    assert r.status_code == 200, r.text
    assert r.json()["resumo"]["total"] == 4


def test_csv_separador_invalido_e_422(autenticado):
    r = analisar(autenticado, CSV_PTBR.encode("utf-8"), nome="m.csv", separador="x")
    assert r.status_code == 422
    assert "separador" in r.json()["detail"]


# ---------- dedupe ----------

def test_dedupe_entre_execucoes(autenticado, db):
    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    primeiro = confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    assert primeiro["inseridos"] == 3
    # Reimportar o MESMO arquivo: nada entra, tudo é pulado, e o histórico conta os dois lotes.
    segundo = confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    assert segundo["inseridos"] == 0 and segundo["pulados_duplicados"] == 3
    assert db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis").fetchone()["c"] == 2
    # E o analisar de novo já entrega as linhas marcadas, sem precisar confirmar.
    rerun = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    assert all(l["duplicada"] and l["motivo_dup"] == "banco" for l in rerun)


def test_dedupe_intra_arquivo(autenticado):
    conteudo = OFX_XML.replace("FEIRA</NAME>", "FEIRA</NAME></STMTTRN>\n"
                               "<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261105</DTPOSTED>"
                               "<TRNAMT>-10.00</TRNAMT><NAME>feira</NAME>")
    linhas = analisar(autenticado, conteudo.encode("utf-8")).json()["linhas"]
    assert len(linhas) == 3
    primeira = next(l for l in linhas if l["descricao"] == "FEIRA")
    repetida = next(l for l in linhas if l["descricao"] == "feira")
    assert not primeira["duplicada"]
    # Segunda ocorrência do MESMO hash no arquivo: duplicada, motivo 'arquivo',
    # e 'feira' == 'FEIRA' porque a chave usa normalizar_busca.
    assert repetida["duplicada"] and repetida["motivo_dup"] == "arquivo"
    c = confirmar(autenticado, [corpo_linha(l) for l in linhas])
    assert c.json()["inseridos"] == 2 and c.json()["pulados_duplicados"] == 1


def test_rechecagem_entre_analisar_e_confirmar(autenticado):
    """Fail-safe: o que virou duplicado DEPOIS do analisar é pulado no confirmar."""
    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    # Entre as duas chamadas, alguém importou só a primeira linha (outro lote).
    meio = confirmar(autenticado, [corpo_linha(linhas[0])]).json()
    assert meio["inseridos"] == 1
    fim = confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    assert fim["inseridos"] == 2 and fim["pulados_duplicados"] == 1


def test_sinal_ambiguo_nao_colide_entre_tabelas(autenticado):
    """R$ 50 no lado da despesa e R$ 50 na receita NÃO são o mesmo lançamento (alvo na chave)."""
    xml = ("<OFX><BANKTRANLIST>"
           "<STMTTRN><DTPOSTED>20261105</DTPOSTED><TRNAMT>-50.00</TRNAMT><NAME>TROCA</NAME></STMTTRN>"
           "<STMTTRN><DTPOSTED>20261105</DTPOSTED><TRNAMT>50.00</TRNAMT><NAME>TROCA</NAME></STMTTRN>"
           "</BANKTRANLIST></OFX>")
    linhas = analisar(autenticado, xml.encode()).json()["linhas"]
    assert not any(l["duplicada"] for l in linhas)
    assert confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()["inseridos"] == 2


# ---------- regras de automação ----------

def test_regras_no_analisar_e_persistidas_no_confirmar(autenticado, db):
    g = autenticado.post("/api/categorias", json={"nome": "Transporte teste imp", "tipo": "variavel"}).json()["id"]
    r = autenticado.post("/api/regras", json={
        "nome": "uber é transporte",
        "quando": [{"campo": "descricao", "op": "contem", "valor": "uber"}],
        "acoes": {"categoria_id": g},
    })
    assert r.status_code == 201, r.text
    regra_id = r.json()["id"]

    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    uber = next(l for l in linhas if "UBER" in l["descricao"])
    assert uber["categoria_id"] == g
    assert uber["regra"] == [regra_id]
    # A linha do banco não traz categoria no corpo: é a REGRa quem decide.
    confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    gravado = db.execute("SELECT categoria_id, origem_hash FROM lancamentos_variaveis WHERE descricao = 'UBER *TRIP'").fetchone()
    assert gravado["categoria_id"] == g
    assert gravado["origem_hash"]


def test_hash_usa_descricao_original_nao_a_reescrita_pela_regra(autenticado):
    """Regra que RENOMEIA a descrição não move o hash: reimportar continua deduplicado."""
    autenticado.post("/api/regras", json={
        "nome": "renomeia uber",
        "quando": [{"campo": "descricao", "op": "contem", "valor": "uber"}],
        "acoes": {"descricao": "TRANSPORTE APP"},
    })
    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    # A tela mostra 'UBER *TRIP' (a descrição do ARQUIVO) com a categoria da regra;
    # no banco entrou a reescrita — e reconfirmar o mesmo arquivo pula tudo.
    assert [l["descricao"] for l in linhas if "UBER" in l["descricao"]] == ["UBER *TRIP"]
    fim = confirmar(autenticado, [corpo_linha(l) for l in linhas]).json()
    assert fim["inseridos"] == 0 and fim["pulados_duplicados"] == 3


# ---------- conta ----------

def test_conta_inexistente_rejeitada_no_analisar(autenticado):
    r = analisar(autenticado, OFX_HEADER.encode(), conta_id=999999)
    assert r.status_code == 400
    assert "conta" in r.json()["detail"].lower()


def test_conta_inexistente_aborta_lote_inteiro_no_confirmar(autenticado, db):
    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    corpo = [corpo_linha(l) for l in linhas]
    corpo[-1]["conta_id"] = 999999
    r = confirmar(autenticado, corpo)
    assert r.status_code == 400, r.text
    # tudo-ou-nada: nem a primeira linha válida entrou.
    assert db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis").fetchone()["c"] == 0
    assert db.execute("SELECT COUNT(*) c FROM importacoes").fetchone()["c"] == 0


def test_conta_cartao_aceita_linha_sem_forma(autenticado, db):
    """Importação de fatura em cartão: forma NULL, conta anotada, nenhuma contradição."""
    conta = criar_conta(autenticado, nome="Cartão X", tipo="cartao",
                        fechamento_dia=15, vencimento_dia=5)
    linhas = analisar(autenticado, OFX_HEADER.encode(), conta_id=conta).json()["linhas"]
    assert all(l["conta_id"] == conta for l in linhas)
    c = confirmar(autenticado, [corpo_linha(l) for l in linhas])
    assert c.status_code == 200, c.text
    assert db.execute("SELECT COUNT(*) c FROM lancamentos_variaveis WHERE conta_id = ? AND forma_pagamento IS NULL",
                      (conta,)).fetchone()["c"] == 2
    lote = db.execute("SELECT conta_id, itens_inseridos FROM importacoes ORDER BY id DESC").fetchone()
    assert lote["conta_id"] == conta and lote["itens_inseridos"] == 3


def test_regra_com_forma_incompativel_segura_o_confirmar(autenticado):
    """Conta cartão + regra que escreve 'pix' na Uber: 422 no confirmar, nada entra.

    É a mesma regra de variáveis (a conferência roda no ESTADO FINAL, depois
    das regras) — a importação não é porta lateral para forma proibida.
    """
    conta = criar_conta(autenticado, nome="Cartão Y", tipo="cartao",
                        fechamento_dia=15, vencimento_dia=5)
    r = autenticado.post("/api/regras", json={
        "nome": "uber é pix",
        "quando": [{"campo": "descricao", "op": "contem", "valor": "uber"}],
        "acoes": {"forma_pagamento": "pix"},
    })
    assert r.status_code == 201
    linhas = analisar(autenticado, OFX_HEADER.encode(), conta_id=conta).json()["linhas"]
    uber = next(l for l in linhas if "UBER" in l["descricao"])
    assert uber["forma"] == "pix"  # o analisar AVISA o resultado da regra
    c = confirmar(autenticado, [corpo_linha(l) for l in linhas])
    assert c.status_code == 422
    assert "cart" in c.json()["detail"].lower() or "pix" in c.json()["detail"].lower()


# ---------- arquivo ilegável / linhas inválidas ----------

def test_arquivo_binario_da_422_legivel(autenticado):
    r = analisar(autenticado, bytes(range(256)) * 4)
    assert r.status_code == 422
    assert "arquivo ileg" in r.json()["detail"].lower()


def test_arquivo_vazio(autenticado):
    r = analisar(autenticado, b"")
    assert r.status_code == 422
    assert "vazio" in r.json()["detail"]


def test_linhas_invalidas_aparecem_com_erro_ignorar(autenticado):
    csv_bad = ("Data;Descrição;Valor\n"
               "32/13/2026;Data maluca;10,00\n"
               "05/11/2026;Valor torto;abc\n"
               "06/11/2026;Boa;7,90\n")
    r = analisar(autenticado, csv_bad.encode("utf-8"), nome="m.csv", separador=";")
    assert r.status_code == 200
    linhas = r.json()["linhas"]
    by_desc = {l["descricao"]: l for l in linhas}
    assert by_desc["Data maluca"]["erro"] == "ignorar"
    assert by_desc["Valor torto"]["erro"] == "ignorar"
    assert by_desc["Boa"]["erro"] is None
    assert r.json()["resumo"]["total"] == 1  # só a válida conta

    # E o backend não deixa linha inválida entrar nem por body montado à mão:
    corpo = [corpo_linha(linhas[2])]
    corpo[0]["data"] = "32/13/2026"
    c = confirmar(autenticado, corpo, formato="csv")
    assert c.status_code == 422
    assert "linha 1" in c.json()["detail"]


def test_confirmar_recusa_linha_vazia(autenticado):
    assert confirmar(autenticado, []).status_code == 422


# ---------- histórico ----------

def test_historico_gravado_e_lido(autenticado):
    linhas = analisar(autenticado, OFX_HEADER.encode()).json()["linhas"]
    meio = confirmar(autenticado, [corpo_linha(linhas[0])]).json()
    confirmados = [corpo_linha(l) for l in linhas]
    confirmados.pop(0)
    fim = confirmar(autenticado, confirmados).json()

    h = autenticado.get("/api/importar/historico").json()["itens"]
    assert len(h) == 2
    mais_recente = h[0]
    assert mais_recente["id"] == fim["importacao_id"]
    assert mais_recente["formato"] == "ofx"
    assert mais_recente["arquivo"] == "extrato.ofx"
    assert mais_recente["itens_inseridos"] == 2 and mais_recente["itens_pulados"] == 0
    assert h[1]["id"] == meio["importacao_id"]
    # criado_em é carimbado no fuso do app, não em UTC cru do SQLite
    assert mais_recente["criado_em"][:4] >= "2025"


def test_exige_login(cliente):
    assert cliente.get("/api/importar/historico").status_code in (401, 403)
    r = cliente.post("/api/importar/analisar",
                     files={"arquivo": ("x.ofx", b"<OFX>", "application/octet-stream")})
    assert r.status_code in (401, 403)


def test_arquivo_grande_demais_e_413(autenticado):
    from app.routers.importador import LIMITE_ARQUIVO_BYTES
    lixo = b"Data;Valor;Descricao\n" + b"05/11/2026;a;1,00\n" * 10
    recheio = lixo * (LIMITE_ARQUIVO_BYTES // len(lixo) + 1)
    r = analisar(autenticado, recheio, nome="grande.csv")
    assert r.status_code == 413


@pytest.fixture
def limiter_ligado():
    from app import auth
    auth.limiter.reset()
    auth.limiter.enabled = True
    yield
    auth.limiter.reset()
    auth.limiter.enabled = False  # o banco_limpo religa no teardown dele


def test_analisar_tem_teto_de_10_por_minuto(autenticado, limiter_ligado):
    for i in range(10):
        r = analisar(autenticado, OFX_HEADER.encode())
        assert r.status_code != 429, f"chamada {i + 1} já limitada"
    assert analisar(autenticado, OFX_HEADER.encode()).status_code == 429


def test_confirmar_tem_teto_de_10_por_minuto(autenticado, limiter_ligado):
    for i in range(10):
        r = confirmar(autenticado, [])
        assert r.status_code != 429, f"chamada {i + 1} já limitada"
    assert confirmar(autenticado, []).status_code == 429
