"""Semente do TOTP em repouso: sempre cifrada com Fernet, nunca em texto plano.

A semente vive em `config`, mas só como token Fernet, em dois slots:

- `totp_secret_enc`: o segundo fator vigente (existir = MFA ligado);
- `totp_secret_pendente_enc`: a ativação em andamento, ainda não confirmada.

As chaves em texto plano (`totp_secret` e `totp_secret_pendente`) só existem em bancos
anteriores a esta versão: `cifrar_legado` as converte no boot (`inicializar()`, logo
depois de `migrate()`) e nenhum outro código as lê. Quem decide "o MFA está ligado" é
`existe`, que não decifra nada; `ler` é a única função que decifra e NUNCA devolve None
para "não consegui decifrar" — levanta `TotpIndisponivel`, para a chave trocada virar
503 e não "conta sem MFA".

AVISO DE OPERAÇÃO (chave e backup): depois do backfill o texto plano é removido, então a
`FINCONTROL_FERNET_KEY` passa a ser necessária para entrar. Tenha backup dela e do banco
ANTES de subir esta versão. Chave perdida ou trocada = login 503 (servidor:
`python -m app.setup_user`; desktop/Android: restaurar a cópia `pre-migracao-*.db`).
Voltar a um build antigo enxerga o MFA como desativado: o rollback exige restaurar o
backup de antes do deploy. Cópias e backups ANTERIORES a esta versão continuam com a
semente em texto plano (o backfill só limpa o banco vivo): trate-os como segredo ou
apague-os depois de conferir o login.

Módulo folha: importa só `cripto` e `logging`, nunca `auth`.
"""

import logging
import sqlite3

from . import cripto

_log = logging.getLogger("uvicorn.error")

SLOT = "totp_secret_enc"
SLOT_PENDENTE = "totp_secret_pendente_enc"
# (chave em texto plano do banco antigo, slot cifrado que a substitui)
_LEGADO = (
    ("totp_secret", SLOT),
    ("totp_secret_pendente", SLOT_PENDENTE),
)


class TotpIndisponivel(Exception):
    """O slot existe, mas não decifra com a chave Fernet atual (chave trocada ou token corrompido)."""


def _slot(pendente: bool) -> str:
    return SLOT_PENDENTE if pendente else SLOT


def _linha(db: sqlite3.Connection, chave: str) -> str | None:
    row = db.execute("SELECT valor FROM config WHERE chave = ?", (chave,)).fetchone()
    return row["valor"] if row else None


def _upsert(db: sqlite3.Connection, chave: str, valor: str) -> None:
    db.execute(
        "INSERT INTO config (chave, valor) VALUES (?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (chave, valor),
    )


def existe(db: sqlite3.Connection, pendente: bool = False) -> bool:
    """Há slot gravado? Não decifra: ilegível continua sendo 'existe'."""
    return _linha(db, _slot(pendente)) is not None


def ler(db: sqlite3.Connection, pendente: bool = False) -> str | None:
    """Semente decifrada; None só se o slot não existe. Slot ilegível levanta `TotpIndisponivel`."""
    token = _linha(db, _slot(pendente))
    if token is None:
        return None
    try:
        segredo = cripto.descriptografar(token)
    except ValueError:  # chave Fernet malformada
        segredo = None
    if segredo is None:
        raise TotpIndisponivel()
    return segredo


def gravar(db: sqlite3.Connection, segredo: str, pendente: bool = False) -> None:
    _upsert(db, _slot(pendente), cripto.criptografar(segredo))


def promover_pendente(db: sqlite3.Connection) -> None:
    """Passa o TOKEN do slot pendente para o ativo e apaga o pendente (sem decifrar nem recifrar)."""
    token = _linha(db, SLOT_PENDENTE)
    if token is None:
        return
    _upsert(db, SLOT, token)
    db.execute("DELETE FROM config WHERE chave = ?", (SLOT_PENDENTE,))


def apagar(db: sqlite3.Connection, pendente: bool = False) -> None:
    db.execute("DELETE FROM config WHERE chave = ?", (_slot(pendente),))


def _cifrar_e_conferir(conn: sqlite3.Connection, plano: str, slot: str) -> None:
    """Grava o slot cifrado, RELÊ do banco e exige que decifre para o plano original."""
    try:
        _upsert(conn, slot, cripto.criptografar(plano))
        relido = _linha(conn, slot)
        conferido = relido is not None and cripto.descriptografar(relido) == plano
    except ValueError:
        raise RuntimeError(
            "FINCONTROL_FERNET_KEY inválida: o 2FA não foi cifrado; corrija a chave e reinicie."
        ) from None
    if not conferido:
        raise RuntimeError(
            "Conferência do 2FA cifrado falhou: o texto plano foi mantido; "
            "verifique a FINCONTROL_FERNET_KEY e reinicie."
        )


def cifrar_legado(conn: sqlite3.Connection) -> int:
    """Cifra a semente em texto plano de um banco antigo e remove o plano. Devolve quantos slots migrou.

    O plano só é apagado depois de cifrar, reler do banco e decifrar de volta igual,
    tudo numa transação: qualquer falha desfaz tudo e o plano continua intacto (o boot
    falha alto). Idempotente: sem linha plana não faz nada nem toca em `cripto`, então um
    banco de dev sem TOTP e sem chave Fernet sobe normalmente. Se plano e slot coexistirem,
    o plano vence (só o caminho legado o escreve).

    O DELETE roda com `secure_delete` ligado e o WAL é truncado no fim, para o texto plano
    não ficar nas páginas livres do arquivo nem no log.
    """
    if not any(_linha(conn, plano) is not None for plano, _ in _LEGADO):
        return 0
    anterior = int(conn.execute("PRAGMA secure_delete").fetchone()[0])
    conn.execute("PRAGMA secure_delete=ON")
    migrados = 0
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for chave_plana, slot in _LEGADO:
                plano = _linha(conn, chave_plana)
                if plano is None:
                    continue
                _cifrar_e_conferir(conn, plano, slot)
                conn.execute("DELETE FROM config WHERE chave = ?", (chave_plana,))
                migrados += 1
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.execute(f"PRAGMA secure_delete={anterior}")
    _log.info("TOTP em texto plano cifrado (%d slot(s)).", migrados)
    return migrados
