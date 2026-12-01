"""Importador OFX/CSV determinístico: extrato entra, lançamento sai — sem IA, sem rede.

Decisões de arquitetura (o porquê, já que o formato é o que mais muda):

* **Parseia em Python, ponto.** OFX/CSV são formatos de linha; o parser é
  determinístico e testável, e a importação funciona igual no desktop sem
  internet. A IA existente (/ia/extrair-itens) continua sendo o caminho de
  PDF/foto — este router não a substitui nem a chama.
* **Dedupe por `origem_hash`** (migration 023): sha256 de
  `f"{alvo}|{data}|{valor_cents}|{normalizar_busca(descricao)}|{conta_id ou ''}"`,
  calculado sobre a linha LIDA DO ARQUIVO, antes das regras. FITID não entra
  por ser instável entre bancos — o hash é o FITID da casa.
* **Regras de automação rodam no analisar (para mostrar o resultado) e de
  novo no confirmar (defesa)**, exatamente como em /variaveis: a regra vence,
  nunca grava nada sozinha, e o INSERT é deste router (não reusamos o POST de
  variáveis porque lançamento importado carrega origem_hash e vem em lote).
* **Tudo-ou-nada com uma exceção honesta:** erro em qualquer linha aborta o
  lote inteiro (a conexão do `get_db` só comita no sucesso), mas pulo de
  duplicado NÃO é erro — é o dedupe fazendo o trabalho pedido, contado na
  resposta e registrado em `importacoes`.
* **Sem forma inventada:** linha de importação chega sem forma de pagamento;
  em conta cartão a forma fica NULL (a fatura lê a data, não a forma), e
  `conferir_conta_lancamento` só reclama quando uma REGRA escreveu uma forma
  incompatível com a conta — a mesma regra de variáveis, no estado final.
* **SEGURANÇA:** todo regex aqui é constante interna de parser (tags OFX,
  separadores, datas). Nada de padrão vindo do usuário: o `separador` é
  conferido contra um conjunto fechado e o `mapeamento` só escolhe coluna por
  nome/índice, nunca casa expressão.
"""

import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

from defusedxml import DefusedXmlException, ElementTree
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ..auth import limiter
from ..db import get_db
from ..regras import aplicar_regras
from ..util import agora_iso, normalizar_busca
from .contas_bancarias import conferir_conta_lancamento

router = APIRouter(prefix="/importar", tags=["importador"])

# 10 MB de texto são dezenas de milhares de linhas — extrato nenhum honesto
# passa disso, e o teto protege a memória do processo (o LimiteCorpo de 25 MB
# do main.py continua valendo para o envelope multipart inteiro).
LIMITE_ARQUIVO_BYTES = 10 * 1024 * 1024
MAX_LINHAS = 2000
SEPARADORES_CSV = {",", ";", "\t", "|"}

# ---------- parsing de valor e data ----------

def parse_valor_brl(texto: str) -> int:
    """Texto de valor de extrato → centavos com sinal. Levanta ValueError legível.

    Cobre as formas que os bancos brasileiros efetivamente cospem em CSV:
    '1.234,56', '1234,56', '-1234.56', 'R$ 1.234,56', '(1.234,56)' (contábil),
    traço por baixo e espaços. A ambiguidade do ponto sozinho é decidida pelo
    padrão de grupos de milhar ('1.234' / '1.234.567' → milhar; '12.34' →
    decimal) porque CSV brasileiro usa ponto como separador de milhar; OFX não
    passa por aqui (lá o ponto SEMPRE é decimal — ver _centavos_ofx).
    """
    bruto = (texto or "").strip()
    if not bruto:
        raise ValueError("valor vazio")
    negativo = False
    if bruto.startswith("(") and bruto.endswith(")"):
        negativo, bruto = True, bruto[1:-1].strip()
    # Paridade do '-' sobrevive ao sinal grudado no símbolo ('R$-45,90') e ao
    # traço por baixo ('45,90-') de geradores contábeis: qualquer '-' que sobra
    # é sinal, e dois deles ('--') cancelam tão malformados quanto somam.
    if bruto.count("-") % 2 == 1:
        negativo = not negativo
    numero = re.sub(r"[^0-9.,]", "", bruto)
    if not numero or not numero.strip(".,"):
        raise ValueError(f"não é um número: {texto!r}")
    tem_virgula, tem_ponto = "," in numero, "." in numero
    if tem_virgula and tem_ponto:
        # O último separador é o decimal; o outro é milhar (nunca os dois).
        if numero.rfind(",") > numero.rfind("."):
            numero = numero.replace(".", "").replace(",", ".")
        else:
            numero = numero.replace(",", "")
    elif tem_virgula:
        # CSV brasileiro: vírgula é decimal, SEMPRE. '1,234' é 1,23 e não milhar.
        numero = numero.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", numero):
        numero = numero.replace(".", "")
    try:
        valor = Decimal(numero)
    except InvalidOperation:
        raise ValueError(f"não é um número: {texto!r}")
    # Metade para cima em módulo (ROUND_HALF_UP é meio-fora-de-zero): R$ 0,005
    # vira 1 centavo, tanto no gasto quanto no recebimento.
    cents = int((valor * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return -cents if negativo else cents


def _centavos_ofx(texto: str) -> int:
    """TRNAMT do OFX: sinal + ponto decimal fixo do formato. Sem heurística BR."""
    bruto = (texto or "").strip()
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", bruto):
        raise ValueError(f"TRNAMT fora do formato OFX: {texto!r}")
    return int((Decimal(bruto) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


_RE_DATA_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_RE_DATA_BR = re.compile(r"^(\d{1,2})([/\-])(\d{1,2})\2(\d{4})$")
_RE_DATA_COMPACTA = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def parse_data_arquivo(texto: str) -> str:
    """Data de arquivo (DD/MM/AAAA, DD-MM-AAAA, AAAA-MM-DD, AAAAMMDD) → ISO.

    Devolve sempre 'YYYY-MM-DD' VALIDADA: dia 31 em fevereiro não passa, e o
    banco só armazena datas de calendário (mesma disciplina da util.validar_data,
    que existe porque data fora do padrão some de todo recorte mensal em silêncio).
    """
    bruto = (texto or "").strip()
    for regex, ordem in ((_RE_DATA_ISO, "ymd"), (_RE_DATA_BR, "dmy"), (_RE_DATA_COMPACTA, "ymd_compacto")):
        m = regex.match(bruto)
        if not m:
            continue
        if ordem == "dmy":
            dia, _sep, mes, ano = m.groups()
        else:
            ano, mes, dia = m.groups()
        try:
            return date(int(ano), int(mes), int(dia)).isoformat()
        except ValueError:
            raise ValueError(f"data inválida (não existe no calendário): {texto!r}")
    raise ValueError(f"data não reconhecida: {texto!r}")


# ---------- dedupe ----------

def hash_importacao(alvo: str, data: str, valor_cents: int, descricao: str,
                    conta_id: int | None) -> str:
    """A impressão digital da linha vinda do arquivo (documentada na migration 023).

    `alvo` é 'variavel'/'entrada' e entra na chave de propósito: um débito e um
    crédito idênticos são lançamentos diferentes, não um duplicado do outro.
    """
    chave = "|".join((
        alvo,
        data,
        str(valor_cents),
        normalizar_busca(descricao) or "",
        str(conta_id) if conta_id is not None else "",
    ))
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()


def _hashes_no_banco(db: sqlite3.Connection) -> set[str]:
    """Todos os hashes já importados, nas duas tabelas de movimento.

    Uma consulta em vez de uma por linha: o personal-app tem milhares de
    lançamentos no pior caso, e origem_hash indexado (023) torna o UNION barato.
    """
    return {r[0] for r in db.execute(
        "SELECT origem_hash FROM lancamentos_variaveis WHERE origem_hash IS NOT NULL"
        " UNION SELECT origem_hash FROM entradas WHERE origem_hash IS NOT NULL")}


# ---------- OFX ----------

_MARCA_OFX = re.compile(r"ofxheader|ofx:|<\s*ofx[\s>]|<stmttrn", re.IGNORECASE)
_ABERTURA_STMTTRN = re.compile(r"<STMTTRN[\s/>]", re.IGNORECASE)
_FECHAMENTO_STMTTRN = re.compile(r"</STMTTRN\s*>", re.IGNORECASE)
_TAG_VALOR = re.compile(r"<([A-Za-z]+)(?:\s[^>]*)?>\s*([^<]*)")


def _eh_ofx(texto: str) -> bool:
    return bool(_MARCA_OFX.search(texto[:4096])) or "<STMTTRN" in texto.upper()


def _campos_de_bloco_sgmt(bloco: str) -> dict[str, str]:
    """Lê <TAG>valor de um bloco SGML (tags sem fechamento, como OFX 1.x manda).

    regex constante por design; primeiro valor não vazio de cada tag vence —
    dentro de <STMTTRN> as tags não se repetem, e repetição seria lixo de
    banco específico que não merece segunda opinião.
    """
    cortado = _FECHAMENTO_STMTTRN.search(bloco)
    if cortado:
        bloco = bloco[: cortado.start()]
    saida: dict[str, str] = {}
    for tag, valor in _TAG_VALOR.findall(bloco):
        t = tag.upper()
        if valor.strip() and t not in saida:
            saida[t] = valor.strip()
    return saida


def _blocos_ofx(texto: str) -> list[dict]:
    """Extrai os campos de cada bloco <STMTTRN>...</STMTTRN> (ou até o próximo)."""
    posicoes = [m.start() for m in _ABERTURA_STMTTRN.finditer(texto)]
    blocos = []
    for i, ini in enumerate(posicoes):
        fim = posicoes[i + 1] if i + 1 < len(posicoes) else len(texto)
        campos = _campos_de_bloco_sgmt(texto[ini:fim])
        if campos:
            blocos.append(campos)
    return blocos


def _blocos_ofx_xml(texto: str) -> list[dict]:
    """Caminho OFX 2.x bem-formado: defusedxml no documento inteiro.

    O arquivo vem de fora (banco, e-mail, download): DTD e entidades (XXE, bilhão
    de risadas) são recusados em vez de expandidos — OFX legítimo não usa nenhum.
    """
    try:
        raiz = ElementTree.fromstring(texto, forbid_dtd=True)
    except DefusedXmlException:
        raise ValueError("o arquivo OFX contém DTD ou entidades XML, que não são aceitos por segurança")
    saida = []
    for no in raiz.iter():
        if no.tag.split("}")[-1].upper() != "STMTTRN":
            continue
        campos = {}
        for filho in no:
            t = filho.tag.split("}")[-1].upper()
            valor = (filho.text or "").strip()
            if valor and t not in campos:
                campos[t] = valor
        if campos:
            saida.append(campos)
    return saida


def _parse_ofx(texto: str) -> list[dict]:
    """OFX → registros crus {data, valor, descricao}; ValueError em arquivo ilegável.

    Tenta XML primeiro; se o documento todo não é bem-formado (o OFX 1.x SGML
    NUNCA fecha tag), volta para o recorte de blocos — que também serve como
    rede para XML meio-sujo de banco.
    """
    try:
        campos_lista = _blocos_ofx_xml(texto)
    except ElementTree.ParseError:
        campos_lista = _blocos_ofx(texto)
    if not campos_lista:
        campos_lista = _blocos_ofx(texto)  # ET parseou mas não achou STMTTRN (header + SGML)
    registros = []
    for campos in campos_lista:
        # DTPOSTED: YYYYMMDD[THHMMSS[±HHMM]] — tudo depois de 'T' ou '[' é hora/timezone.
        data_bruta = re.split(r"[T\[]", campos.get("DTPOSTED", ""), 1)[0].strip()
        data: str | None
        try:
            data = parse_data_arquivo(data_bruta)
        except ValueError:
            data = None
        valor: int | None
        try:
            valor = _centavos_ofx(campos.get("TRNAMT", ""))
        except ValueError:
            valor = None
        descricao = campos.get("NAME") or campos.get("MEMO") or ""
        registros.append({"data": data, "valor": valor, "descricao": descricao})
    if not registros:
        raise ValueError("nenhum bloco <STMTTRN> encontrado")
    return registros


# ---------- CSV ----------

def _decodiar(conteudo: bytes) -> str:
    """utf-8 (com BOM) → latin-1. É o par que os arquivos de banco usam na prática.

    latin-1 decodifica QUALQUER byte, então nunca levanta — conteúdo binário
    vira texto estranho que os parsers rejeitam como 'arquivo ilegável', e
    nenhum stack trace de UnicodeDecodeError chega à resposta.
    """
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")


def _linha_tem_data(linha: list[str]) -> bool:
    """Alguma célula da linha é uma data de verdade? (detecção de cabeçalho)"""
    for celula in linha:
        if not celula.strip():
            continue
        try:
            parse_data_arquivo(celula)
        except ValueError:
            continue
        return True
    return False


def _resolve_coluna(valor, campo: str, cabecalho: list[str] | None) -> int:
    """Valor do mapeamento (nome ou índice) → índice da coluna. 422 legível se não."""
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        if valor.isdigit():
            return int(valor)
        if cabecalho:
            alvo = normalizar_busca(valor.strip())
            for i, nome in enumerate(cabecalho):
                if normalizar_busca(nome.strip()) == alvo:
                    return i
            raise HTTPException(422, f"mapeamento CSV: a coluna '{valor}' do campo '{campo}' não existe no cabeçalho")
        raise HTTPException(422, f"mapeamento CSV: o campo '{campo}' veio como '{valor}', mas o arquivo não tem cabeçalho — use o índice da coluna (0, 1, 2...)")
    raise HTTPException(422, f"mapeamento CSV: o campo '{campo}' deve ser um nome de coluna ou um índice")


def _mapeamento_padrao(cabecalho: list[str] | None) -> dict:
    """Sem mapeamento: nomes 'data'/'valor'/'descricao' no cabeçalho, senão 0/1/2.

    Alias aceitos por prefixo normalizado ('Data da Compra' → data,
    'Descrição Original' → descricao) porque pedir o JSON exato de três campos
    para um CSV óbvio seria burocracia. Não achou nada? Cai na posição crua
    (0/1/2) em silêncio: lixo sem mapeamento vira 'arquivo ilegável' na triagem
    de linhas (todas inválidas), e é essa mensagem — não uma sobre colunas —
    que descreve o problema para quem soltou um PNG renomeado de .csv.
    """
    if not cabecalho:
        return {"data": 0, "valor": 1, "descricao": 2}
    ALIAS = {"data": ("data", "date"), "valor": ("valor", "amount", "value", "montante"),
             "descricao": ("descr", "name", "hist", "memo")}
    achadas = {}
    for campo, prefixos in ALIAS.items():
        for i, nome in enumerate(cabecalho):
            n = normalizar_busca(nome.strip()) or ""
            if any(n.startswith(p) for p in prefixos):
                achadas[campo] = i
                break
    if len(achadas) == 3:
        return achadas
    return {"data": 0, "valor": 1, "descricao": 2}


def _parse_csv(texto: str, separador: str, mapeamento: dict | None) -> list[dict]:
    """CSV pt-BR → registros crus {data, valor, descricao}.

    Cabeçalho detectado pelo conteúdo: se a primeira linha tem alguma data
    parseável, ela é DADO e o mapeamento é por índice; senão é cabeçalho e o
    mapeamento pode usar nomes (a comparação ignora caixa/acentos via
    normalizar_busca — 'Descrição' e 'descricao' são a mesma coluna).
    """
    linhas = [r for r in csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
              if any(c.strip() for c in r)]
    if not linhas:
        raise ValueError("CSV sem linhas de dados")
    cabecalho: list[str] | None = None
    dados = linhas
    if not _linha_tem_data(linhas[0]):
        cabecalho = linhas[0]
        dados = linhas[1:]
        if not dados:
            raise ValueError("CSV tem só o cabeçalho, nenhuma transação")
    mapa = mapeamento if mapeamento is not None else _mapeamento_padrao(cabecalho)
    if not isinstance(mapa, dict):
        raise HTTPException(422, "mapeamento CSV deve ser um objeto {data, valor, descricao}")
    try:
        i_data = _resolve_coluna(mapa.get("data"), "data", cabecalho)
        i_valor = _resolve_coluna(mapa.get("valor"), "valor", cabecalho)
        i_descricao = _resolve_coluna(mapa.get("descricao"), "descricao", cabecalho)
    except TypeError:  # mapa sem um dos campos obrigatórios
        raise HTTPException(422, "mapeamento CSV exige os campos data, valor e descricao")
    registros = []
    for linha in dados:
        celular = lambda i: linha[i].strip() if 0 <= i < len(linha) else ""
        data: str | None
        try:
            data = parse_data_arquivo(celular(i_data))
        except ValueError:
            data = None
        valor: int | None
        try:
            valor = parse_valor_brl(celular(i_valor))
        except ValueError:
            valor = None
        registros.append({"data": data, "valor": valor, "descricao": celular(i_descricao)})
    return registros


# ---------- linhas → resposta / banco ----------

def _alvo_de(sinal: str) -> str:
    return "variavel" if sinal == "despesa" else "entrada"


def _sinal_de(valor: int) -> str:
    # TRNAMT negativo é o que sai da conta (despesa); positivo/zero entra.
    return "despesa" if valor < 0 else "receita"


def _montar_linhas(db: sqlite3.Connection, registros: list[dict],
                   conta_id: int | None) -> tuple[list[dict], dict]:
    """Enriquece cada linha com regras, dedupe (banco + intra-arquivo) e resumo.

    O `duplicada` do banco usa os hashes JÁ gravados; o intra-arquivo marca a
    SEGUNDA ocorrência em diante (motivo 'arquivo') — a primeira é a que vale.
    """
    existentes = _hashes_no_banco(db)
    vistos: set[str] = set()
    linhas, resumo = [], {"total": 0, "duplicadas": 0, "despesas": 0, "receitas": 0}
    for reg in registros:
        if reg["data"] is None or reg["valor"] is None:
            # Linha inválida não some da tela — aparece marcada como 'ignorar',
            # porque extrato com linha descartada em silêncio é conta errada.
            linhas.append({"data": None, "valor_cents": None, "descricao": reg["descricao"],
                           "sinal": None, "forma": None, "categoria_id": None, "regra": [],
                           "duplicada": False, "motivo_dup": None, "conta_id": conta_id,
                           "erro": "ignorar"})
            continue
        valor_cents = abs(reg["valor"])
        sinal = _sinal_de(reg["valor"])
        alvo = _alvo_de(sinal)
        h = hash_importacao(alvo, reg["data"], valor_cents, reg["descricao"], conta_id)
        duplicada = h in existentes
        motivo = "banco" if duplicada else None
        if not duplicada and h in vistos:
            duplicada, motivo = True, "arquivo"
        resumo["total"] += 1
        if duplicada:
            resumo["duplicadas"] += 1
        else:
            resumo["despesas" if sinal == "despesa" else "receitas"] += 1
        vistos.add(h)
        candidato, aplicadas = aplicar_regras(db, {
            "descricao": reg["descricao"], "categoria_id": None,
            "valor_cents": valor_cents, "data": reg["data"], "forma_pagamento": None,
        })
        linhas.append({
            "data": reg["data"],
            "valor_cents": valor_cents,
            # `descricao` é a que VEIO do arquivo — é dela que o hash é feito, e
            # confirmar precisa recomputar a mesma chave. A categoria/forma que
            # a regra definiu estão nos campos próprios; se a regra RENOMEAR a
            # descrição, o nome novo só aparece no lançamento gravado.
            "descricao": reg["descricao"],
            "sinal": sinal,
            "forma": candidato.get("forma_pagamento"),
            "categoria_id": candidato.get("categoria_id"),
            "regra": aplicadas,
            "duplicada": duplicada,
            "motivo_dup": motivo,
            "conta_id": conta_id,
            "erro": None,
        })
    return linhas, resumo


class LinhaConfirmar(BaseModel):
    """Linha no MESMO formato que /analisar devolve (campos extras são ignorados).

    `descricao` é a original do arquivo (o hash é dela), e `forma`/`categoria_id`
    que a tela mostrar NÃO são aceitos como verdade: o confirmar re-aplica as
    regras e usa o resultado — automação que pudesse ser substituída pelo body
    deixaria de ser automação.
    """
    data: str
    valor_cents: int = Field(ge=0)
    descricao: str = ""
    sinal: Literal["despesa", "receita"]
    conta_id: int | None = None


class ConfirmarIn(BaseModel):
    arquivo: str = Field(max_length=200)
    formato: Literal["ofx", "csv"]
    linhas: list[LinhaConfirmar] = Field(max_length=MAX_LINHAS)


@router.post("/analisar")
@limiter.limit("10/minute")
def analisar(request: Request, arquivo: UploadFile,
             conta_id: int | None = Form(default=None),
             separador: str = Form(default=","),
             mapeamento: str | None = Form(default=None),
             db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Lê o arquivo e devolve as linhas PRONTAS para marcar, sem gravar nada.

    Detecta OFX pelo conteúdo (cabeçalho OFXHEADER/OFX: ou tags STMTTRN); o que
    não é OFX é tratado como CSV. Nada aqui toca em banco de movimento: a única
    escrita é impossível por construção (a função não faz INSERT nenhum).
    """
    if conta_id is not None:
        conferir_conta_lancamento(db, conta_id, None)
    if separador not in SEPARADORES_CSV:
        raise HTTPException(422, f"separador deve ser um de: {', '.join(repr(s) for s in SEPARADORES_CSV)}")
    mapa = None
    if mapeamento:
        try:
            mapa = json.loads(mapeamento)
        except (ValueError, TypeError):
            raise HTTPException(422, "mapeamento deve ser um JSON {data, valor, descricao}")

    conteudo = arquivo.file.read(LIMITE_ARQUIVO_BYTES + 1)
    if len(conteudo) > LIMITE_ARQUIVO_BYTES:
        raise HTTPException(413, "arquivo maior que 10 MB")
    if not conteudo:
        raise HTTPException(422, "arquivo vazio")

    try:
        texto = _decodiar(conteudo)
        formato = "ofx" if _eh_ofx(texto) else "csv"
        registros = _parse_ofx(texto) if formato == "ofx" else _parse_csv(texto, separador, mapa)
        linhas, resumo = _montar_linhas(db, registros, conta_id)
    except HTTPException:
        raise
    except Exception as e:
        # Lixo binário, codificação impossível, formato desconhecido: um 422 com
        # a frase legível — nunca o traceback (o detalhe técnico não ajuda ninguém
        # e pode vazar estrutura interna).
        raise HTTPException(422, f"arquivo ilegável: {e}")
    if registros and resumo["total"] == 0:
        # Reconhecemos a casca (tags/células) mas TODAS as linhas têm data ou
        # valor inválidos: é o mesmo 'ilegável' por baixo — um arquivo que não
        # diz nada não merece uma tela de 40 checkboxes 'ignorar'.
        raise HTTPException(422, "arquivo ilegável: nenhuma linha com data e valor reconhecidos")
    return {"formato": formato, "linhas": linhas, "resumo": resumo}


@router.post("/confirmar")
@limiter.limit("10/minute")
def confirmar(request: Request, body: ConfirmarIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Grava as linhas escolhidas, re-checando dedupe e re-aplicando as regras.

    Fail-safe entre analisar e confirmar: se a linha virou duplicada no meio do
    caminho (alguém lançou a mesma coisa pelo caminho manual, ou outro lote a
    trouxe), ela é PULADA, não inserida — o pulo aparece no contador da resposta
    e na linha de `importacoes`. Erro verdadeiro (linha inválida, conta que não
    existe, categoria de regra removida no meio) aborta o lote inteiro:
    `get_db` só comita se a função voltar sem exceção.

    `criado_em` de `importacoes` é carimbado com `agora_iso()` (fuso do app), não
    com o CURRENT_TIMESTAMP default da coluna — que é UTC e mostraria a
    importação 3 horas à frente do relógio de quem a fez.
    """
    if not body.linhas:
        raise HTTPException(422, "nenhuma linha para importar")
    existentes = _hashes_no_banco(db)
    vistos: set[str] = set()
    inseridos = pulados = 0
    contas_do_lote: set[int | None] = set()

    for indice, linha in enumerate(body.linhas, start=1):
        try:
            data = parse_data_arquivo(linha.data)
        except ValueError as e:
            raise HTTPException(422, f"linha {indice}: {e}")
        valor_cents = abs(linha.valor_cents)
        alvo = _alvo_de(linha.sinal)
        h = hash_importacao(alvo, data, valor_cents, linha.descricao, linha.conta_id)
        if h in vistos:
            pulados += 1  # repetida dentro do próprio lote
            continue
        if h in existentes:
            pulados += 1  # virou duplicada entre o analisar e aqui — o fail-safe
            continue
        vistos.add(h)

        candidato, aplicadas = aplicar_regras(db, {
            "descricao": linha.descricao, "categoria_id": None,
            "valor_cents": valor_cents, "data": data, "forma_pagamento": None,
        })
        descricao = (candidato.get("descricao") or "").strip()
        forma_final = candidato.get("forma_pagamento")
        contas_do_lote.add(linha.conta_id)
        # Conta × forma, no ESTADO FINAL (depois das regras) — mesma disciplina
        # de variáveis.py. Linha de importação não traz forma; se não houve
        # regra escrevendo uma, `forma_final` é NULL e conta cartão aceita.
        if alvo == "variavel":
            conferir_conta_lancamento(db, linha.conta_id, forma_final)
            try:
                db.execute(
                    """INSERT INTO lancamentos_variaveis
                       (descricao, categoria_id, valor_cents, data, forma_pagamento, conta_id, origem_hash)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (descricao, candidato.get("categoria_id"), valor_cents, data,
                     forma_final, linha.conta_id, h),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(400, f"linha {indice}: referência inexistente (categoria definida por regra ou conta)")
        else:
            conferir_conta_lancamento(db, linha.conta_id, None)
            try:
                db.execute(
                    """INSERT INTO entradas
                       (descricao, categoria_id, valor_cents, data, recorrente, conta_id, origem_hash)
                       VALUES (?, ?, ?, ?, 0, ?, ?)""",
                    (descricao, candidato.get("categoria_id"), valor_cents, data,
                     linha.conta_id, h),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(400, f"linha {indice}: referência inexistente (categoria definida por regra ou conta)")
        existentes.add(h)
        inseridos += 1

    # `conta_id` do lote é informativo: só tem valor quando TODAS as linhas
    # escolhidas apontam para a mesma conta (mistura fica NULL, sem mentir).
    conta_usada = contas_do_lote.pop() if len(contas_do_lote) == 1 else None
    cur = db.execute(
        "INSERT INTO importacoes (arquivo, formato, conta_id, itens_inseridos, itens_pulados, criado_em)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        ((body.arquivo or "importacao").strip()[:200], body.formato, conta_usada, inseridos, pulados, agora_iso()),
    )
    return {"inseridos": inseridos, "pulados_duplicados": pulados, "importacao_id": cur.lastrowid}


@router.get("/historico")
def historico(db: sqlite3.Connection = Depends(get_db, scope="function")):
    """As últimas 20 importações — arquivo, formato, conta e o que entrou × foi barrado."""
    linhas = db.execute(
        """SELECT i.*, c.nome AS conta_nome
           FROM importacoes i LEFT JOIN contas_bancarias c ON c.id = i.conta_id
           ORDER BY i.id DESC LIMIT 20""").fetchall()
    return {"itens": [dict(r) for r in linhas]}
