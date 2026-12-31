"""Web Push (VAPID) para PWA instalada.

Bônus da Fase 4 — o lembrete principal continua vindo do calendário assinado.
Habilitado só se as chaves VAPID estiverem no ambiente:
  FINCONTROL_VAPID_PUBLIC  — chave pública (base64url), exposta ao frontend
  FINCONTROL_VAPID_PRIVATE — chave privada (base64url), nunca sai do backend
  FINCONTROL_VAPID_SUBJECT — contato, ex. mailto:voce@exemplo.com
Gere um par com:  python -m app.gerar_vapid
"""

import json
import os
import sqlite3
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import segredos
from ..db import get_db

router = APIRouter(prefix="/push", tags=["push"])

VAPID_PUBLIC = os.environ.get("FINCONTROL_VAPID_PUBLIC")
VAPID_SUBJECT = os.environ.get("FINCONTROL_VAPID_SUBJECT", "mailto:dono@fincontrol.local")


class ChavesIn(BaseModel):
    p256dh: str
    auth: str


class InscricaoIn(BaseModel):
    endpoint: str
    keys: ChavesIn


# Hosts de Web Push conhecidos. Qualquer outro endpoint (http, IP interno,
# metadata, webhook arbitrário) seria SSRF autenticado: o servidor chama
# `webpush()` contra o URL que o cliente mandou.
_HOSTS_PUSH = {
    "fcm.googleapis.com",
    "android.googleapis.com",
    "updates.push.services.mozilla.com",
    "web.push.apple.com",
}
_SUFIXOS_PUSH = (
    ".notify.windows.com",
    ".push.apple.com",
    ".fcm.googleapis.com",
)


def _endpoint_push_ok(endpoint: str) -> bool:
    try:
        u = urlparse(endpoint)
    except ValueError:
        return False
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        return False
    host = u.hostname.lower().rstrip(".")
    if host in _HOSTS_PUSH:
        return True
    return any(host.endswith(s) for s in _SUFIXOS_PUSH)


def vapid_privada() -> str | None:
    """Chave privada VAPID, lida do retrato dos segredos (nunca do ambiente no import)."""
    return segredos.atual().vapid_privada


def habilitado() -> bool:
    return bool(VAPID_PUBLIC and vapid_privada())


def enviar(db: sqlite3.Connection, titulo: str, corpo: str, url: str = "/") -> int:
    """Envia a todas as assinaturas; remove as que o navegador expirou (404/410). Retorna quantas receberam."""
    if not habilitado():
        return 0
    from pywebpush import WebPushException, webpush  # import tardio: só quando há chaves

    payload = json.dumps({"titulo": titulo, "corpo": corpo, "url": url})
    enviados = 0
    for sub in db.execute("SELECT * FROM push_subscriptions").fetchall():
        info = {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}
        try:
            webpush(
                subscription_info=info,
                data=payload,
                vapid_private_key=vapid_privada(),
                vapid_claims={"sub": VAPID_SUBJECT},
            )
            enviados += 1
        except WebPushException as e:
            status = getattr(e.response, "status_code", None)
            if status in (404, 410):
                db.execute("DELETE FROM push_subscriptions WHERE id = ?", (sub["id"],))
                # Commit imediato: senão a transação aberta pela remoção ficaria
                # de pé pelo resto do lote, que é feito de chamadas de rede.
                db.commit()
        except Exception:
            # Falha de rede/endpoint numa assinatura não pode abortar o lote.
            pass
    return enviados


@router.get("/config")
def config(db: sqlite3.Connection = Depends(get_db, scope="function")):
    from ..lembretes import HORA_PADRAO  # tardio: lembretes importa este módulo

    inscritos = db.execute("SELECT COUNT(*) n FROM push_subscriptions").fetchone()["n"]
    return {
        "habilitado": habilitado(),
        "vapid_public": VAPID_PUBLIC,
        "inscritos": inscritos,
        "hora_lembrete": HORA_PADRAO,
    }


@router.post("/subscribe", status_code=201)
def subscribe(body: InscricaoIn, db: sqlite3.Connection = Depends(get_db, scope="function")):
    if not habilitado():
        raise HTTPException(503, "Push não configurado no servidor")
    if not _endpoint_push_ok(body.endpoint):
        raise HTTPException(400, "Endpoint de push inválido")
    db.execute(
        """INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES (?, ?, ?)
           ON CONFLICT(endpoint) DO UPDATE SET p256dh = excluded.p256dh, auth = excluded.auth""",
        (body.endpoint, body.keys.p256dh, body.keys.auth),
    )
    return {"ok": True}


@router.post("/testar")
def testar(db: sqlite3.Connection = Depends(get_db, scope="function")):
    if not habilitado():
        raise HTTPException(503, "Push não configurado no servidor")
    n = enviar(db, "FinControl", "Notificação de teste ✅", "/")
    return {"enviados": n}


@router.get("/lembretes")
def previa_lembretes(db: sqlite3.Connection = Depends(get_db, scope="function")):
    """O que o job do dia notificaria — sem enviar nem marcar como enviado.

    `avisos_vencimento_ativos` tem aqui o mesmo significado que em
    `GET /api/integracao/v1/vencimentos`: o FinControl avisa de fato as contas a vencer
    (agendador e push ligados, a variável e ao menos um aparelho inscrito). O CONTEÚDO da prévia, porém, respeita só
    `FINCONTROL_AVISOS_VENCIMENTO` (mostra o que há a avisar mesmo sem push configurado), e o
    estado dessa variável sozinha vem em `variavel_avisos_vencimento_ligada`."""
    from .. import lembretes
    from ..util import competencia_de, hoje, somar_meses

    avisos = lembretes.variavel_avisos_vencimento_ligada()
    pend = lembretes.pendencias(db) if avisos else []
    msgs = lembretes._mensagens(pend)
    comp = lembretes.pendencias_compromissos(db) if avisos else []
    msgs.extend(lembretes._mensagens_compromissos(db, comp))
    # A prévia precisa cobrir TODO tipo de aviso do job — mentir por omissão
    # aqui é o usuário ver a lista vazia e às 8h chegar um push "inexistente".
    atual = competencia_de(hoje())
    msgs.extend(lembretes._mensagens_orcamentos(lembretes.orcamentos_em_alerta(db), atual))
    if hoje().day <= lembretes.DIA_LIMITE_RESUMO:
        # `gerar_ia=False`: a prévia mostra os números do mês fechado (e o insight
        # que já estiver em cache), mas não paga uma análise nova a cada clique —
        # essa chamada é do envio de verdade, uma vez por mês.
        resumo = lembretes._mensagem_resumo(db, somar_meses(atual, -1), gerar_ia=False)
        if resumo:
            msgs.append(resumo)
    return {
        "pendencias": pend,
        "notificacoes": msgs,
        "avisos_vencimento_ativos": lembretes.envia_avisos_de_vencimento(db),
        "variavel_avisos_vencimento_ligada": avisos,
    }


@router.post("/lembretes")
def rodar_lembretes(forcar: bool = False, db: sqlite3.Connection = Depends(get_db, scope="function")):
    """Roda o job de lembretes agora (o agendador faz isso uma vez por dia).

    `forcar=1` reenvia o que já saiu hoje — útil para ver a notificação chegar.
    """
    from .. import lembretes

    return lembretes.enviar_lembretes(db, forcar=forcar)
