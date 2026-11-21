"""Motor `aplicar_regras` + validadores de formato (`validar_quando`/`validar_acoes`).

Aqui o banco só serve de palco: as regras entram por INSERT direto, sem passar
pela API (que tem teste próprio em test_regras_api). O que se protege é a
semântica do casamento — AND, ordem, último vence, normalização e defesas
contra linha quebrada.
"""

import json

import pytest

from app.db import connect
from app.regras import aplicar_regras, validar_acoes, validar_quando

from .conftest import limpar_movimento


@pytest.fixture(autouse=True)
def _motor_zerado():
    """Regra não pode vazar de um teste para o seguinte nem para outros arquivos."""
    conn = connect()
    limpar_movimento(conn)
    conn.close()
    yield
    conn = connect()
    conn.execute("DELETE FROM regras")
    conn.commit()
    conn.close()


@pytest.fixture
def db():
    conn = connect()
    yield conn
    conn.close()


def cat(db, nome="Mercado engine", tipo="variavel") -> int:
    row = db.execute("SELECT id FROM categorias WHERE nome = ? AND tipo = ?", (nome, tipo)).fetchone()
    if row:
        return row["id"]
    cur = db.execute("INSERT INTO categorias (nome, tipo) VALUES (?, ?)", (nome, tipo))
    db.commit()
    return cur.lastrowid


def regra(db, quando, acoes, ordem=0, ativa=1, nome="regra") -> int:
    """Insere direto (aceita JSON quebrado de propósito — é o que se testa)."""
    quando_txt = quando if isinstance(quando, str) else json.dumps(quando)
    acoes_txt = acoes if isinstance(acoes, str) else json.dumps(acoes)
    cur = db.execute(
        "INSERT INTO regras (nome, ativa, ordem, quando, acoes) VALUES (?, ?, ?, ?, ?)",
        (nome, ativa, ordem, quando_txt, acoes_txt),
    )
    db.commit()
    return cur.lastrowid


def candidato(**mudancas) -> dict:
    base = {
        "descricao": "Compra no mercado",
        "categoria_id": None,
        "valor_cents": 12_000,
        "data": "2026-11-20",
        "forma_pagamento": "credito",
    }
    base.update(mudancas)
    return base


# ---------- casamento por operador ----------

def test_contem_e_caixa_e_acento_nao_importam(db):
    regra(db, [{"campo": "descricao", "op": "contem", "valor": "agua"}],
          {"categoria_id": cat(db, "Água engine")})
    saida, aplicadas = aplicar_regras(db, candidato(descricao="ÁGUA MINERAL 6L"))
    assert aplicadas and saida["descricao"] == "ÁGUA MINERAL 6L"  # ação não tocava descricao

    # Descrição sem a palavra não casa:
    _, nada = aplicar_regras(db, candidato(descricao="Uber"))
    assert nada == []


def test_igual_e_comeca_com(db):
    regra(db, [{"campo": "descricao", "op": "igual", "valor": "Uber"}], {"descricao": "X"})
    _, aplicadas = aplicar_regras(db, candidato(descricao="  uber  "))
    assert aplicadas == []  # igual é igualdade, não tolera sobra
    _, aplicadas = aplicar_regras(db, candidato(descricao="uber"))
    assert len(aplicadas) == 1

    regra(db, [{"campo": "data", "op": "comeca_com", "valor": "2026-11"}], {"forma_pagamento": "pix"})
    saida, aplicadas = aplicar_regras(db, candidato())
    assert len(aplicadas) == 1 and saida["forma_pagamento"] == "pix"
    _, nada = aplicar_regras(db, candidato(data="2026-12-01"))
    assert nada == []


def test_comparacoes_numericas_em_valor_cents(db):
    regra(db, [{"campo": "valor_cents", "op": "maior_igual", "valor": 10_000}], {"descricao": "caro"})
    regra(db, [{"campo": "valor_cents", "op": "menor_igual", "valor": 10_000}], {"descricao": "barato"})
    regra(db, [{"campo": "valor_cents", "op": "igual", "valor": 700}], {"descricao": "exato"})

    saida, _ = aplicar_regras(db, candidato(valor_cents=12_000))
    assert saida["descricao"] == "caro"
    saida, _ = aplicar_regras(db, candidato(valor_cents=9_999))
    assert saida["descricao"] == "barato"  # menor_igual casa, maior_igual não
    saida, _ = aplicar_regras(db, candidato(valor_cents=10_000))
    assert saida["descricao"] == "barato"  # as duas casam; a de maior ordem... são ordem 0, vence a última por id
    saida, _ = aplicar_regras(db, candidato(valor_cents=700))
    assert saida["descricao"] == "exato"  # casa menor_igual e igual; a última (id maior) vence


def test_forma_pagamento_somente_quando_existe(db):
    regra(db, [{"campo": "forma_pagamento", "op": "igual", "valor": "pix"}], {"descricao": "no pix"})
    _, aplicadas = aplicar_regras(db, candidato(forma_pagamento="pix"))
    assert len(aplicadas) == 1
    # Lançamento sem forma não pode casar "é pix".
    _, aplicadas = aplicar_regras(db, candidato(forma_pagamento=None))
    assert aplicadas == []


# ---------- AND, ordem, ativa ----------

def test_condicoes_sao_um_e(db):
    c = [{"campo": "descricao", "op": "contem", "valor": "mercado"},
         {"campo": "valor_cents", "op": "maior_igual", "valor": 20_000}]
    regra(db, c, {"descricao": "gigante"})
    _, aplicadas = aplicar_regras(db, candidato())  # valor 12.000 < 20.000
    assert aplicadas == []
    _, aplicadas = aplicar_regras(db, candidato(valor_cents=25_000))
    assert len(aplicadas) == 1


def test_lista_vazia_de_condicoes_nunca_aplica(db):
    """Não é o `all([])` de cabeça para baixo: regra sem condição não roda."""
    regra(db, [], {"descricao": "de tudo"})
    _, aplicadas = aplicar_regras(db, candidato())
    assert aplicadas == []


def test_regra_inativa_e_ignorada(db):
    regra(db, [{"campo": "descricao", "op": "contem", "valor": "mercado"}],
          {"descricao": "liga"}, ativa=0)
    _, aplicadas = aplicar_regras(db, candidato())
    assert aplicadas == []


def test_ordem_define_quem_vence_nas_duas_leituras(db):
    # ordem vence id; empate na ordem, maior id é o último (e o último vence).
    # A condição é em valor_cents (campo que nenhuma ação toca) para as três
    # regras casarem sempre — senão a primeira reescreveria a descricao e as
    # seguintes dariam de cara com outro lançamento. Que É o comportamento
    # cascade, testado à parte em test_cascade_...
    regra(db, [{"campo": "valor_cents", "op": "maior_igual", "valor": 0}],
          {"descricao": "primeira"}, ordem=5)
    regra(db, [{"campo": "valor_cents", "op": "maior_igual", "valor": 0}],
          {"descricao": "segunda"}, ordem=1)
    saida, aplicadas = aplicar_regras(db, candidato())
    assert saida["descricao"] == "primeira"  # ordem 5 roda depois da ordem 1
    assert len(aplicadas) == 2

    regra(db, [{"campo": "valor_cents", "op": "maior_igual", "valor": 0}],
          {"descricao": "terceira"}, ordem=5)  # mesma ordem da "primeira", id maior → última
    saida, _ = aplicar_regras(db, candidato())
    assert saida["descricao"] == "terceira"


def test_cascade_a_primeria_regra_muda_o_que_a_segunda_ve(db):
    a = regra(db, [{"campo": "descricao", "op": "contem", "valor": "uber"}],
              {"descricao": "TRANSPORTE UBER"}, ordem=0)
    b = regra(db, [{"campo": "descricao", "op": "contem", "valor": "transporte"}],
              {"categoria_id": cat(db, "Transporte engine")}, ordem=1)
    saida, aplicadas = aplicar_regras(db, candidato(descricao="Uber blast"))
    assert aplicadas == [a, b]
    assert saida["categoria_id"] is not None


def test_acoes_so_tocam_campos_presentes(db):
    g = cat(db, "Presente engine")
    regra(db, [{"campo": "descricao", "op": "contem", "valor": "mercado"}], {"categoria_id": g})
    antes = candidato()
    saida, _ = aplicar_regras(db, antes)
    assert saida["categoria_id"] == g
    assert saida["descricao"] == antes["descricao"]
    assert saida["valor_cents"] == antes["valor_cents"]
    assert saida["data"] == antes["data"]
    assert saida["forma_pagamento"] == antes["forma_pagamento"]


# ---------- defesas ----------

def test_linha_quebrada_e_ignorada_sem_estourar(db):
    regra(db, "isto não é json", {"descricao": "x"})
    regra(db, [{"campo": "descricao", "op": "contem", "valor": "mercado"}], "nem as ações")
    regra(db, {"tambem": "não é lista"}, {"descricao": "x"})
    saida, aplicadas = aplicar_regras(db, candidato(descricao="mercado"))
    assert aplicadas == [] and saida["descricao"] == "mercado"


def test_campos_desconhecidos_no_candidato_nao_casam(db):
    regra(db, [{"campo": "valor_cents", "op": "igual", "valor": 5}], {"descricao": "x"})
    _, aplicadas = aplicar_regras(db, {"descricao": "so descricao"})
    assert aplicadas == []


def test_motor_nao_escreve_nada(db):
    regra(db, [{"campo": "descricao", "op": "contem", "valor": "mercado"}],
          {"categoria_id": cat(db, "Efeito engine")})
    antes = db.execute("SELECT COUNT(*) c FROM regras").fetchone()["c"]
    aplicar_regras(db, candidato())
    assert db.execute("SELECT COUNT(*) c FROM regras").fetchone()["c"] == antes
    # Retorna cópia: o dicionário de quem chamou não é mutado.
    original = candidato()
    aplicar_regras(db, original)
    assert original["categoria_id"] is None


# ---------- validadores ----------

def test_validar_quando_rejeita_combinacoes_invalidas():
    casos = [
        [],                                                              # vazia
        [{"campo": "outro", "op": "igual", "valor": "x"}],               # campo desconhecido
        [{"campo": "descricao", "op": "contem_x", "valor": "x"}],        # operador desconhecido
        [{"campo": "descricao", "op": "maior_igual", "valor": 3}],       # numérico em texto
        [{"campo": "data", "op": "maior_igual", "valor": "2026-01-01"}], # idem em data
        [{"campo": "valor_cents", "op": "contem", "valor": "500"}],      # substring de inteiro
        [{"campo": "valor_cents", "op": "igual", "valor": "500"}],       # valor não inteiro
        [{"campo": "valor_cents", "op": "igual", "valor": -1}],          # centavos negativos
        [{"campo": "valor_cents", "op": "igual", "valor": True}],        # bool não é centavo
        [{"campo": "data", "op": "igual", "valor": "20/01/2026"}],       # fora de ISO
        [{"campo": "data", "op": "comeca_com", "valor": "2026/1"}],      # separador errado
        [{"campo": "forma_pagamento", "op": "igual", "valor": "cheque"}],  # enum fechado
        [{"campo": "descricao", "op": "contem", "valor": "  "}],         # texto vazio
        [{"campo": "descricao", "op": "contem"}],                        # sem valor
        "não é lista",
    ]
    for quando in casos:
        with pytest.raises(ValueError):
            validar_quando(quando)


def test_validar_quando_aceita_o_que_deve():
    q = [{"campo": "data", "op": "comeca_com", "valor": "2026"},
         {"campo": "valor_cents", "op": "maior_igual", "valor": 0}]
    assert validar_quando(q) == q


def test_validar_acoes(db):
    g = cat(db, "Acao engine")
    with pytest.raises(ValueError):
        validar_acoes({}, db)                    # sem ação
    with pytest.raises(ValueError):
        validar_acoes({"categoria_id": 999999}, db)  # categoria inexistente
    with pytest.raises(ValueError):
        validar_acoes({"extras": 1}, db)         # campo desconhecido
    with pytest.raises(ValueError):
        validar_acoes({"forma_pagamento": "cheque"}, db)
    with pytest.raises(ValueError):
        validar_acoes({"descricao": "   "}, db)
    with pytest.raises(ValueError):
        validar_acoes({"categoria_id": "7"}, db)  # id como texto
    assert validar_acoes({"categoria_id": g, "forma_pagamento": "pix"}, db) == {
        "categoria_id": g, "forma_pagamento": "pix"
    }
