"""GET /api/vencimentos: o que está para vencer (ver `app/vencimentos.py`)."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from ..db import get_db
from ..util import hoje
from ..vencimentos import proximos

router = APIRouter(prefix="/vencimentos", tags=["vencimentos"])


@router.get("")
def listar(dias: int = Query(default=7, ge=0, le=31),
           db: sqlite3.Connection = Depends(get_db, scope="function")):
    return proximos(db, hoje(), dias)
