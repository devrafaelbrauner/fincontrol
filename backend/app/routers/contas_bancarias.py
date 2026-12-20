"""Otimização de Recursos: onde o dinheiro ESTÁ, e como isso muda.

O resto do app rastreia fluxo; aqui é estoque. Ver a migration 012 para o porquê
de os dois eixos serem independentes.

A migration 021 acrescentou o lado estrutural: conta com `tipo` (cartão tem
fechamento/vencimento) e lançamentos que podem dizer de onde saíram. O eixo de
saldo continua intocado — `conta_id` não move saldo nenhum, ele só responde
"deste instrumento"; a fatura abaixo é 100% leitura derivada.

**Nada de variação é armazenado.** `saldo_anterior`, `variacao_cents` e
`variacao_pct` saem sempre da comparação entre as duas leituras mais recentes —
mesma regra que o schema aplica a status de pagamento, e o que garante que
corrigir uma leitura errada recalcule tudo em vez de deixar número velho para trás.
"""

import sqlite3
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, model_validator

from ..db import get_db
from ..util import agora_iso, conferir_versao, montar_set, somar_meses, validar_competencia, vencimento

router = APIRouter(prefix="/contas-bancarias", tags=["contas-bancarias"])

# Mesmo fechamento do CHECK da migration 021. O Pydantic devolve 422 com o nome
# do campo antes do INSERT, então o CHECK do schema fica como rede de segurança
# de quem escreve no banco por fora (nunca pelo app).
ContaTipo = Literal["corrente", "poupanca", "cartao", "dinheiro", "outro"]

# O que NÃO se paga com cartão: forma incompatível é o jeito errado de dizer
# "contei essa compra como se tivesse saído do Pix" — ela apareceria na fatura
# de um instrumento que nunca a cobrou.
FORMAS_FORA_DO_CARTAO = ("pix", "dinheiro", "debito")


def _validar_ciclo(tipo: str, fechamento_dia: int | None, vencimento_dia: int | None) -> None:
    """Regra contextual da migration 021: dias de ciclo só existem para cartão.

    `cartao` exige os dois (sem fechamento não há fatura a calcular, sem
    vencimento a tela mostra a fatura sem data de pagar); os outros tipos não
    podem ter nenhum — número órfão de instrumento é a semente do dado que a
    próxima pessoa lê e não sabe o que é.
    """
    for nome, valor in (("fechamento_dia", fechamento_dia), ("vencimento_dia", vencimento_dia)):
        if valor is not None and not 1 <= valor <= 31:
            raise HTTPException(422, f"'{nome}' deve estar entre 1 e 31")
    if tipo == "cartao":
        if fechamento_dia is None or vencimento_dia is None:
            raise HTTPException(
                422, "Conta cartão exige 'fechamento_dia' e 'vencimento_dia' (1 a 31) — "
                     "sem eles a fatura do mês não tem como ser calculada"
            )
    elif fechamento_dia is not None or vencimento_dia is not None:
        raise HTTPException(422, "Dia de fechamento e vencimento só se aplicam a conta tipo 'cartao'")


def conferir_conta_lancamento(db: sqlite3.Connection, conta_id: int | None,
                              forma_pagamento: str | None) -> None:
    """Validação compartilhada do vínculo lançamento → conta (variáveis e entradas).

    Conta inexistente segue a mesma regra das outras FK do app: erro do
    chamador, devolvido antes do INSERT com mensagem que nomeia o campo — não
    IntegrityError virando 500.

    A regra do cartão é só de ida: conta comum com forma 'credito' passa — pode
    ser cartão ainda não cadastrado, e travar obrigaria a cadastrar a conta
    ANTES de lançar, quando a fila certa é a inversa.
    """
    if conta_id is None:
        return
    conta = db.execute(
        "SELECT tipo, nome FROM contas_bancarias WHERE id = ?", (conta_id,)
    ).fetchone()
    if conta is None:
        raise HTTPException(400, "conta_id inexistente")
    if conta["tipo"] == "cartao" and forma_pagamento in FORMAS_FORA_DO_CARTAO:
        raise HTTPException(
            422,
            f"Compra na conta cartão '{conta['nome']}' usa forma_pagamento 'credito' — "
            f"'{forma_pagamento}' não passa por fatura de cartão",
        )


class ContaIn(BaseModel):
    banco: str
    nome: str
    tipo: ContaTipo = "corrente"
    fechamento_dia: int | None = None
    vencimento_dia: int | None = None
    # Opcional: sem ele a conta nasce sem leitura nenhuma e aparece como
    # "sem saldo registrado", em vez de fingir que tem R$ 0,00.
    saldo_inicial_cents: int | None = None


class ContaPatch(BaseModel):
    banco: str | None = None
    nome: str | None = None
    ativa: bool | None = None
    tipo: ContaTipo | None = None
    fechamento_dia: int | None = None
    vencimento_dia: int | None = None


class SaldoIn(BaseModel):
    """Aceita o novo saldo OU o quanto mudou — nunca os dois.

    O delta é aplicado NO SERVIDOR, sobre a leitura mais recente. Deixar o
    cliente calcular o absoluto abriria a porta para ele somar em cima de um
    saldo que já mudou noutro aparelho, gravando um total errado sem erro nenhum.
    """
    valor_cents: int | None = None
    delta_cents: int | None = None
    observacao: str | None = None

    @model_validator(mode="after")
    def _exatamente_um(self):
        if (self.valor_cents is None) == (self.delta_cents is None):
            raise ValueError("Informe valor_cents (novo saldo) ou delta_cents (quanto mudou), não ambos")
        return self


def _variacao(atual: int, anterior: int | None) -> tuple[int | None, float | None]:
    """Variação em valor e em %, a partir da leitura anterior.

    Sem leitura anterior, as duas são None — não zero: "não houve variação" e
    "não há com o que comparar" são coisas diferentes na tela.

    O percentual é None quando o anterior é zero, pela mesma razão que
    `historico.ts` já adota: sair de R$ 0,00 não tem variação percentual
    definível. O denominador usa o VALOR ABSOLUTO do anterior, então sair de
    −100 para −50 é +50% (melhorou), e não −50%.
    """
    if anterior is None:
        return None, None
    delta = atual - anterior
    if anterior == 0:
        return delta, None
    return delta, round(delta / abs(anterior) * 100, 1)


# As duas leituras mais recentes de cada conta, numeradas. Uma consulta só para
# a listagem inteira — com uma por conta, a tela viraria N+1 consultas.
_ULTIMAS_DUAS = """
    SELECT conta_id, valor_cents, registrado_em,
           ROW_NUMBER() OVER (PARTITION BY conta_id ORDER BY registrado_em DESC, id DESC) AS pos
    FROM saldos_conta
"""


def _leituras(db: sqlite3.Connection) -> dict[int, list[sqlite3.Row]]:
    por_conta: dict[int, list[sqlite3.Row]] = {}
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — _ULTIMAS_DUAS é texto fixo
    for r in db.execute(f"SELECT * FROM ({_ULTIMAS_DUAS}) WHERE pos <= 2 ORDER BY conta_id, pos"):
        por_conta.setdefault(r["conta_id"], []).append(r)
    return por_conta


def _conta_com_saldo(c: sqlite3.Row, leituras: list[sqlite3.Row]) -> dict:
    atual = leituras[0]["valor_cents"] if leituras else None
    anterior = leituras[1]["valor_cents"] if len(leituras) > 1 else None
    variacao, pct = _variacao(atual, anterior) if atual is not None else (None, None)
    return {
        "id": c["id"],
        "banco": c["banco"],
        "nome": c["nome"],
        "ativa": bool(c["ativa"]),
        # Campos da migration 021, aditivos: consumidores antigos da listagem
        # simplesmente os ignoram.
        "tipo": c["tipo"],
        "fechamento_dia": c["fechamento_dia"],
        "vencimento_dia": c["vencimento_dia"],
        "saldo_cents": atual,
        "saldo_anterior_cents": anterior,
        "variacao_cents": variacao,
        "variacao_pct": pct,
        # Quando o SALDO foi lido — não confundir com `versao`, que é a versão
        # da linha da conta (nome, banco, arquivamento) usada no If-Match.
        "atualizado_em": leituras[0]["registrado_em"] if leituras else None,
        "versao": c["versao"],
    }


@router.get("")
def listar(incluir_arquivadas: bool = False, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Contas, saldos, variações e a distribuição do total entre elas."""
    where = "" if incluir_arquivadas else "WHERE ativa = 1"
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — where é texto fixo ("" ou "WHERE ativa = 1")
    contas = db.execute(f"SELECT * FROM contas_bancarias {where} ORDER BY banco, nome").fetchall()
    leituras = _leituras(db)
    itens = [_conta_com_saldo(c, leituras.get(c["id"], [])) for c in contas]

    total = sum(i["saldo_cents"] or 0 for i in itens)
    for i in itens:
        # Distribuição: com total zero (ou uma carteira que se anula entre
        # positivo e negativo) não existe fatia — é o mesmo ÷0 do percentual.
        i["pct_do_total"] = (
            None if total == 0 or i["saldo_cents"] is None
            else round(i["saldo_cents"] / total * 100, 1)
        )

    # Variação consolidada: só entram as contas que têm com o que comparar.
    com_variacao = [i for i in itens if i["variacao_cents"] is not None]
    total_anterior = sum((i["saldo_anterior_cents"] or 0) for i in com_variacao)
    total_agora = sum((i["saldo_cents"] or 0) for i in com_variacao)
    variacao_total, pct_total = _variacao(total_agora, total_anterior if com_variacao else None)

    return {
        "itens": itens,
        "total_cents": total,
        "variacao_total_cents": variacao_total,
        "variacao_total_pct": pct_total,
        "contas_sem_saldo": sum(1 for i in itens if i["saldo_cents"] is None),
    }


@router.get("/reconciliacao/{competencia}")
def reconciliacao(competencia: str, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Variação REAL dos saldos no mês × o que os lançamentos explicam.

    Os dois eixos do app são independentes (ver migration 012), e é justamente
    por isso que compará-los informa: a diferença é dinheiro que se moveu sem
    passar por nenhum lançamento — transferência não registrada, rendimento,
    tarifa, ou simplesmente um gasto que ficou de fora.

    Não é um erro a corrigir automaticamente: é um teste de completude do
    controle. Por isso a resposta traz os três números e não "conserta" nada.
    """
    try:
        validar_competencia(competencia)
    except ValueError as e:
        raise HTTPException(400, str(e))

    # Primeira e última leitura DENTRO do mês, por conta. Sem leitura no mês a
    # conta fica de fora: não há variação observada para comparar, e assumir
    # zero misturaria "não mudou" com "não olhei".
    linhas = db.execute(
        """SELECT conta_id,
                  MIN(registrado_em) AS primeira, MAX(registrado_em) AS ultima
           FROM saldos_conta WHERE substr(registrado_em, 1, 7) = ?
           GROUP BY conta_id""",
        (competencia,),
    ).fetchall()

    variacao_saldos = 0
    contas_medidas = 0
    for r in linhas:
        # O saldo de PARTIDA é a última leitura ANTERIOR ao mês; sem ela, a
        # primeira do próprio mês (conta que nasceu no mês não "ganhou" o saldo
        # inicial — ele não veio de lugar nenhum).
        anterior = db.execute(
            """SELECT valor_cents FROM saldos_conta
               WHERE conta_id = ? AND substr(registrado_em, 1, 7) < ?
               ORDER BY registrado_em DESC, id DESC LIMIT 1""",
            (r["conta_id"], competencia),
        ).fetchone()
        fim = db.execute(
            "SELECT valor_cents FROM saldos_conta WHERE conta_id = ? AND registrado_em = ? "
            "ORDER BY id DESC LIMIT 1",
            (r["conta_id"], r["ultima"]),
        ).fetchone()
        if anterior is None:
            continue  # nasceu neste mês: nada a reconciliar
        variacao_saldos += fim["valor_cents"] - anterior["valor_cents"]
        contas_medidas += 1

    prefixo = competencia + "-%"
    entradas = db.execute(
        "SELECT COALESCE(SUM(valor_cents), 0) t FROM entradas WHERE data LIKE ?", (prefixo,)
    ).fetchone()["t"]
    # `desdobrado = 0` (migration 022): o pai desdobrado virou contêiner e seu
    # valor já mora nos filhos — contá-lo aqui explicaria duas vezes o mesmo
    # gasto, e a reconciliação é justamente a conta que não pode duplicar nada.
    variaveis = db.execute(
        "SELECT COALESCE(SUM(valor_cents), 0) t FROM lancamentos_variaveis "
        "WHERE data LIKE ? AND desdobrado = 0", (prefixo,)
    ).fetchone()["t"]
    fixas = db.execute(
        "SELECT COALESCE(SUM(valor_cents), 0) t FROM lancamentos_fixos "
        "WHERE competencia = ? AND data_pagamento IS NOT NULL", (competencia,)
    ).fetchone()["t"]
    # Só conta fixa PAGA entra: a não paga não saiu da conta, então cobrá-la aqui
    # criaria uma diferença que não existe.
    explicado = entradas - variaveis - fixas

    return {
        "competencia": competencia,
        "variacao_saldos_cents": variacao_saldos,
        "explicado_lancamentos_cents": explicado,
        "diferenca_cents": variacao_saldos - explicado,
        "contas_medidas": contas_medidas,
        "detalhe": {"entradas_cents": entradas, "variaveis_cents": variaveis,
                    "fixas_pagas_cents": fixas},
    }


def _janela_fatura(competencia: str, fechamento_dia: int) -> tuple[str, str]:
    """Primeira e última data (inclusive) das compras da fatura da competência.

    A fatura fecha no `fechamento_dia` da competência e reúne o que veio DEPOIS
    do fechamento anterior — o fecho de antes é o último dia da fatura passada,
    por isso o início é ele + 1. `vencimento()` cuida do recorte difícil: dia 31
    em mês curto cai no último dia, e aí a fatura encolhe alguns dias, como a do
    mundo real. Com fechamento = 1 a janela começa no dia 2 do mês anterior.

    É a janela de FACTURAR, não de pagar: compras de depois do fechamento entram
    na fatura do mês seguinte. Por isso a competência (mês da fatura) e não a
    data da compra decidem o corte.
    """
    fim = vencimento(competencia, fechamento_dia)
    inicio = date.fromisoformat(vencimento(somar_meses(competencia, -1), fechamento_dia)) + timedelta(days=1)
    return inicio.isoformat(), fim


@router.get("/{conta_id}/fatura")
def fatura(conta_id: int, competencia: str, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Fatura do cartão na competência: a janela, as compras, os pagamentos e o total.

    Só leitura derivada — nada aqui é gravado (mesma regra do saldo: corrigir um
    lançamento muda a fatura sem que ninguém precise recalcular nada).

    `pagamentos` (migration 022) é a quitação: transferências cujo DESTINO é
    este cartão, na mesma janela das compras. É campo ADITIVO e o
    `subtotal_cents` continua sendo SÓ compras — o pagamento não é gasto, é o
    dinheiro saindo de outra conta para cobrir os gastos; misturá-lo no
    subtotal dobraria a despesa na soma de qualquer consumidor. O que a tela
    mostra é o contraste entre os dois: quanto a fatura é, e quanto já foi
    pago dela.

    Datas comparadas como texto: `data` é ISO e o recorte por prefixo/inclusiva
    funciona igual ao resto do app.
    """
    try:
        validar_competencia(competencia)
    except ValueError as e:
        raise HTTPException(400, str(e))

    conta = db.execute(
        "SELECT * FROM contas_bancarias WHERE id = ?", (conta_id,)
    ).fetchone()
    if conta is None:
        raise HTTPException(404, "Conta não encontrada")
    if conta["tipo"] != "cartao":
        raise HTTPException(422, "Fatura só existe para conta tipo 'cartao'")
    if conta["fechamento_dia"] is None:
        # Estado que o router não deixa criar por fora, mas uma linha antiga ou
        # mexida à mão pode ter: dizer o que falta, em vez de calcular janela
        # com None e explodir em 500.
        raise HTTPException(422, "Cadastre o 'fechamento_dia' do cartão para calcular a fatura")

    inicio, fim = _janela_fatura(competencia, conta["fechamento_dia"])
    compras = [
        dict(r) for r in db.execute(
            """SELECT l.id, l.descricao, l.valor_cents, l.data, l.forma_pagamento,
                      c.nome AS categoria_nome
               FROM lancamentos_variaveis l
               LEFT JOIN categorias c ON c.id = l.categoria_id
               WHERE l.conta_id = ? AND l.data >= ? AND l.data <= ? AND l.desdobrado = 0
               ORDER BY l.data, l.id""",
            (conta_id, inicio, fim),
        )
    ]
    # Quitações na MESMA janela das compras: pagamento registrado fora dela não
    # aparece aqui — a régua dos dois é o mês da fatura no app do banco, e
    # mover um dos lados inventaria uma conta que ninguém consegue conferir.
    pagamentos = [
        dict(r) for r in db.execute(
            """SELECT t.id, t.valor_cents, t.data, t.descricao,
                      co.banco || ' — ' || co.nome AS origem_nome
               FROM transferencias t
               JOIN contas_bancarias co ON co.id = t.conta_origem_id
               WHERE t.conta_destino_id = ? AND t.data >= ? AND t.data <= ?
               ORDER BY t.data, t.id""",
            (conta_id, inicio, fim),
        )
    ]
    return {
        "conta_id": conta_id,
        "conta_nome": conta["nome"],
        "competencia": competencia,
        "fechamento_dia": conta["fechamento_dia"],
        "janela": {"inicio": inicio, "fim": fim},
        "compras": compras,
        "subtotal_cents": sum(i["valor_cents"] for i in compras),
        # ADITIVO (migration 022): consumidores antigos ignoram os dois campos.
        "pagamentos": pagamentos,
        "pagamentos_cents": sum(i["valor_cents"] for i in pagamentos),
        # Data de pagar desta competência (clamp de dia 31 incluso), None se o
        # cartão histórico não tem vencimento cadastrado.
        "vencimento": vencimento(competencia, conta["vencimento_dia"])
                      if conta["vencimento_dia"] is not None else None,
    }


@router.post("", status_code=201)
def criar(body: ContaIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    banco, nome = body.banco.strip(), body.nome.strip()
    if not banco or not nome:
        raise HTTPException(422, "Informe o banco e o nome da conta")
    _validar_ciclo(body.tipo, body.fechamento_dia, body.vencimento_dia)
    try:
        cur = db.execute(
            """INSERT INTO contas_bancarias (banco, nome, tipo, fechamento_dia, vencimento_dia)
               VALUES (?, ?, ?, ?, ?)""",
            (banco, nome, body.tipo, body.fechamento_dia, body.vencimento_dia),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Já existe uma conta '{nome}' no {banco}")
    conta_id = cur.lastrowid
    if body.saldo_inicial_cents is not None:
        db.execute(
            "INSERT INTO saldos_conta (conta_id, valor_cents, registrado_em, observacao) VALUES (?, ?, ?, ?)",
            (conta_id, body.saldo_inicial_cents, agora_iso(), "Saldo inicial"),
        )
    return {"id": conta_id}


# O SET do UPDATE é interpolado: o nome da coluna nunca pode vir de fora. A lista
# fecha isso na origem e montar_set recusa (em vez de ignorar) qualquer outra chave.
COLUNAS_EDITAVEIS = frozenset({
    "banco", "nome", "ativa", "tipo", "fechamento_dia", "vencimento_dia",
})


@router.patch("/{conta_id}")
def editar(conta_id: int, body: ContaPatch, db: sqlite3.Connection = Depends(get_db, scope="function"),
           if_match: str | None = Header(default=None, alias="If-Match")):
    conferir_versao(db, "contas_bancarias", conta_id, if_match)
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(400, "Nada para atualizar")
    for c in ("banco", "nome"):
        if c in campos:
            if campos[c] is None or not campos[c].strip():
                raise HTTPException(422, f"'{c}' não pode ficar vazio")
            campos[c] = campos[c].strip()
    if "ativa" in campos:
        if campos["ativa"] is None:
            raise HTTPException(422, "'ativa' não pode ser nulo")
        campos["ativa"] = 1 if campos["ativa"] else 0
    # A regra do ciclo é contextual — depende do tipo FINAL da linha, e o tipo
    # final pode vir deste corpo OU do que já estava gravado. Daí a leitura
    # antes de montar o UPDATE: validar só o corpo deixaria passar
    # 'fechamento_dia' numa conta que segue 'corrente', e um 'tipo: cartao'
    # sem dias obrigaria duas requisições para chegar num estado válido.
    if any(c in campos for c in ("tipo", "fechamento_dia", "vencimento_dia")):
        linha = db.execute(
            "SELECT tipo, fechamento_dia, vencimento_dia FROM contas_bancarias WHERE id = ?",
            (conta_id,),
        ).fetchone()
        if linha is None:
            raise HTTPException(404, "Conta não encontrada")
        if "tipo" in campos and campos["tipo"] is None:
            raise HTTPException(422, "'tipo' não pode ser nulo — escolha um tipo")
        tipo_final = campos.get("tipo", linha["tipo"])
        fech_final = campos.get("fechamento_dia", linha["fechamento_dia"])
        venc_final = campos.get("vencimento_dia", linha["vencimento_dia"])
        if tipo_final == "cartao":
            if fech_final is None or venc_final is None:
                raise HTTPException(
                    422, "Conta cartão exige 'fechamento_dia' e 'vencimento_dia' (1 a 31) — "
                         "sem eles a fatura do mês não tem como ser calculada"
                )
            for nome, valor in (("fechamento_dia", fech_final), ("vencimento_dia", venc_final)):
                if not 1 <= valor <= 31:
                    raise HTTPException(422, f"'{nome}' deve estar entre 1 e 31")
        else:
            # Quem manda dia explicitamente numa conta que não é cartão está
            # construindo dado contraditório: recusa. Quem só muda o tipo para
            # fora do cartão herda os dias da época de cartão — aí a saída é
            # limpar junto, e não recusar nem deixar número órfão.
            explicito = next(
                (n for n in ("fechamento_dia", "vencimento_dia") if campos.get(n) is not None), None
            )
            if explicito:
                raise HTTPException(422, "Dia de fechamento e vencimento só se aplicam a conta tipo 'cartao'")
            if fech_final is not None or venc_final is not None:
                campos["fechamento_dia"] = None
                campos["vencimento_dia"] = None
    sets, valores = montar_set(campos, COLUNAS_EDITAVEIS)
    try:
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + COLUNAS_EDITAVEIS; valores via "?"
        cur = db.execute(
            f"UPDATE contas_bancarias SET {sets}, versao = versao + 1, atualizado_em = CURRENT_TIMESTAMP WHERE id = ?",
            (*valores, conta_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Já existe uma conta com esse banco e nome")
    if cur.rowcount == 0:
        raise HTTPException(404, "Conta não encontrada")
    return {"ok": True}


@router.delete("/{conta_id}")
def excluir(conta_id: int, db: sqlite3.Connection = Depends(get_db, scope="function"),
            if_match: str | None = Header(default=None, alias="If-Match")):
    """Apaga a conta e todo o histórico dela (ON DELETE CASCADE).

    Diferente do compromisso, aqui não há nada a preservar em outra tela: as
    leituras de saldo só existem para esta conta. Para guardar o histórico sem
    ver a conta na lista, arquive (`ativa = 0`).
    """
    conferir_versao(db, "contas_bancarias", conta_id, if_match)
    try:
        cur = db.execute("DELETE FROM contas_bancarias WHERE id = ?", (conta_id,))
    except sqlite3.IntegrityError:
        # A migration 021 ligou lançamentos à conta SEM ON DELETE (e a 022 fez
        # o mesmo com as pontas das transferências): a conta desapareceria e os
        # registros continuariam dizendo que saíram — ou viajaram — dela.
        # Reatribuir (ou apagar) é decisão do dono — o app não decide por ele em
        # silêncio, e arquivar existe exatamente para isso.
        raise HTTPException(409, "Há lançamentos ou transferências vinculados a esta conta — "
                                 "desvincule-os na edição de cada um ou arquive a conta em vez de excluir")
    if cur.rowcount == 0:
        raise HTTPException(404, "Conta não encontrada")
    return {"ok": True}


# ---------- leituras de saldo ----------

def _ultimo_saldo(db: sqlite3.Connection, conta_id: int) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM saldos_conta WHERE conta_id = ? ORDER BY registrado_em DESC, id DESC LIMIT 1",
        (conta_id,),
    ).fetchone()


@router.post("/{conta_id}/saldos", status_code=201)
def atualizar_saldo(conta_id: int, body: SaldoIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    # BEGIN IMMEDIATE (SQL) pega o lock de escrita ANTES de reler o último saldo.
    # isolation_level = "IMMEDIATE" sozinho NÃO inicia transação no SELECT
    # (Python 3.14: in_transaction=False). Dois POSTs no mesmo segundo não
    # aplicam delta em cima da mesma leitura.
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM contas_bancarias WHERE id = ?", (conta_id,)).fetchone():
        raise HTTPException(404, "Conta não encontrada")
    ultimo = _ultimo_saldo(db, conta_id)
    if body.valor_cents is not None:
        novo = body.valor_cents
    else:
        if ultimo is None:
            raise HTTPException(
                400, "Esta conta ainda não tem saldo registrado — informe o valor, não a variação"
            )
        novo = ultimo["valor_cents"] + body.delta_cents
    cur = db.execute(
        "INSERT INTO saldos_conta (conta_id, valor_cents, registrado_em, observacao) VALUES (?, ?, ?, ?)",
        (conta_id, novo, agora_iso(), (body.observacao or "").strip() or None),
    )
    variacao, pct = _variacao(novo, ultimo["valor_cents"] if ultimo else None)
    return {"id": cur.lastrowid, "saldo_cents": novo,
            "variacao_cents": variacao, "variacao_pct": pct}


@router.get("/{conta_id}/saldos")
def historico(conta_id: int, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Histórico do mais recente para o mais antigo, com a variação de cada
    leitura em relação à anterior (a mais antiga fica com variação nula)."""
    if not db.execute("SELECT 1 FROM contas_bancarias WHERE id = ?", (conta_id,)).fetchone():
        raise HTTPException(404, "Conta não encontrada")
    linhas = db.execute(
        "SELECT * FROM saldos_conta WHERE conta_id = ? ORDER BY registrado_em DESC, id DESC",
        (conta_id,),
    ).fetchall()
    out = []
    for i, r in enumerate(linhas):
        anterior = linhas[i + 1]["valor_cents"] if i + 1 < len(linhas) else None
        variacao, pct = _variacao(r["valor_cents"], anterior)
        out.append({**dict(r), "variacao_cents": variacao, "variacao_pct": pct})
    return out


@router.delete("/{conta_id}/saldos/{saldo_id}")
def excluir_saldo(conta_id: int, saldo_id: int, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Remove uma leitura errada. Como tudo é derivado, apagar a mais recente
    faz o saldo atual voltar a ser a anterior — sem nada a reconciliar."""
    cur = db.execute("DELETE FROM saldos_conta WHERE id = ? AND conta_id = ?", (saldo_id, conta_id))
    if cur.rowcount == 0:
        raise HTTPException(404, "Registro de saldo não encontrado")
    return {"ok": True}
