"""Integração com o Jarvis: duas rotas, uma credencial restrita.

`GET /api/integracao/v1/vencimentos` lê o que está para vencer (escopo `leitura`) e
`POST /api/integracao/v1/pagamentos` marca uma conta como paga (escopo `pagar`). Só isso:
nada aqui desfaz pagamento, edita, apaga, exporta ou lê configuração, e nenhuma rota emite
credencial (o token nasce pela linha de comando: `app/token_integracao.py`).

O isolamento é a garantia de escopo. Este router fica FORA do laço com `require_auth` do
`main.py` e usa só `require_token_integracao`: o token `fcint_` não vale em nenhuma rota do
dono, e o JWT do dono não vale aqui. Também não é montado no modo desktop/Android embutido.

Pagar é o que mais machuca se errar, então cada pedido é conferido três vezes DENTRO da
mesma transação de escrita (`BEGIN IMMEDIATE`): a chave de idempotência (repetir o pedido
devolve a resposta guardada e não escreve de novo), o valor que o dono viu (valor que mudou
é 409, nada é pago) e o estado da conta (já paga não é paga de novo, qualquer que seja a
chave). A chave e o pagamento entram juntos ou não entram: nenhum `commit()` no handler.
"""

import hashlib
import hmac
import json
import re
import sqlite3
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt

from ..auth import limiter
from ..db import get_db
from ..lembretes import envia_avisos_de_vencimento
from ..token_integracao import hash_token
from ..util import competencia_de, hoje, somar_meses, validar_competencia, vencimento
from ..vencimentos import dia_da_criacao, competencia_listada, proximos_detalhados

router = APIRouter(prefix="/integracao/v1", tags=["integracao"])

_RE_TOKEN = re.compile(r"^fcint_[A-Za-z0-9_-]{43}$")
_RE_CHAVE = re.compile(r"^[A-Za-z0-9_.:-]{8,128}$")
_ROTA_PAGAMENTOS = "POST /integracao/v1/pagamentos"
_ID_MAX = 2**63 - 1  # acima disso o sqlite3 levanta OverflowError (500); aqui vira 422


def _competencia_valida(valor: str) -> str:
    validar_competencia(valor)
    return valor


Competencia = Annotated[str, AfterValidator(_competencia_valida)]


class PagamentoFixaIn(BaseModel):
    """O corpo é só o que identifica a conta e o valor que o dono viu: sem valor livre nem data."""

    model_config = ConfigDict(extra="forbid")

    tipo: Literal["fixa"]
    conta_fixa_id: StrictInt = Field(gt=0, le=_ID_MAX)
    competencia: Competencia
    valor_esperado_cents: StrictInt = Field(ge=0)


class PagamentoCompromissoIn(BaseModel):
    """Idem: o valor que viaja é o que o dono viu faltar, nunca um valor a registrar."""

    model_config = ConfigDict(extra="forbid")

    tipo: Literal["compromisso"]
    compromisso_id: StrictInt = Field(gt=0, le=_ID_MAX)
    valor_esperado_cents: StrictInt = Field(gt=0)


PagamentoIntegracaoIn = Annotated[PagamentoFixaIn | PagamentoCompromissoIn, Field(discriminator="tipo")]


def require_token_integracao(escopo: str):
    """Dependência que exige `Authorization: Bearer fcint_...` válido, não revogado e com o escopo.

    Confirma (`commit`) a atualização de `ultimo_uso_em` antes de o handler rodar, para o
    `BEGIN IMMEDIATE` do pagamento nunca encontrar uma transação já aberta. A resposta de erro
    não repete o que o cliente mandou."""

    def dependencia(
        authorization: str | None = Header(default=None),
        db: sqlite3.Connection = Depends(get_db, scope="function"),
    ) -> int:
        esquema, _, token = (authorization or "").partition(" ")
        if esquema.lower() != "bearer" or not _RE_TOKEN.match(token):
            raise HTTPException(401, "Não autenticado", headers={"WWW-Authenticate": "Bearer"})
        # Compara com todos, em tempo constante, sem parar no primeiro que casa.
        procurado = hash_token(token)
        achado = None
        for linha in db.execute("SELECT id, hash_sha256, escopos, revogado_em FROM tokens_integracao"):
            if hmac.compare_digest(linha["hash_sha256"], procurado):
                achado = linha
        if achado is None or achado["revogado_em"]:
            raise HTTPException(401, "Token inválido ou revogado", headers={"WWW-Authenticate": "Bearer"})
        if escopo not in achado["escopos"].split(","):
            raise HTTPException(403, "Escopo insuficiente")
        db.execute("UPDATE tokens_integracao SET ultimo_uso_em = CURRENT_TIMESTAMP WHERE id = ?", (achado["id"],))
        db.commit()
        return achado["id"]

    return dependencia


def _erro(status: int, codigo: str, detalhe: str, **extra) -> JSONResponse:
    return JSONResponse({"detail": detalhe, "codigo": codigo, **extra}, status_code=status)


@router.get("/vencimentos")
@limiter.limit("120/minute")
def vencimentos(
    request: Request,
    dias: int = Query(default=30, ge=0, le=31),
    atraso_dias: int = Query(default=30, ge=0, le=60),
    _token_id: int = Depends(require_token_integracao("leitura")),
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    hoje_ = hoje()
    r = proximos_detalhados(db, hoje_, dias, atraso_dias)
    return {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hoje": hoje_.isoformat(),
        "falta_pagar_mes_cents": r["falta_pagar_mes_cents"],
        "avisos_vencimento_ativos": envia_avisos_de_vencimento(db),
        "itens": r["itens"],
    }


def _impressao(body: PagamentoFixaIn | PagamentoCompromissoIn) -> str:
    canonico = json.dumps({"rota": _ROTA_PAGAMENTOS, "corpo": body.model_dump()}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _pagar_fixa(db: sqlite3.Connection, body: PagamentoFixaIn, hoje_) -> tuple[str, JSONResponse | None]:
    """(resultado, None) se a conta ficou paga ou já estava; (_, resposta) se uma regra recusou."""
    atual = competencia_de(hoje_)
    if not somar_meses(atual, -1) <= body.competencia <= somar_meses(atual, 2):
        return "", _erro(422, "competencia_fora_da_janela", "Competência fora da janela de vencimentos")
    conta = db.execute(
        "SELECT valor_estimado_cents, dia_vencimento, criado_em FROM contas_fixas WHERE id = ? AND ativa = 1",
        (body.conta_fixa_id,),
    ).fetchone()
    if not conta:
        return "", _erro(404, "item_inexistente", "Item não encontrado")
    lancamento = db.execute(
        "SELECT id, valor_cents, data_pagamento FROM lancamentos_fixos WHERE conta_fixa_id = ? AND competencia = ?",
        (body.conta_fixa_id, body.competencia),
    ).fetchone()
    if lancamento and lancamento["data_pagamento"]:
        return "ja_paga", None  # já paga: não importa que valor o dono tinha visto
    # Só se paga o que a leitura lista: mês anterior sem lançamento, ou com vencimento anterior à criação da conta, não.
    venc = date.fromisoformat(vencimento(body.competencia, conta["dia_vencimento"]))
    if not competencia_listada(
        body.competencia, atual, venc, dia_da_criacao(conta["criado_em"]), lancamento is not None
    ):
        return "", _erro(404, "item_inexistente", "Item não encontrado")
    # O valor atual é o que o GET mostra: o do lançamento, se existe; senão o estimado da conta.
    valor_atual = lancamento["valor_cents"] if lancamento else conta["valor_estimado_cents"]
    if valor_atual != body.valor_esperado_cents:
        return "", _erro(
            409, "valor_mudou", "O valor mudou desde que você viu. Nada foi pago.", falta_atual_cents=valor_atual
        )
    if lancamento is None:
        # Só o lançamento DESTA conta: `gerar_lancamentos_fixos` materializaria a competência
        # de todas e congelaria o valor estimado delas num mês que ainda pode mudar.
        db.execute(
            """INSERT OR IGNORE INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents)
               SELECT id, ?, valor_estimado_cents FROM contas_fixas WHERE id = ? AND ativa = 1""",
            (body.competencia, body.conta_fixa_id),
        )
    cur = db.execute(
        """UPDATE lancamentos_fixos
           SET data_pagamento = ?, atualizado_em = CURRENT_TIMESTAMP, versao = versao + 1
           WHERE conta_fixa_id = ? AND competencia = ? AND data_pagamento IS NULL""",
        (hoje_.isoformat(), body.conta_fixa_id, body.competencia),
    )
    return ("pago" if cur.rowcount == 1 else "ja_paga"), None


def _pagar_compromisso(
    db: sqlite3.Connection, body: PagamentoCompromissoIn, hoje_
) -> tuple[dict | None, JSONResponse | None]:
    """(resposta, None) se pagou ou já estava quitado; (None, resposta) se uma regra recusou.

    Paga exatamente o que falta (`valor_total - soma dos pagamentos`), conferido contra o que o dono
    viu. O lançamento é o mesmo que `POST /compromissos/{id}/pagamentos` cria com os padrões do
    compromisso (descrição, categoria e forma dele; data de hoje), para o dono desfazê-lo no app
    como qualquer outro. Arquivado (`ativo = 0`, o jeito de cancelar) é como se não existisse. Um
    compromisso "parcelado" é o que já recebeu pagamentos: o que falta é o que resta, e só isso."""
    c = db.execute(
        "SELECT nome, categoria_id, valor_total_cents, forma_pagamento FROM compromissos WHERE id = ? AND ativo = 1",
        (body.compromisso_id,),
    ).fetchone()
    if not c:
        return None, _erro(404, "item_inexistente", "Item não encontrado")
    if c["valor_total_cents"] is None:
        return None, _erro(422, "sem_valor_total", "O compromisso não tem valor total. Defina no FinControl.")
    pago = db.execute(
        "SELECT COALESCE(SUM(valor_cents), 0) FROM lancamentos_variaveis WHERE compromisso_id = ?",
        (body.compromisso_id,),
    ).fetchone()[0]
    falta = c["valor_total_cents"] - pago
    if falta <= 0:  # quitado, ou pago a mais (o app aceita): nada a pagar, qualquer que seja o valor visto
        return {"resultado": "ja_quitado", "lancamento_id": None}, None
    if falta != body.valor_esperado_cents:
        return None, _erro(
            409, "valor_mudou", "O valor mudou desde que você viu. Nada foi pago.", falta_atual_cents=falta
        )
    try:
        cur = db.execute(
            """INSERT INTO lancamentos_variaveis
               (descricao, categoria_id, valor_cents, data, forma_pagamento, anexo_id, compromisso_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (c["nome"], c["categoria_id"], falta, hoje_.isoformat(), c["forma_pagamento"], None, body.compromisso_id),
        )
    except sqlite3.IntegrityError:
        # Categoria que não existe mais: o app também falharia. Recusa sem escrever.
        return None, _erro(422, "categoria_inexistente", "A categoria do compromisso não existe mais.")
    return {"resultado": "pago", "lancamento_id": cur.lastrowid}, None


@router.post("/pagamentos")
@limiter.limit("120/minute")
def pagar(
    request: Request,
    body: PagamentoIntegracaoIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    token_id: int = Depends(require_token_integracao("pagar")),
    db: sqlite3.Connection = Depends(get_db, scope="function"),
):
    if idempotency_key is None or not _RE_CHAVE.match(idempotency_key):
        return _erro(400, "chave_invalida", "Idempotency-Key ausente ou inválida (8 a 128 caracteres)")
    hoje_ = hoje()  # lido uma vez: o dia do pagamento e a janela da competência vêm da mesma leitura
    impressao = _impressao(body)

    # A transação de escrita abre ANTES de olhar a chave: dois pedidos simultâneos se
    # serializam aqui, e o segundo já encontra a chave e a conta como o primeiro as deixou.
    db.execute("BEGIN IMMEDIATE")
    anterior = db.execute(
        "SELECT token_id, impressao, status_http, resposta_json FROM integracao_operacoes WHERE chave = ?",
        (idempotency_key,),
    ).fetchone()
    if anterior:
        if anterior["token_id"] != token_id or anterior["impressao"] != impressao:
            return _erro(422, "chave_reutilizada", "Idempotency-Key já usada com outro pedido")
        return JSONResponse(
            json.loads(anterior["resposta_json"]),
            status_code=anterior["status_http"],
            headers={"Idempotency-Replayed": "true"},
        )

    if isinstance(body, PagamentoCompromissoIn):
        resposta, recusa = _pagar_compromisso(db, body, hoje_)
    else:
        resultado, recusa = _pagar_fixa(db, body, hoje_)
        resposta = {"resultado": resultado}
    if recusa is not None:
        return recusa  # erro de regra não grava a chave: corrigido o estado, a mesma chave funciona
    db.execute(
        """INSERT INTO integracao_operacoes (chave, token_id, impressao, rota, status_http, resposta_json)
           VALUES (?, ?, ?, ?, 200, ?)""",
        (idempotency_key, token_id, impressao, _ROTA_PAGAMENTOS, json.dumps(resposta, sort_keys=True)),
    )
    return resposta
