"""Motor de regras: "SE <todas as condições> ENTÃO <ações>" sobre lançamentos novos.

Uma regra é `{nome, quando: [condição...], acoes: {...}}`. As condições são
sempre um E (todas precisam casar) — um OU seria mais de uma regra, que é
exatamente o que a lista ordenada já oferece. Ações só tocam os campos
presentes: `{categoria_id}`, `{forma_pagamento}`, `{descricao}`.

Matriz campo × operador (o resto é rejeitado na API com 422 legível):

- `descricao`        → contem, igual, comeca_com      (texto)
- `data`             → igual, comeca_com              (ISO; 'comeca_com 2026-11' = novembro)
- `forma_pagamento`  → igual                           (enum fechado)
- `valor_cents`      → igual, maior_igual, menor_igual (número)

`maior_igual`/`menor_igual` fora de `valor_cents` não fazem sentido como
comparação numérica e `contem` num inteiro seria substring de dígito
("15" dentro de "1500") — tudo isso é erro de digitação, não regra.

SEGURANÇA (regra da casa): nenhuma comparação constrói RegExp ou usa `eval`.
Tudo é comparação de string/int em Python. As strings passam por
`util.normalizar_busca` (minúsculas sem acento) de propósito: é a mesma
semântica da busca do app — quem escreve 'agua' espera casar com "Água
mineral", e dois aparelhos com teclado diferente precisam casar igual.

Lista de condições vazia NUNCA casa (não é o `all([])` verdadeiro por
vacuidade — regra sem condição aplicaria a tudo, que ninguém pediu assim).
A API rejeita a criação dela; o motor se defende de todo jeito.
"""

import json
import re
import sqlite3

from .util import normalizar_busca

CAMPOS = ("descricao", "valor_cents", "data", "forma_pagamento")
OPERADORES = ("contem", "igual", "comeca_com", "maior_igual", "menor_igual")
FORMAS_PAGAMENTO = ("pix", "credito", "debito", "dinheiro", "boleto")

_OPS_TEXTO = ("contem", "igual", "comeca_com")
_OPS_NUMERO = ("igual", "maior_igual", "menor_igual")
# `data` aceita só igual/comeca_com: contem numa data ISO convida uma substring
# avulsa ('11-05') que casa com qualquer coisa — prefixo comeca_com cobre o ano
# e o mês, que é a pergunta real.
_OPS_DATA = ("igual", "comeca_com")
# 'YYYY', 'YYYY-MM' ou 'YYYY-MM-DD' — os únicos prefixos de data com sentido.
_PREFIXO_DATA = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def _texto_valido(valor) -> bool:
    return isinstance(valor, str) and valor.strip() != ""


def validar_quando(quando) -> list[dict]:
    """Confere/normaliza a lista de condições. Erro = ValueError com frase legível.

    Devolve a lista já normalizada (campo/op/valor conferidos e coeridos), pronta
    para virar JSON no banco — o motor então só lê o que a própria validação escreveu.
    """
    if not isinstance(quando, list):
        raise ValueError("'quando' deve ser uma lista de condições")
    if not quando:
        raise ValueError("regra precisa de pelo menos uma condição (lista vazia nunca aplicaria)")
    saida = []
    for i, cond in enumerate(quando, start=1):
        if not isinstance(cond, dict):
            raise ValueError(f"condição {i} deve ser um objeto com campo, op e valor")
        falta = {"campo", "op", "valor"} - set(cond)
        if falta:
            raise ValueError(f"condição {i} sem os campos: {', '.join(sorted(falta))}")
        campo, op, valor = cond["campo"], cond["op"], cond["valor"]
        if campo not in CAMPOS:
            raise ValueError(f"condição {i}: campo '{campo}' inválido (use: {', '.join(CAMPOS)})")
        if op not in OPERADORES:
            raise ValueError(f"condição {i}: operador '{op}' inválido (use: {', '.join(OPERADORES)})")
        if campo == "valor_cents":
            if op not in _OPS_NUMERO:
                raise ValueError(f"condição {i}: em valor_cents só valem {', '.join(_OPS_NUMERO)}")
            # bool é subclasse de int em Python; True como valor de gasto é engano.
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise ValueError(f"condição {i}: valor de valor_cents deve ser um inteiro ≥ 0 (em centavos)")
        elif campo == "data":
            if op not in _OPS_DATA:
                raise ValueError(f"condição {i}: em data só valem {', '.join(_OPS_DATA)}")
            if not _texto_valido(valor) or not _PREFIXO_DATA.match(valor):
                raise ValueError(f"condição {i}: valor de data deve ser AAAA, AAAA-MM ou AAAA-MM-DD")
        elif campo == "forma_pagamento":
            if op not in _OPS_TEXTO:
                raise ValueError(f"condição {i}: em forma_pagamento só valem {', '.join(_OPS_TEXTO)}")
            if valor not in FORMAS_PAGAMENTO:
                raise ValueError(f"condição {i}: forma_pagamento deve ser uma de {', '.join(FORMAS_PAGAMENTO)}")
        else:  # descricao
            if op not in _OPS_TEXTO:
                raise ValueError(f"condição {i}: em descricao só valem {', '.join(_OPS_TEXTO)}")
            if not _texto_valido(valor):
                raise ValueError(f"condição {i}: valor da condição em descricao não pode ser vazio")
        saida.append({"campo": campo, "op": op, "valor": valor})
    return saida


def validar_acoes(acoes, db: sqlite3.Connection) -> dict:
    """Confere/normaliza o objeto de ações contra o banco (categoria precisa existir)."""
    if not isinstance(acoes, dict):
        raise ValueError("'acoes' deve ser um objeto")
    validas = {"categoria_id", "forma_pagamento", "descricao"}
    sobras = set(acoes) - validas
    if sobras:
        raise ValueError(f"acoes com campos desconhecidos: {', '.join(sorted(sobras))} (use: {', '.join(sorted(validas))})")
    if not acoes:
        raise ValueError("regra precisa de pelo menos uma ação")
    saida: dict = {}
    if "categoria_id" in acoes:
        cat = acoes["categoria_id"]
        if isinstance(cat, bool) or not isinstance(cat, int):
            raise ValueError("acao categoria_id deve ser um inteiro")
        # Leitura simples: categoria inexistente viria INSERT com FK quebrada depois.
        if not db.execute("SELECT 1 FROM categorias WHERE id = ?", (cat,)).fetchone():
            raise ValueError(f"categoria_id {cat} não existe")
        saida["categoria_id"] = cat
    if "forma_pagamento" in acoes:
        fp = acoes["forma_pagamento"]
        if fp not in FORMAS_PAGAMENTO:
            raise ValueError(f"acao forma_pagamento deve ser uma de {', '.join(FORMAS_PAGAMENTO)}")
        saida["forma_pagamento"] = fp
    if "descricao" in acoes:
        if not _texto_valido(acoes["descricao"]):
            raise ValueError("acao descricao não pode ser vazia")
        saida["descricao"] = acoes["descricao"]
    return saida


def _casa_condicao(candidato: dict, cond: dict) -> bool:
    campo, op, valor = cond.get("campo"), cond.get("op"), cond.get("valor")
    if not isinstance(campo, str) or campo not in CAMPOS or valor is None:
        return False
    if campo not in candidato:
        return False
    alvo = candidato[campo]
    if alvo is None:
        # Campo ausente no lançamento nunca casa uma condição sobre ele: regra
        # "forma é crédito" não pode valer para um lançamento sem forma.
        return False
    if campo == "valor_cents":
        if isinstance(valor, bool) or not isinstance(valor, int) or not isinstance(alvo, int):
            return False
        if op == "igual":
            return alvo == valor
        if op == "maior_igual":
            return alvo >= valor
        if op == "menor_igual":
            return alvo <= valor
        return False
    alvo_t, valor_t = str(alvo), str(valor)
    if campo in ("descricao", "forma_pagamento"):
        # normalizar_busca só devolve None para entrada None; aqui é sempre texto.
        alvo_t = normalizar_busca(alvo_t) or ""
        valor_t = normalizar_busca(valor_t) or ""
    if op == "igual":
        return alvo_t == valor_t
    if op == "contem":
        return valor_t in alvo_t
    if op == "comeca_com":
        return alvo_t.startswith(valor_t)
    return False


def aplicar_regras(db: sqlite3.Connection, candidato: dict) -> tuple[dict, list[int]]:
    """Percorre as regras ativas por (ordem, id) e aplica as que casam.

    Retorna `(candidato atualizado, ids das regras aplicadas)`. Não escreve em
    lugar nenhum: só lê `regras` (e nada além disso) e devolve um dicionário
    novo. Duas regras sobre o mesmo campo: a última que casar vence — é o que
    "reordenar" significa na UI.

    Linha com JSON quebrado ou fora do formato é ignorada em silêncio (regra
    criada antes da validação, ou banco mexido à mão): lançamento novo não pode
    dar 500 por causa disso.
    """
    saida = dict(candidato)
    aplicadas: list[int] = []
    for r in db.execute("SELECT id, quando, acoes FROM regras WHERE ativa = 1 ORDER BY ordem, id"):
        try:
            condicoes = json.loads(r["quando"])
            acoes = json.loads(r["acoes"])
        except (TypeError, ValueError):
            continue
        if not isinstance(condicoes, list) or not condicoes or not isinstance(acoes, dict):
            continue
        if not all(isinstance(c, dict) and _casa_condicao(saida, c) for c in condicoes):
            continue
        for campo in ("categoria_id", "forma_pagamento", "descricao"):
            if campo in acoes:
                saida[campo] = acoes[campo]
        aplicadas.append(r["id"])
    return saida, aplicadas
