"""Edição em lote de lançamentos vindos da busca: categoria, data e forma de
pagamento aplicados a N itens numa transação só.

fail-closed por design: se QUALQUER id do lote não existir, qualquer valor for
inválido ou qualquer versão conferida estiver vencida, NADA é aplicado — a
resposta lista os itens que falharam e o usuário corrige o lote inteiro.
"Aplicar os que der" deixaria metade da seleção numa categoria e a outra metade
na antiga, sem como desfazer; num app de finanças isso é pior que um erro.
"""

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..db import get_db
from ..util import DataISO, montar_set

router = APIRouter(prefix="/lote", tags=["lote"])

# Mesma lista fechada do schema de /busca: `fixa` e `compromisso` aparecem nos
# resultados, mas têm outra tabela e outras regras — ficam fora do lote.
TABELAS = {
    "variavel": "lancamentos_variaveis",
    "entrada": "entradas",
}

# O SET do UPDATE é interpolado, então o nome da coluna nunca pode vir de fora:
# `montar_set` só aceita estas. Lista POR TABELA — `entradas` não tem coluna
# `forma_pagamento`; se ela chegasse lá, seria falha dura em vez de SQL inválido.
COLUNAS_EDITAVEIS_POR_TABELA = {
    "lancamentos_variaveis": frozenset({"categoria_id", "data", "forma_pagamento"}),
    "entradas": frozenset({"categoria_id", "data"}),
}

# Mesmos valores do CHECK (forma_pagamento ...) das tabelas e do Literal dos
# PATCH individuais.
FORMAS = Literal["pix", "credito", "debito", "dinheiro", "boleto"]

# Teto de linhas por chamada: um lote de 5000 ids vinha com um `IN (...)` gigante
# e travaria o writes serializados do SQLite por tempo demais.
LIMITE_ITENS = 500


class ItemLote(BaseModel):
    tabela: Literal["variavel", "entrada"]
    id: int
    # Versão lida na tela (campo `versao` da listagem/busca). Opcional, com a
    # mesma semântica do If-Match dos PATCH: ausente = "escreva de qualquer
    # jeito", presente = conflito se a linha mudou desde a leitura.
    versao: int | None = None


class AlteracoesLote(BaseModel):
    # `exclude_unset` é o que distingue "não mexer" de "limpar": omitir o campo
    # preserva o valor, enviar `null` zera (igual ao VariavelPatch).
    categoria_id: int | None = None
    data: DataISO | None = None
    forma_pagamento: FORMAS | None = None


class LoteIn(BaseModel):
    itens: list[ItemLote] = Field(min_length=1, max_length=LIMITE_ITENS)
    alteracoes: AlteracoesLote


def _rotulo(item: ItemLote) -> str:
    return f"{item.tabela} #{item.id}"


def _recusar(status: int, mensagem: str, **corpo) -> JSONResponse:
    """Recusa do lote: `detail` legível (o padrão de erro das telas) mais os
    itens que falharam em campo estruturado, para quem quiser tratá-los.

    É `return`, não `raise`: o HTTPException daqui não aceita extras, e nada
    foi escrito neste ponto — o handler devolve a resposta e o commit vazio do
    get_db não grava nada."""
    return JSONResponse(status_code=status, content={"detail": mensagem, **corpo})


@router.post("")
def aplicar_lote(body: LoteIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Aplica as mesmas alterações a N lançamentos, tudo-ou-nada.

    Validação por item, com as MESMAS regras dos PATCH individuais:
      · existência da linha (404 listando os que não estão no banco);
      · versão otimista conferida por item, como o If-Match do PATCH
        (409 listando os conflitos, com a versão atual de cada um);
      · FK de categoria (422 — nos PATCH chega como IntegrityError; aqui é
        conferida antes de qualquer UPDATE para poder apontar o motivo na
        resposta, e o IntegrityError continua segurando o que escapar);
      · campos por tabela: `entradas` não tem `forma_pagamento`, então misturar
        os dois dá 422 em vez de atualizar a metade silenciosamente;
      · datas validadas no schema (DataISO), como nos PATCH.

    O commit só acontece no `get_db` no fim do pedido, e toda recusa devolve
    ANTES do primeiro UPDATE — nada fica pela metade. (Se um UPDATE do meio do
    caminho estourar IntegrityError, a exceção também pula o commit e o fechamento
    da conexão desfaz o que a primeira tabela já tinha escrito.)
    Resposta de sucesso: {"alterados": N}.
    """
    campos = body.alteracoes.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(422, "Nada para alterar — envie categoria_id, data e/ou forma_pagamento")
    if "data" in campos and campos["data"] is None:
        # `data` é NOT NULL nas duas tabelas: null aqui não é "limpar" (como o
        # null de categoria_id/forma), é payload torto.
        raise HTTPException(422, "data não pode ser nula — omita o campo para preservá-la")

    vistos = {(i.tabela, i.id) for i in body.itens}
    if len(vistos) != len(body.itens):
        raise HTTPException(422, "O mesmo lançamento apareceu mais de uma vez no lote")

    if "forma_pagamento" in campos and any(i.tabela == "entrada" for i in body.itens):
        return _recusar(
            422, "Entradas não têm forma de pagamento — remova as entradas do lote ou a forma de pagamento",
            inativeis=[_rotulo(i) for i in body.itens if i.tabela == "entrada"],
        )

    # ---- validação POR ITEM, toda antes de qualquer escrita -------------------
    faltantes: list[str] = []
    conflitos: list[dict] = []
    for tabela in TABELAS:
        do_grupo = [i for i in body.itens if i.tabela == tabela]
        if not do_grupo:
            continue
        sql_tabela = TABELAS[tabela]
        marcadores = ", ".join("?" * len(do_grupo))
        encontrados = {
            r["id"]: r["versao"]
            # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — sql_tabela vem do dicionário fechado TABELAS; os ids vão em parâmetros
            for r in db.execute(f"SELECT id, versao FROM {sql_tabela} WHERE id IN ({marcadores})",
                                [i.id for i in do_grupo])
        }
        for item in do_grupo:
            if item.id not in encontrados:
                faltantes.append(_rotulo(item))
            elif item.versao is not None and encontrados[item.id] != item.versao:
                conflitos.append({"item": _rotulo(item), "versao_lida": item.versao,
                                  "versao_atual": encontrados[item.id]})

    if faltantes:
        return _recusar(404, "Lançamento não encontrado: " + ", ".join(faltantes),
                        nao_encontrados=faltantes)
    if conflitos:
        return _recusar(409, "Item alterado em outro aparelho: "
                        + ", ".join(c["item"] for c in conflitos)
                        + ". Recarregue a busca e repita.", conflitos=conflitos)

    # Desdobramento (migration 022): o lote só toca categoria, data e forma —
    # e em FILHO isso é edição normal. No PAI desdobrado seria mexer num
    # contêiner invisível: data mudada nele não muda os filhos, e o resultado
    # é um grupo meio-editado que ninguém consegue reconciliar na tela. Recusa
    # com explicação, mantendo o fail-closed do resto do lote.
    variaveis_ids = [i.id for i in body.itens if i.tabela == "variavel"]
    if variaveis_ids:
        marcadores = ", ".join("?" * len(variaveis_ids))
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — só a lista de "?" é interpolada; os ids vão em parâmetros
        pais = [f"variavel #{r['id']}" for r in db.execute(
            f"SELECT id FROM lancamentos_variaveis WHERE desdobrado = 1 AND id IN ({marcadores})",
            variaveis_ids)]
        if pais:
            return _recusar(422, "Lançamento desdobrado não entra em lote — é contêiner das "
                              "parcelas: edite cada parcela (↳) individualmente",
                            desdobrados=pais)

    if body.alteracoes.categoria_id is not None:
        if not db.execute("SELECT 1 FROM categorias WHERE id = ?",
                          (body.alteracoes.categoria_id,)).fetchone():
            return _recusar(422, "categoria_id inexistente",
                            categoria_id=body.alteracoes.categoria_id)

    # ---- aplicação ------------------------------------------------------------
    alterados = 0
    for tabela in TABELAS:
        ids = [i.id for i in body.itens if i.tabela == tabela]
        if not ids:
            continue
        sets, valores = montar_set(campos, COLUNAS_EDITAVEIS_POR_TABELA[TABELAS[tabela]])
        marcadores = ", ".join("?" * len(ids))
        try:
            # Um único UPDATE por tabela: parcial por construção é impossível.
            # `atualizado_em` e `versao` seguem a regra dos PATCH (carimbo e
            # contador sobem em toda escrita).
            # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — colunas via montar_set + lista por tabela; TABELAS[tabela] vem do dicionário fechado; valores e ids via "?"
            cur = db.execute(
                f"UPDATE {TABELAS[tabela]} SET {sets}, atualizado_em = CURRENT_TIMESTAMP, "
                f"versao = versao + 1 WHERE id IN ({marcadores})",
                (*valores, *ids),
            )
        except sqlite3.IntegrityError:
            # Rede de segurança da FK de categoria (linha apagada entre a
            # conferência e o UPDATE). Mesma mensagem dos PATCH individuais.
            raise HTTPException(400, "categoria_id inexistente")
        alterados += cur.rowcount

    return {"alterados": alterados}
