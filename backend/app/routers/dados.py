"""Backup em zip: exportar os dados e importar em duas etapas (analisar, depois aplicar).

Toda rota exige login (`require_auth`, no `include_router` do main) e passa pelo `DesktopGuard`
nos modos desktop e Android, como o resto da API. A lógica está em `app/backup_zip.py`.

O zip entra como CORPO CRU (não multipart): o multipart é parseado e derramado para o disco antes
das dependências de auth, o que deixaria um anônimo gastar disco. Com corpo cru, o `require_auth`
barra antes de a rota ler um byte.
"""

import shutil

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from .. import backup_zip
from ..auth import limiter

router = APIRouter(prefix="/dados", tags=["dados"])


class AplicarIn(BaseModel):
    importacao_id: str


def _http(e: backup_zip.ErroBackup) -> HTTPException:
    return HTTPException(e.status, e.mensagem)


@router.post("/exportar")
@limiter.limit("6/minute")
def exportar(request: Request):
    """Gera o zip (banco consistente + anexos + manifest) e o devolve como download."""
    try:
        pasta, nome, _ = backup_zip.exportar()
    except backup_zip.ErroBackup as e:
        raise _http(e) from e
    return FileResponse(
        pasta / nome,
        media_type="application/zip",
        filename=nome,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, pasta, ignore_errors=True),
    )


async def _receber_corpo(request: Request, destino) -> None:
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > backup_zip.TAMANHO_MAXIMO_ZIP:
        raise backup_zip.ErroBackup("O zip excede o tamanho máximo permitido", 413)
    total = 0
    with open(destino, "wb") as f:
        async for pedaco in request.stream():
            total += len(pedaco)
            if total > backup_zip.TAMANHO_MAXIMO_ZIP:
                raise backup_zip.ErroBackup("O zip excede o tamanho máximo permitido", 413)
            await run_in_threadpool(f.write, pedaco)
    if total == 0:
        raise backup_zip.ErroBackup("Nenhum arquivo enviado")


@router.post("/importar/analisar")
@limiter.limit("6/minute")
async def analisar(request: Request):
    """Etapa 1 (dry-run): valida o zip num staging e devolve o relatório origem × destino.
    Não toca nos dados do app. O corpo é o zip, sem multipart."""
    try:
        with backup_zip.exclusivo():
            importacao_id, destino = backup_zip.preparar_importacao()
            try:
                await _receber_corpo(request, destino)
                return await run_in_threadpool(backup_zip.analisar, importacao_id)
            except BaseException:
                backup_zip.descartar(importacao_id)
                raise
    except backup_zip.ErroBackup as e:
        raise _http(e) from e


@router.post("/importar/aplicar")
@limiter.limit("3/minute")
def aplicar(request: Request, corpo: AplicarIn):
    """Etapa 2: cópia de segurança e troca atômica do banco e dos anexos pela análise `importacao_id`."""
    try:
        with backup_zip.exclusivo():
            return backup_zip.aplicar(corpo.importacao_id)
    except backup_zip.ErroBackup as e:
        raise _http(e) from e
