"""A competência é `AAAA-MM` e nada além: nem `\\n` final, que o `$` de um regex deixaria passar."""

import pytest

from app.util import validar_competencia


@pytest.mark.parametrize("valor", ["2026-06\n", "2026-06\n\n", " 2026-06", "2026-6", "2026-13", "2026-00", "2026-06-01"])
def test_competencia_fora_do_formato_e_recusada(valor):
    with pytest.raises(ValueError):
        validar_competencia(valor)


def test_competencia_valida_passa():
    validar_competencia("2026-06")
    validar_competencia("2026-12")


@pytest.mark.parametrize("rota", ["/api/dashboard/", "/api/contas-fixas/lancamentos/"])
def test_as_rotas_antigas_tambem_recusam_a_quebra_de_linha_final(autenticado, rota):
    assert autenticado.get(f"{rota}2026-06%0A").status_code == 400
    assert autenticado.get(f"{rota}2026-06").status_code == 200
