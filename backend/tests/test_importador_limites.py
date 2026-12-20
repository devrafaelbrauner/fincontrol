"""Importador com arquivos reais, fronteiras exatas dos limites e binário renomeado.

O importador grava dinheiro no banco a partir de arquivo de terceiros. O que
este arquivo protege, além do que `test_importador.py` já cobre com strings
mínimas embutidas:

* arquivos de verdade em `tests/fixtures/` — OFX 1.x SGML em latin-1 com acentos,
  OFX 2.x XML, CSV ';' com BOM/R$/parênteses contábeis, CSV ',' com ponto decimal
  e um CSV com uma linha inválida no meio — lidos com datas, centavos, sinais e
  descrições calculados à mão a partir de cada arquivo (nunca copiados da saída
  do parser);
* o caminho completo analisar -> confirmar e o dedupe de uma segunda importação;
* `LIMITE_ARQUIVO_BYTES` na fronteira exata (N aceita, N+1 responde 413);
* `MAX_LINHAS` do `/confirmar` na fronteira exata (2000 grava, 2001 é 422 e
  nada é gravado) — com os números literais, o teto é contrato;
* binário renomeado (PNG, ZIP, PDF com extensão .csv/.ofx) rejeitado com 422
  'arquivo ilegável' e banco intocado.

O `/analisar` NÃO tem teto de linhas (só `/confirmar` tem): nenhum teste aqui
afirma o contrário — a lacuna está registrada no SUMMARY do plano 02-08.
"""

import io
import struct
import zipfile
import zlib
from pathlib import Path

import pytest

from app.db import connect
from app.routers import importador

from .conftest import limpar_movimento
from .test_importador import analisar, confirmar, corpo_linha

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _limpo():
    """Motor zerado: lançamentos, contas, regras e importações de outros arquivos fora."""
    conn = connect()
    limpar_movimento(conn)
    conn.execute("DELETE FROM importacoes")
    conn.commit()
    conn.close()


def contar(tabela: str) -> int:
    conn = connect()
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        conn.close()


def resumo_linhas(linhas):
    """(data, valor_cents, sinal, descricao) de cada linha, para comparar com o esperado."""
    return [(l["data"], l["valor_cents"], l["sinal"], l["descricao"]) for l in linhas]


# ---------- OFX SGML latin-1 (tracer): analisar -> confirmar ponta a ponta ----------

# Calculado à mão a partir de extrato_banco_sgml_1252.ofx (TRNAMT negativo = despesa).
ESPERADO_SGML = [
    ("2026-11-02", 4590, "despesa", "SUPERMERCADO PÃO DE AÇÚCAR"),
    ("2026-11-03", 500000, "receita", "SALÁRIO ACME LTDA"),
    ("2026-11-04", 123456, "despesa", "ALUGUEL IMOBILIÁRIA"),
    ("2026-11-05", 8990, "despesa", "FARMÁCIA SÃO JOÃO"),
    ("2026-11-06", 15000, "receita", "PIX RECEBIDO JOÃO"),
    ("2026-11-07", 1250, "despesa", "CAFÉ DA ESQUINA"),
    ("2026-11-08", 30005, "despesa", "CONTA DE LUZ"),
]


def test_extrato_sgml_latin1_real_devolve_as_linhas_esperadas(autenticado):
    conteudo = (FIXTURES / "extrato_banco_sgml_1252.ofx").read_bytes()
    with pytest.raises(UnicodeDecodeError):
        conteudo.decode("utf-8")  # a fixture é latin-1 de verdade: exercita o fallback

    r = analisar(autenticado, conteudo, nome="extrato.ofx")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "ofx"
    assert resumo_linhas(corpo["linhas"]) == ESPERADO_SGML
    assert corpo["resumo"] == {"total": 7, "duplicadas": 0, "despesas": 5, "receitas": 2}
    assert all(l["erro"] is None and not l["duplicada"] for l in corpo["linhas"])
    # nada gravado pelo analisar
    assert contar("lancamentos_variaveis") == 0 and contar("entradas") == 0


def test_analisar_e_confirmar_gravam_e_segunda_importacao_nao_duplica(autenticado):
    conteudo = (FIXTURES / "extrato_banco_sgml_1252.ofx").read_bytes()
    linhas = analisar(autenticado, conteudo).json()["linhas"]

    r = confirmar(autenticado, [corpo_linha(l) for l in linhas], nome="extrato.ofx", formato="ofx")

    assert r.status_code == 200, r.text
    assert r.json()["inseridos"] == 7 and r.json()["pulados_duplicados"] == 0
    assert contar("lancamentos_variaveis") == 5  # despesas
    assert contar("entradas") == 2  # receitas
    assert contar("importacoes") == 1

    # mesmo arquivo de novo: todas marcadas como duplicadas do banco...
    again = analisar(autenticado, conteudo).json()
    assert again["resumo"]["duplicadas"] == 7 and again["resumo"]["despesas"] == 0
    assert all(l["duplicada"] and l["motivo_dup"] == "banco" for l in again["linhas"])
    # ...e confirmar de novo não insere nada
    r2 = confirmar(autenticado, [corpo_linha(l) for l in again["linhas"]],
                   nome="extrato.ofx", formato="ofx")
    assert r2.status_code == 200, r2.text
    assert r2.json()["inseridos"] == 0 and r2.json()["pulados_duplicados"] == 7
    assert contar("lancamentos_variaveis") == 5 and contar("entradas") == 2


# ---------- OFX XML e CSVs ----------

def test_ofx_xml_datas_valores_e_sinais(autenticado):
    r = analisar(autenticado, (FIXTURES / "extrato_banco_xml.ofx").read_bytes(),
                 nome="extrato.ofx")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "ofx"
    # a 3ª transação tem NAME vazio: a descrição cai no MEMO
    assert resumo_linhas(corpo["linhas"]) == [
        ("2026-11-03", 2340, "despesa", "PADARIA AÇAÍ"),
        ("2026-11-04", 180000, "receita", "TRANSFERÊNCIA RECEBIDA"),
        ("2026-11-06", 64999, "despesa", "MENSALIDADE ACADEMIA"),
        ("2026-11-09", 500, "despesa", "TARIFA BANCÁRIA"),
    ]
    assert corpo["resumo"] == {"total": 4, "duplicadas": 0, "despesas": 3, "receitas": 1}


def test_csv_ponto_e_virgula_com_bom_reais_e_parenteses(autenticado):
    conteudo = (FIXTURES / "fatura_cartao_bom.csv").read_bytes()
    assert conteudo[:3] == b"\xef\xbb\xbf"

    r = analisar(autenticado, conteudo, nome="fatura.csv", separador=";")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "csv"
    assert resumo_linhas(corpo["linhas"]) == [
        ("2026-11-02", 123456, "despesa", "Mercado São Paulo"),   # "-R$ 1.234,56"
        ("2026-11-03", 500000, "receita", "Salário"),             # 5.000,00 com DD-MM-AAAA
        ("2026-11-05", 4500, "despesa", "Conta de luz"),          # (45,00) contábil
        ("2026-11-06", 790, "despesa", "Café"),                   # -7,90
        ("2026-11-08", 12000, "receita", "Estorno loja"),         # "R$ 120,00"
        ("2026-11-10", 8990, "despesa", "Farmácia"),              # (89,90) com DD-MM-AAAA
    ]
    assert corpo["resumo"] == {"total": 6, "duplicadas": 0, "despesas": 4, "receitas": 2}


def test_csv_ponto_decimal_com_separador_virgula(autenticado):
    r = analisar(autenticado, (FIXTURES / "extrato_ponto_decimal.csv").read_bytes(),
                 nome="extrato.csv")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["formato"] == "csv"
    assert resumo_linhas(corpo["linhas"]) == [
        ("2026-11-02", 1250, "despesa", "Uber trip"),
        ("2026-11-03", 250000, "receita", "Salary"),
        ("2026-11-04", 13075, "despesa", "Market"),
        ("2026-11-05", 1999, "receita", "Refund"),
    ]


def test_linha_invalida_no_meio_nao_derruba_o_arquivo(autenticado):
    r = analisar(autenticado, (FIXTURES / "extrato_linha_invalida.csv").read_bytes(),
                 nome="extrato.csv", separador=";")

    assert r.status_code == 200, r.text
    corpo = r.json()
    linhas = corpo["linhas"]
    # a linha ruim (31/02, valor 'abc') NÃO some: aparece no meio, marcada 'ignorar',
    # sem data/valor/sinal; as boas chegam intactas e em ordem
    assert len(linhas) == 6
    ruim = linhas[2]
    assert ruim["erro"] == "ignorar"
    assert ruim["descricao"] == "Teste"
    assert ruim["data"] is None and ruim["valor_cents"] is None and ruim["sinal"] is None
    boas = [l for l in linhas if l["erro"] is None]
    assert resumo_linhas(boas) == [
        ("2026-11-02", 5000, "despesa", "Mercado"),
        ("2026-11-03", 300000, "receita", "Salário"),
        ("2026-11-05", 840, "despesa", "Padaria"),
        ("2026-11-06", 6000, "despesa", "Cinema"),
        ("2026-11-07", 2500, "receita", "Reembolso"),
    ]
    # o resumo conta só o que é lançável (a ruim fica fora do total)
    assert corpo["resumo"] == {"total": 5, "duplicadas": 0, "despesas": 3, "receitas": 2}


def test_formato_vem_do_conteudo_nao_da_extensao(autenticado):
    ofx = (FIXTURES / "extrato_banco_xml.ofx").read_bytes()
    csv = (FIXTURES / "extrato_ponto_decimal.csv").read_bytes()

    r_ofx = analisar(autenticado, ofx, nome="extrato.txt")
    r_csv = analisar(autenticado, csv, nome="extrato.ofx")

    assert r_ofx.status_code == 200, r_ofx.text
    assert r_ofx.json()["formato"] == "ofx"
    assert len(r_ofx.json()["linhas"]) == 4
    assert r_csv.status_code == 200, r_csv.text
    assert r_csv.json()["formato"] == "csv"
    assert len(r_csv.json()["linhas"]) == 4


# ---------- limite de bytes ----------

def _csv_de_exatamente(n_bytes: int) -> bytes:
    prefixo = b"Data;Descricao;Valor\n05/11/2026;"
    sufixo = b";1,00\n"
    miolo = n_bytes - len(prefixo) - len(sufixo)
    conteudo = prefixo + b"x" * miolo + sufixo
    assert len(conteudo) == n_bytes
    return conteudo


def test_limite_de_bytes_aceita_exatamente_n_e_recusa_n_mais_1(autenticado, monkeypatch):
    # a constante é lida a cada requisição: o monkeypatch vale
    monkeypatch.setattr(importador, "LIMITE_ARQUIVO_BYTES", 200)

    no_limite = analisar(autenticado, _csv_de_exatamente(200), nome="limite.csv", separador=";")
    acima = analisar(autenticado, _csv_de_exatamente(201), nome="limite.csv", separador=";")

    assert no_limite.status_code == 200, no_limite.text
    assert len(no_limite.json()["linhas"]) == 1
    assert acima.status_code == 413
    assert "10 MB" in acima.json()["detail"]


# ---------- limite de linhas (só o /confirmar tem teto) ----------

def _linhas_confirmar(n: int) -> list[dict]:
    return [{"data": "2026-11-05", "valor_cents": 100, "descricao": f"compra {i}",
             "sinal": "despesa", "conta_id": None} for i in range(n)]


def test_confirmar_aceita_exatamente_2000_linhas(autenticado):
    r = confirmar(autenticado, _linhas_confirmar(2000), nome="grande.csv", formato="csv")

    assert r.status_code == 200, r.text
    assert r.json()["inseridos"] == 2000
    assert contar("lancamentos_variaveis") == 2000
    assert contar("importacoes") == 1


def test_confirmar_com_2001_linhas_e_422_e_nao_grava_nada(autenticado):
    r = confirmar(autenticado, _linhas_confirmar(2001), nome="grande.csv", formato="csv")

    assert r.status_code == 422
    assert contar("importacoes") == 0
    assert contar("lancamentos_variaveis") == 0
    assert contar("entradas") == 0


def test_caminho_completo_com_csv_de_500_linhas(autenticado):
    cabecalho = "Data;Descrição;Valor\n"
    corpo = "".join(f"{(i % 28) + 1:02d}/11/2026;Compra número {i};{i + 1},00\n" for i in range(500))

    r = analisar(autenticado, (cabecalho + corpo).encode("utf-8"), nome="grande.csv", separador=";")

    assert r.status_code == 200, r.text
    linhas = r.json()["linhas"]
    assert len(linhas) == 500
    assert r.json()["resumo"]["total"] == 500 and r.json()["resumo"]["duplicadas"] == 0
    # valores positivos no CSV = receita (sem sinal de menos): 1,00 .. 500,00
    assert linhas[0]["valor_cents"] == 100 and linhas[499]["valor_cents"] == 50000

    fim = confirmar(autenticado, [corpo_linha(l) for l in linhas], nome="grande.csv", formato="csv")

    assert fim.status_code == 200, fim.text
    assert fim.json()["inseridos"] == 500
    assert contar("entradas") == 500


# ---------- binário renomeado ----------

def _png_minimo() -> bytes:
    def bloco(tipo: bytes, dados: bytes) -> bytes:
        crc = zlib.crc32(tipo + dados) & 0xFFFFFFFF
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", ihdr) + bloco(b"IDAT", idat) + bloco(b"IEND", b"")


def _zip_minimo() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("extrato.txt", "nada de extrato aqui\n" * 20)
    return buf.getvalue()


def _pdf_ficticio() -> bytes:
    return b"%PDF-1.4\n" + bytes(range(256)) * 8


BINARIOS = {"png": _png_minimo, "zip": _zip_minimo, "pdf": _pdf_ficticio}


@pytest.mark.parametrize("nome", ["extrato.csv", "extrato.ofx"])
@pytest.mark.parametrize("tipo", sorted(BINARIOS))
def test_binario_renomeado_e_422_ilegivel_e_nada_e_gravado(autenticado, tipo, nome):
    r = analisar(autenticado, BINARIOS[tipo](), nome=nome)

    assert r.status_code == 422, r.text
    assert "arquivo ilegável" in r.json()["detail"]
    assert contar("importacoes") == 0
    assert contar("lancamentos_variaveis") == 0
    assert contar("entradas") == 0
