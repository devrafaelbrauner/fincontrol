"""Próxima ocorrência de um lembrete que se repete."""
from datetime import date, timedelta

from app.util import competencia_de, somar_meses, vencimento

REPETICOES = ("nenhuma", "diaria", "semanal", "mensal", "anual")


def proxima_data(data: date, repeticao: str, dia_ancora: int | None, hoje_: date) -> date:
    """Primeira data da série que seja maior que `max(data, hoje_)`.

    Mensal e anual caem no `dia_ancora` (ou no dia de `data`, sem âncora),
    limitado ao último dia do mês.
    """
    limite = max(data, hoje_)
    if repeticao == "diaria":
        return limite + timedelta(days=1)
    if repeticao == "semanal":
        return data + timedelta(weeks=(limite - data).days // 7 + 1)
    if repeticao not in ("mensal", "anual"):
        raise ValueError(f"Repetição sem próxima data: {repeticao}")

    passo = 1 if repeticao == "mensal" else 12
    dia = dia_ancora or data.day
    competencia = competencia_de(data)
    proxima = data
    while proxima <= limite:
        competencia = somar_meses(competencia, passo)
        proxima = date.fromisoformat(vencimento(competencia, dia))
    return proxima
