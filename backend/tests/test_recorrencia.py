from datetime import date

import pytest

from app.recorrencia import proxima_data

D = date.fromisoformat


@pytest.mark.parametrize("data, repeticao, ancora, hoje_, esperado", [
    ("2026-01-05", "diaria", None, "2026-01-05", "2026-01-06"),
    ("2026-01-05", "diaria", None, "2026-01-08", "2026-01-09"),   # 3 dias de atraso
    ("2026-01-06", "diaria", None, "2026-01-05", "2026-01-07"),   # concluído antes da hora
    ("2026-01-05", "semanal", None, "2026-01-07", "2026-01-12"),  # mantém a segunda-feira
    ("2026-01-05", "semanal", None, "2026-01-12", "2026-01-19"),
    ("2026-01-31", "mensal", 31, "2026-01-31", "2026-02-28"),
    ("2026-02-28", "mensal", 31, "2026-02-28", "2026-03-31"),     # volta ao dia 31
    ("2026-12-10", "mensal", 10, "2026-12-10", "2027-01-10"),
    ("2028-02-29", "anual", 29, "2028-02-29", "2029-02-28"),
    ("2031-02-28", "anual", 29, "2031-02-28", "2032-02-29"),
])
def test_proxima_data(data, repeticao, ancora, hoje_, esperado):
    assert proxima_data(D(data), repeticao, ancora, D(hoje_)) == D(esperado)


def test_sem_repeticao_nao_tem_proxima():
    with pytest.raises(ValueError):
        proxima_data(D("2026-01-05"), "nenhuma", None, D("2026-01-05"))
