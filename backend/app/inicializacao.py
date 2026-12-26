"""Fronteira explícita de boot: validar, retratar os segredos, migrar, avisar.

Importar `app.main` não tem efeito colateral (não cria diretório nem banco, não migra,
não valida o ambiente, não lê segredo). Tudo isso acontece em `inicializar()`, chamada:

- pelo `lifespan` do app (VPS: `uvicorn app.main:app`; o uvicorn roda o startup do
  lifespan ANTES de abrir a porta, então só se serve depois de migrar);
- por `desktop.main()` e `android.iniciar()`, depois do backup/quick_check do banco e
  ANTES de apagar os segredos do `os.environ` (o retrato os guarda);
- pelo `conftest.py` da suíte, no escopo de módulo.
"""

import logging
import re
import threading

from . import segredos, totp_segredo
from .auth import COOKIE_SECURE, IS_PROD, MODO_DESKTOP
from .db import connect, migrate
from .segredos import Segredos

_log = logging.getLogger("uvicorn.error")
_HEX64 = re.compile(r"[0-9a-fA-F]{64}")

_trava = threading.Lock()
_feito = False


def _validar_desktop(snap: Segredos) -> None:
    """Modo desktop: sem segredos próprios e token de sessão, não sobe (fail closed)."""
    problemas = []
    if snap.secret_key == segredos.SECRET_KEY_DEFAULT or len(snap.secret_key) < 32:
        problemas.append("FINCONTROL_SECRET_KEY ausente, curta (<32) ou igual ao default")
    if not snap.chave_fernet:
        problemas.append("FINCONTROL_FERNET_KEY ausente")
    if not _HEX64.fullmatch(snap.token_desktop or ""):
        problemas.append("FINCONTROL_DESKTOP_TOKEN ausente ou fora de 64 hex")
    porta = snap.porta_desktop or ""
    if not porta.isdigit() or not 1 <= int(porta) <= 65535:
        problemas.append("FINCONTROL_PORTA ausente ou fora de 1–65535")
    if problemas:
        raise RuntimeError("Configuração do modo desktop inválida: " + "; ".join(problemas))


def _validar_ambiente(snap: Segredos) -> None:
    """Falha rápido em produção se os segredos forem os defaults inseguros.

    Sem isto, um .env incompleto sobe o app com um SECRET_KEY público (do repo),
    permitindo forjar JWTs válidos e burlar senha+2FA. Ver deploy/README.md.
    """
    if not MODO_DESKTOP and segredos.ambiente() is None:
        raise RuntimeError(
            "FINCONTROL_ENV ausente: defina FINCONTROL_ENV=production no servidor (backend/.env) "
            "ou FINCONTROL_ENV=dev para desenvolvimento local. Recusando subir sem saber o ambiente."
        )
    tem_fernet = bool(snap.chave_fernet)
    if MODO_DESKTOP:
        _validar_desktop(snap)
    if IS_PROD:
        problemas = []
        if snap.secret_key == segredos.SECRET_KEY_DEFAULT or len(snap.secret_key) < 32:
            problemas.append("FINCONTROL_SECRET_KEY ausente, curta (<32) ou igual ao default")
        if not tem_fernet:
            problemas.append("FINCONTROL_FERNET_KEY ausente (obrigatória em produção)")
        if not COOKIE_SECURE:
            problemas.append("FINCONTROL_COOKIE_SECURE deve ser 1 em produção (HTTPS)")
        if problemas:
            raise RuntimeError(
                "Configuração de produção inválida — corrija o backend/.env: "
                + "; ".join(problemas)
            )
    elif snap.secret_key == segredos.SECRET_KEY_DEFAULT and not tem_fernet:
        _log.warning(
            "Rodando com SECRET_KEY de desenvolvimento (público). OK para dev local "
            "(exige FINCONTROL_ENV=dev explícito); em produção defina FINCONTROL_ENV=production, "
            "FINCONTROL_SECRET_KEY e FINCONTROL_FERNET_KEY."
        )


def _cifrar_totp_legado() -> None:
    """Cifra no banco a semente do TOTP que ainda esteja em texto plano (banco antigo).

    Falha alto (RuntimeError) se a chave Fernet for inválida ou a conferência falhar, e
    nesse caso nada é apagado: o plano continua no banco e o boot não conclui."""
    db = connect()
    try:
        totp_segredo.cifrar_legado(db)
    finally:
        db.close()


def _avisar_se_sem_conta() -> None:
    """Banco sem conta em produção = instância sem dono: crie via setup_user.

    O /api/auth/cadastro web está bloqueado em produção (403) — sem a conta, o
    app sobe mas ninguém consegue entrar até o setup via SSH. Ver deploy/README.md."""
    if not IS_PROD:
        return
    db = connect()
    try:
        tem_conta = db.execute("SELECT 1 FROM config WHERE chave = 'senha_hash'").fetchone()
    finally:
        db.close()
    if not tem_conta:
        _log.warning(
            "NENHUMA CONTA CONFIGURADA: crie via 'python -m app.setup_user' — "
            "o /api/auth/cadastro web está bloqueado em produção (403)."
        )


def inicializar() -> None:
    """Prepara o processo para servir: retrata os segredos, valida, migra e avisa.

    Ordem: tirar o retrato dos segredos -> validar o ambiente (antes de tocar no banco:
    configuração recusada não cria nem migra nada) -> `migrate()` -> cifrar o TOTP que
    ainda esteja em texto plano -> avisar se não há conta em produção. Idempotente: a trava
    e a flag (marcada só depois do sucesso) fazem `migrate` rodar uma vez mesmo com várias
    chamadas e vários `lifespan`. Se algo
    falhar, o retrato é descartado — os acessores estritos passam a levantar em vez de
    usar a configuração recusada — e uma nova tentativa é permitida.

    Chamada pelo `lifespan`, por `desktop.main()` e por `android.iniciar()`, depois do
    backup do banco e antes de limpar o ambiente.
    """
    global _feito
    with _trava:
        if _feito:
            return
        snap = segredos.carregar()
        try:
            _validar_ambiente(snap)
            migrate()
            _cifrar_totp_legado()
            _avisar_se_sem_conta()
        except BaseException:
            segredos.descartar()
            raise
        _feito = True
