"""Backup em zip único: exportar e importar (análise em staging + aplicar atômico).

Formato (`formato: 1`): `manifest.json`, `fincontrol.db` e `uploads/<arquivo>`. O manifest leva a
versão do app, as migrations aplicadas, linhas e Σ de cada coluna `*_cents` por tabela e o sha256
de cada arquivo.

**Exportar** copia o banco com a API de backup do SQLite (nunca o arquivo vivo, que está em WAL) e
tira da cópia o que é do aparelho, não dos dados: sessões (`refresh_tokens`), assinaturas push,
passkeys e as chaves de `config` que são segredo ou credencial (senha, TOTP, token do feed .ics,
chave de IA cifrada). A `SECRET_KEY` e a chave Fernet nunca entram: vivem no ambiente.

**Importar** tem duas etapas, e só a segunda mexe nos dados:

1. `analisar` valida o zip num staging (`<data>/staging-importacao/<id>/`): nomes e tipos de
   entrada (zip-slip, links, criptografia), tamanhos e razão de compressão (zip bomb), sha256 do
   manifest, `integrity_check` e `foreign_key_check`, schema não mais novo que o do app. Migra o
   banco do staging se o zip for de versão anterior e devolve o relatório origem × destino.
2. `aplicar` guarda `backups/pre-importacao-<carimbo>.db`, passa ao staging as credenciais e
   sessões do destino (quem importa continua logado e com a mesma senha) e troca o banco com a
   API de backup do SQLite, numa transação só: interrompida, o banco antigo fica como estava.
   Os anexos novos entram antes da troca (nome = sha256, então só acrescentam); os do destino que
   o banco novo não referencia vão para `backups/uploads-pre-importacao-<carimbo>/`.

Antes de gravar, cada etapa exige `MARGEM_ESPACO` × o que vai gastar em disco (507 se faltar). Na
troca, as rotas de escrita devolvem 503 (`em_troca`, lida pelo middleware do `main`). Depois de
aplicar, só as `COPIAS_MANTIDAS` últimas cópias `pre-importacao-*` ficam; análises vencidas ou
largadas por uma queda são apagadas na subida do app (`limpar_staging_vencido`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import shutil
import sqlite3
import stat
import tempfile
import threading
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zlib import error as ZlibError  # não herda de OSError: fluxo deflate corrompido sobe como ele

from . import db
from .routers import anexos
from .versao import VERSAO

_log = logging.getLogger("uvicorn.error")

FORMATO = 1
NOME_MANIFEST = "manifest.json"
NOME_DB = "fincontrol.db"
PASTA_UPLOADS = "uploads"

MIB = 1024 * 1024
TAMANHO_MAXIMO_ZIP = 512 * MIB  # o que o corpo da requisição de análise pode ter
TAMANHO_MAXIMO_DB = 1024 * MIB  # banco descomprimido
TAMANHO_MAXIMO_MANIFEST = 4 * MIB
TAMANHO_MAXIMO_TOTAL = 2048 * MIB  # tudo descomprimido
MAXIMO_ENTRADAS = 20_000
LIMIAR_RAZAO = 1 * MIB  # abaixo disto, a razão de compressão não diz nada
RAZAO_MAXIMA = 150  # um banco SQLite comprime ~10x; bomba passa de 1000x
VALIDADE_IMPORTACAO_S = 2 * 3600
PAGINAS_POR_PASSO = 64  # troca do banco em passos; todos na mesma transação do destino
MAXIMO_LISTADOS = 20

# Tempo do corpo do upload da análise: sem isto, quem abre a conexão e não envia nada segura a trava.
ESPERA_PEDACO_S = 60  # sem nenhum byte por este tempo, o envio é cancelado
TEMPO_MAXIMO_CORPO_S = 1800  # teto do envio inteiro (512 MiB a ~0,3 MiB/s)
MARGEM_ESPACO = 1.5  # espaço livre exigido = esta margem × o que a etapa vai gravar
COPIAS_MANTIDAS = 3  # `pre-importacao-*.db` e `uploads-pre-importacao-*` que sobram depois de aplicar
MARGEM_SEQUENCIA = 1_000_000  # `sqlite_sequence.seq` aceita acima do maior id da tabela
ID_MAXIMO = 2**53  # acima disto o JavaScript do frontend perde precisão

# O que é do aparelho (login e canais), não dos dados do usuário.
TABELAS_DE_ACESSO = ("refresh_tokens", "push_subscriptions", "webauthn_credenciais", "webauthn_desafios")
CHAVES_SEGREDO = (
    "senha_hash", "totp_secret", "totp_secret_pendente", "totp_usados", "refresh_version",
    "ics_feed_token", "openrouter_api_key_enc",
)
PREFIXO_PERFIL = "perfil_"
_NAO_DADOS = frozenset((*TABELAS_DE_ACESSO, "config", "schema_migrations"))

_IDENTIFICADOR = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
_NOME_ANEXO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,200}")
_ID_IMPORTACAO = re.compile(r"[A-Za-z0-9_-]{16,32}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_ASSINATURA_SQLITE = b"SQLite format 3\x00"

_trava = threading.Lock()


class ErroBackup(Exception):
    """Erro com status HTTP: 4xx = zip recusado (nada foi tocado); 5xx = falha nossa."""

    def __init__(self, mensagem: str, status: int = 422) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


@contextmanager
def exclusivo():
    """Uma importação por vez (análise ou aplicar): o staging e a troca do banco não se atropelam.
    A exportação não precisa dela: copia o banco pela API de backup do SQLite, consistente."""
    if not _trava.acquire(blocking=False):
        raise ErroBackup("Já há uma importação em andamento; aguarde terminar", 409)
    try:
        yield
    finally:
        _trava.release()


_em_troca = threading.Event()


def em_troca() -> bool:
    """True enquanto banco e anexos vivos estão sendo trocados: as rotas de escrita devolvem 503."""
    return _em_troca.is_set()


@contextmanager
def _troca_em_andamento():
    """A flag sempre cai ao sair (sucesso, erro ou queda de thread): a falha da troca não pode
    deixar o app em 503 para sempre."""
    _em_troca.set()
    try:
        yield
    finally:
        _em_troca.clear()


def _pasta_staging() -> Path:
    return db.DATA_DIR / "staging-importacao"


def _pasta_backups() -> Path:
    return db.DATA_DIR / "backups"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


# ---------- banco: leitura, resumo, saneamento ----------


def _abrir(caminho: Path, somente_leitura: bool = False) -> sqlite3.Connection:
    """Conexão simples (sem `norm`, sem WAL) num banco que ainda não é de confiança."""
    if somente_leitura:
        conn = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(caminho)
    conn.execute("PRAGMA trusted_schema=OFF")  # triggers/views do arquivo não ganham poder extra
    return conn


def _nomes_tabelas(conn: sqlite3.Connection) -> list[str]:
    nomes = [
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY name"
        )
    ]
    for nome in nomes:
        if not _IDENTIFICADOR.fullmatch(nome):
            raise ErroBackup("O banco tem uma tabela com nome inválido")
    return nomes


def _resumo(conn: sqlite3.Connection) -> dict[str, dict]:
    """Linhas e Σ de cada coluna `*_cents` das tabelas de dados (sem login, config e migrations)."""
    saida: dict[str, dict] = {}
    for tabela in _nomes_tabelas(conn):
        if tabela in _NAO_DADOS:
            continue
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela validado por _IDENTIFICADOR (não dá para parametrizar identificador)
        colunas = [r[1] for r in conn.execute(f'PRAGMA table_info("{tabela}")') if r[1].endswith("_cents")]
        for coluna in colunas:
            if not _IDENTIFICADOR.fullmatch(coluna):
                raise ErroBackup("O banco tem uma coluna com nome inválido")
        somas = "".join(f', COALESCE(SUM("{c}"), 0)' for c in colunas)
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — identificadores validados por _IDENTIFICADOR; sem valores do usuário
        linha = conn.execute(f'SELECT COUNT(*){somas} FROM "{tabela}"').fetchone()
        saida[tabela] = {"linhas": linha[0], "somas_cents": dict(zip(colunas, linha[1:]))}
    return saida


def _migrations_aplicadas(conn: sqlite3.Connection) -> list[str]:
    if "schema_migrations" not in _nomes_tabelas(conn):
        raise ErroBackup("O banco do backup não tem schema_migrations: não é um banco do FinControl")
    return sorted(r[0] for r in conn.execute("SELECT nome FROM schema_migrations"))


def _migrations_do_app() -> list[str]:
    return sorted(p.name for p in db.MIGRATIONS_DIR.glob("*.sql"))


def _objetos_programaveis(conn: sqlite3.Connection) -> dict[str, str | None]:
    """Triggers e views: SQL que roda sozinho. O app só os tem se uma migration os criou."""
    return {
        r[0]: r[1] for r in conn.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('trigger', 'view')")
    }


def _esquema(conn: sqlite3.Connection) -> list[tuple]:
    """Todo o DDL do banco, TEXTO EXATO do `sqlite_master`. Sem filtrar `sqlite_%`: com
    `writable_schema` dá para esconder um índice sob esse prefixo. `sqlite_autoindex_*` e
    `sqlite_sequence` saem iguais nos dois lados; `sqlite_stat*` é removido antes (ver `_sanear`)."""
    linhas = conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master")
    return sorted(((t, n, tbl, sql) for t, n, tbl, sql in linhas), key=lambda r: (r[0], r[1], r[2], r[3] or ""))


def _canonico(sql: str) -> str:
    """O SQL como o SQLite o lê, sem formatação: comentários (`--` até o fim da LINHA, `/* */`)
    saem ANTES de os espaços serem colapsados (colapsar primeiro funde a linha seguinte ao
    comentário e esconde uma coluna engolida), e nada dentro de literal ou identificador entre
    aspas é tocado."""
    saida: list[str] = []
    pendente = False  # houve espaço/comentário entre o token anterior e o próximo
    i, n = 0, len(sql)

    def emitir(trecho: str) -> None:
        nonlocal pendente
        if pendente and saida:
            saida.append(" ")
        pendente = False
        saida.append(trecho)

    while i < n:
        c = sql[i]
        if c in "'\"`":
            j = i + 1
            while j < n:
                if sql[j] == c:
                    if sql[j + 1:j + 2] == c:  # aspas dobrada = aspas literal
                        j += 2
                        continue
                    break
                j += 1
            emitir(sql[i:j + 1])
            i = j + 1
        elif c == "[":
            j = sql.find("]", i + 1)
            j = n - 1 if j < 0 else j
            emitir(sql[i:j + 1])
            i = j + 1
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
            pendente = True
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
            pendente = True
        elif c in " \t\n\f\r":  # o espaço em branco do SQLite (não o do Unicode)
            pendente = True
            i += 1
        else:
            emitir(c)
            i += 1
    return "".join(saida)


def _estrutura(conn: sqlite3.Connection) -> dict[str, tuple]:
    """O que o SQLite entende de cada tabela (não o que o texto do DDL parece dizer): colunas,
    chaves estrangeiras e índices com suas colunas. Lido de `pragma_*`, nomes só como parâmetro."""
    saida: dict[str, tuple] = {}
    for (tabela,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        colunas = tuple(
            (cid, nome, tipo, nn, _canonico(padrao) if isinstance(padrao, str) else padrao, pk, oculta)
            for cid, nome, tipo, nn, padrao, pk, oculta in conn.execute(
                'SELECT cid, name, type, "notnull", dflt_value, pk, hidden FROM pragma_table_xinfo(?)', (tabela,)
            )
        )
        chaves = tuple(sorted(
            tuple(r) for r in conn.execute(
                'SELECT id, seq, "table", "from", "to", on_update, on_delete, "match" FROM pragma_foreign_key_list(?)', (tabela,)
            )
        ))
        indices = []
        for nome, unico, origem, parcial in conn.execute('SELECT name, "unique", origin, partial FROM pragma_index_list(?)', (tabela,)).fetchall():
            membros = tuple(tuple(r) for r in conn.execute(
                'SELECT seqno, cid, name, "desc", coll, key FROM pragma_index_xinfo(?)', (nome,)
            ))
            indices.append((nome, unico, origem, parcial, membros))
        saida[tabela] = (colunas, chaves, tuple(sorted(indices)))
    return saida


def _esquema_completo(conn: sqlite3.Connection) -> tuple[list[tuple], dict[str, tuple]]:
    return _esquema(conn), _estrutura(conn)


def _diferencas_de_esquema(obtido: tuple, esperado: tuple) -> str:
    """Texto vazio se o schema é o do app; senão quais objetos divergem (tipo + nome), para o usuário
    diagnosticar. Vale o texto exato do DDL OU o texto canônico (ver `_canonico`), e SEMPRE a
    igualdade do que o SQLite entende (`_estrutura`): um banco legítimo cujo DDL só difere em
    espaço ou comentário (o `RENAME` da migration 016 reescreve o texto) passa; uma coluna ou
    constraint a menos, não."""
    (objetos_a, estrutura_a), (objetos_b, estrutura_b) = obtido, esperado
    a = {(t, n): (tbl, sql) for t, n, tbl, sql in objetos_a}
    b = {(t, n): (tbl, sql) for t, n, tbl, sql in objetos_b}
    diferem: set[str] = set()
    if len(a) != len(objetos_a) or len(b) != len(objetos_b):
        diferem.add("objeto duplicado")
    for chave in a.keys() | b.keys():
        if chave not in a or chave not in b:
            diferem.add(f"{chave[0]} {chave[1][:60]}")
            continue
        (tbl_a, sql_a), (tbl_b, sql_b) = a[chave], b[chave]
        igual = sql_a == sql_b or (sql_a is not None and sql_b is not None and _canonico(sql_a) == _canonico(sql_b))
        if tbl_a != tbl_b or not igual:
            diferem.add(f"{chave[0]} {chave[1][:60]}")
    for tabela in estrutura_a.keys() | estrutura_b.keys():
        if estrutura_a.get(tabela) != estrutura_b.get(tabela):
            diferem.add(f"table {tabela[:60]}")
    ordenados = sorted(diferem)
    return ", ".join(ordenados[:5]) + (" e outros" if len(ordenados) > 5 else "")


def _esquema_de_referencia() -> tuple[list[tuple], dict[str, tuple]]:
    """O schema que um banco recém-migrado pelo app tem. Um banco importado, depois de migrado,
    precisa ser idêntico: coluna trocada de ordem ou a mais, CHECK/DEFAULT diferente ou índice
    estranho mudariam o que o aplicar copia e o que o app lê."""
    with tempfile.TemporaryDirectory(prefix="fincontrol-schema-") as pasta:
        arquivo = Path(pasta) / "referencia.db"
        db.migrate(arquivo)
        conn = _abrir(arquivo, somente_leitura=True)
        try:
            return _esquema_completo(conn)
        finally:
            conn.close()


def _sanear(conn: sqlite3.Connection) -> None:
    """Tira o que é do aparelho: sessões, push, passkeys e os segredos da `config`."""
    existentes = set(_nomes_tabelas(conn))
    for estatistica in ("sqlite_stat1", "sqlite_stat3", "sqlite_stat4"):  # planejador do banco de origem
        conn.execute(f"DROP TABLE IF EXISTS {estatistica}")  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — constantes
    for tabela in TABELAS_DE_ACESSO:
        if tabela in existentes:
            # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela vem da constante TABELAS_DE_ACESSO
            conn.execute(f'DELETE FROM "{tabela}"')
    if "config" in existentes:
        marcas = ",".join("?" * len(CHAVES_SEGREDO))
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — só marcadores ? gerados; os valores vão em parâmetros
        conn.execute(f"DELETE FROM config WHERE chave IN ({marcas})", CHAVES_SEGREDO)
    conn.commit()


def _copiar_banco(origem: Path, destino: Path) -> None:
    """Cópia consistente (API de backup do SQLite), mesmo com o banco vivo em WAL."""
    de = sqlite3.connect(origem, timeout=10)
    try:
        para = sqlite3.connect(destino)
        try:
            de.backup(para)
        finally:
            para.close()
    finally:
        de.close()


def _limitar_sequencias(conn: sqlite3.Connection) -> None:
    """`sqlite_sequence` vem do zip: um `seq` (ou um id) perto de 2^63 faria todo INSERT da tabela
    falhar com SQLITE_FULL. Mantém o `seq` entre o maior id e esse id + `MARGEM_SEQUENCIA` (o
    AUTOINCREMENT legítimo, que nunca reusa id apagado, segue valendo dentro da margem)."""
    tabelas = set(_nomes_tabelas(conn))
    conn.execute("DELETE FROM sqlite_sequence WHERE rowid NOT IN (SELECT MIN(rowid) FROM sqlite_sequence GROUP BY name)")
    for nome, seq in conn.execute("SELECT name, seq FROM sqlite_sequence").fetchall():
        if nome not in tabelas:
            conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (nome,))
            continue
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela validado por _IDENTIFICADOR em _nomes_tabelas
        maior = conn.execute(f'SELECT COALESCE(MAX(rowid), 0) FROM "{nome}"').fetchone()[0]
        if maior > ID_MAXIMO:
            raise ErroBackup(f"A tabela {nome} tem um id grande demais ({maior})")
        ajustado = min(max(seq if isinstance(seq, int) else 0, maior), maior + MARGEM_SEQUENCIA)
        if ajustado != seq:
            conn.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = ?", (ajustado, nome))


def _compactar(caminho: Path, tamanho_pagina: int | None = None, auto_vacuum: int | None = None,
               cache_padrao: int | None = None) -> None:
    """Fecha o WAL, volta ao modo DELETE (um arquivo só) e reescreve as páginas: o VACUUM
    com `secure_delete` apaga de verdade o que o saneamento removeu. `user_version` e
    `application_id` voltam a 0 e `auto_vacuum` e `default_cache_size` passam a ser os do banco
    vivo: o cabeçalho do arquivo é copiado inteiro para o banco vivo na troca, então o do zip não
    pode ir junto (o `default_cache_size` do cabeçalho é persistente e vale em toda conexão)."""
    conn = sqlite3.connect(caminho)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("PRAGMA user_version=0")
        conn.execute("PRAGMA application_id=0")
        if auto_vacuum is not None:
            # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — int() do auto_vacuum do banco vivo
            conn.execute(f"PRAGMA auto_vacuum={int(auto_vacuum)}")
        if cache_padrao is not None:
            # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — int() do default_cache_size do banco vivo
            conn.execute(f"PRAGMA default_cache_size={int(cache_padrao)}")
        if tamanho_pagina:
            # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — tamanho de página é int() do page_size do banco vivo
            conn.execute(f"PRAGMA page_size={int(tamanho_pagina)}")
        conn.execute("VACUUM")
    finally:
        conn.close()


def _verificar_integridade(conn: sqlite3.Connection) -> None:
    try:
        integridade = [r[0] for r in conn.execute("PRAGMA integrity_check")]
        if integridade != ["ok"]:
            raise ErroBackup("O banco do backup está corrompido (integrity_check falhou)")
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ErroBackup("O banco do backup tem linhas que apontam para registros inexistentes (foreign_key_check)")
    except sqlite3.DatabaseError as e:
        raise ErroBackup("O banco do backup está corrompido ou não é um banco SQLite") from e


# ---------- exportar ----------


def _sha256_de(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while pedaco := f.read(MIB):
            h.update(pedaco)
    return h.hexdigest()


def _gravar(zf: zipfile.ZipFile, arcname: str, origem: Path, compressao: int) -> dict:
    """Copia `origem` para o zip em fluxo, calculando o sha256 do que de fato foi gravado."""
    info = zipfile.ZipInfo(arcname, date_time=_agora().timetuple()[:6])
    info.compress_type = compressao
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    h = hashlib.sha256()
    n = 0
    with open(origem, "rb") as src, zf.open(info, "w") as dst:
        while pedaco := src.read(MIB):
            h.update(pedaco)
            n += len(pedaco)
            dst.write(pedaco)
    return {"sha256": h.hexdigest(), "tamanho": n}


def _anexos_do_disco(pasta: Path) -> list[Path]:
    """Só arquivos regulares de tipo aceito, direto em `uploads/` (nada de link nem subpasta)."""
    if not pasta.is_dir():
        return []
    return sorted(
        p for p in pasta.iterdir()
        if p.is_file() and not p.is_symlink()
        and p.suffix in anexos.EXTENSAO_PARA_CONTENT_TYPE and _NOME_ANEXO.fullmatch(p.name)
    )


def empacotar(banco: Path, pasta_anexos: Path, destino: Path) -> dict:
    """Monta o zip a partir de um banco JÁ saneado e dos anexos. Devolve o manifest."""
    conn = _abrir(banco, somente_leitura=True)
    try:
        migrations = _migrations_aplicadas(conn)
        tabelas = _resumo(conn)
    finally:
        conn.close()
    arquivos: dict[str, dict] = {}
    with zipfile.ZipFile(destino, "w") as zf:
        arquivos[NOME_DB] = _gravar(zf, NOME_DB, banco, zipfile.ZIP_DEFLATED)
        for anexo in _anexos_do_disco(pasta_anexos):
            arquivos[f"{PASTA_UPLOADS}/{anexo.name}"] = _gravar(
                zf, f"{PASTA_UPLOADS}/{anexo.name}", anexo, zipfile.ZIP_STORED  # já vêm comprimidos
            )
        manifest = {
            "formato": FORMATO,
            "versao_app": VERSAO,
            "criado_em": _agora().isoformat(timespec="seconds"),
            "schema": {"ultima_migration": migrations[-1] if migrations else None, "migrations": migrations},
            "tabelas": tabelas,
            "arquivos": arquivos,
        }
        zf.writestr(NOME_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1), zipfile.ZIP_DEFLATED)
    return manifest


def exportar() -> tuple[Path, str, dict]:
    """Gera o zip de backup numa pasta temporária. Devolve (pasta a apagar depois, nome, manifest)."""
    pasta = Path(tempfile.mkdtemp(prefix="fincontrol-exportacao-"))
    try:
        copia = pasta / NOME_DB
        _copiar_banco(db.DB_PATH, copia)
        conn = _abrir(copia)
        try:
            _sanear(conn)
        finally:
            conn.close()
        _compactar(copia)
        nome = f"fincontrol-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        manifest = empacotar(copia, anexos.UPLOADS_DIR, pasta / nome)
        copia.unlink()
        return pasta, nome, manifest
    except BaseException:
        shutil.rmtree(pasta, ignore_errors=True)
        raise


# ---------- importar: validar e extrair para o staging ----------


def _nome_suspeito(nome: str) -> bool:
    partes = nome.replace("\\", "/").split("/")
    return "\\" in nome or nome.startswith("/") or ":" in nome or "\x00" in nome or ".." in partes


def _validar_entradas(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """Confere cada entrada pelo que o zip DECLARA, sem extrair nada. Só `manifest.json`,
    `fincontrol.db` e `uploads/<nome simples>` passam: com nomes fixos por regex não existe
    caminho que escape do staging."""
    infos = zf.infolist()
    if len(infos) > MAXIMO_ENTRADAS:
        raise ErroBackup(f"O zip tem entradas demais (máximo {MAXIMO_ENTRADAS})")
    entradas: dict[str, zipfile.ZipInfo] = {}
    minusculos: set[str] = set()
    total = 0
    for info in infos:
        nome = info.filename
        if _nome_suspeito(nome):
            raise ErroBackup(f"O zip tem um caminho suspeito (zip-slip): {nome[:80]!r}")
        if info.is_dir():
            if nome != f"{PASTA_UPLOADS}/":
                raise ErroBackup(f"O zip tem uma pasta inesperada: {nome[:80]!r}")
            continue
        eh_anexo = nome.startswith(f"{PASTA_UPLOADS}/")
        simples = nome[len(PASTA_UPLOADS) + 1:]
        if eh_anexo:
            if not _NOME_ANEXO.fullmatch(simples) or Path(simples).suffix not in anexos.EXTENSAO_PARA_CONTENT_TYPE:
                raise ErroBackup(f"O zip tem um anexo com nome ou tipo não permitido: {nome[:80]!r}")
            limite = anexos.TAMANHO_MAXIMO_BYTES
        elif nome == NOME_DB:
            limite = TAMANHO_MAXIMO_DB
        elif nome == NOME_MANIFEST:
            limite = TAMANHO_MAXIMO_MANIFEST
        else:
            raise ErroBackup(f"O zip tem uma entrada inesperada: {nome[:80]!r}")
        if nome in entradas or nome.lower() in minusculos:
            raise ErroBackup(f"O zip repete a entrada {nome[:80]!r}")
        if info.flag_bits & 0x1:
            raise ErroBackup("O zip é criptografado; exporte de novo sem senha")
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ErroBackup("O zip usa um método de compressão não suportado")
        tipo = stat.S_IFMT(info.external_attr >> 16)  # 0 quando o zip não grava o tipo (Windows, writestr)
        if tipo and tipo != stat.S_IFREG:
            raise ErroBackup(f"O zip tem um link simbólico ou arquivo especial: {nome[:80]!r}")
        if info.file_size > limite:
            raise ErroBackup(f"A entrada {nome[:80]!r} excede o tamanho máximo permitido")
        if info.file_size > LIMIAR_RAZAO and (
            info.compress_size == 0 or info.file_size / info.compress_size > RAZAO_MAXIMA
        ):
            raise ErroBackup(f"A entrada {nome[:80]!r} tem razão de compressão absurda (zip bomb)")
        total += info.file_size
        if total > TAMANHO_MAXIMO_TOTAL:
            raise ErroBackup("O zip descomprimido excede o tamanho máximo permitido")
        entradas[nome] = info
        minusculos.add(nome.lower())
    if NOME_MANIFEST not in entradas:
        raise ErroBackup("O zip não tem manifest.json")
    if NOME_DB not in entradas:
        raise ErroBackup("O zip não tem fincontrol.db")
    return entradas


def _ler_manifest(zf: zipfile.ZipFile, entradas: dict[str, zipfile.ZipInfo]) -> dict:
    try:
        manifest = json.loads(zf.read(entradas[NOME_MANIFEST]))
    except (ValueError, zipfile.BadZipFile, EOFError, ZlibError) as e:
        raise ErroBackup("manifest.json ilegível") from e
    try:
        if manifest["formato"] != FORMATO:
            raise ErroBackup(f"Formato de backup {manifest['formato']!r} não suportado por esta versão do app")
        arquivos = manifest["arquivos"]
        schema = manifest["schema"]["migrations"]
        tabelas = manifest["tabelas"]
        if not isinstance(manifest["versao_app"], str) or not isinstance(manifest["criado_em"], str):
            raise TypeError
        if not isinstance(arquivos, dict) or not isinstance(tabelas, dict) or not isinstance(schema, list):
            raise TypeError
        for nome, dado in arquivos.items():
            if not (_SHA256.fullmatch(dado["sha256"]) and isinstance(dado["tamanho"], int)):
                raise TypeError
    except ErroBackup:
        raise
    except (KeyError, TypeError, AttributeError) as e:
        raise ErroBackup("manifest.json fora do formato esperado") from e
    esperados = set(entradas) - {NOME_MANIFEST}
    if set(arquivos) != esperados:
        raise ErroBackup("Os arquivos do zip não são os listados no manifest.json")
    return manifest


def _extrair(zf: zipfile.ZipFile, info: zipfile.ZipInfo, raiz: Path, esperado: dict) -> None:
    destino = raiz / info.filename
    if not destino.resolve().is_relative_to(raiz.resolve()):  # defesa em profundidade
        raise ErroBackup("Caminho fora do staging")
    anexo = info.filename.startswith(f"{PASTA_UPLOADS}/")
    if anexo and Path(info.filename).stem != esperado["sha256"]:
        raise ErroBackup(f"O anexo {info.filename[:80]!r} não tem o sha256 do conteúdo como nome")
    destino.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    n = 0
    try:
        with zf.open(info) as src, open(destino, "xb") as dst:
            while pedaco := src.read(MIB):
                if anexo and n == 0:  # mesmo critério do upload: os primeiros bytes dizem o tipo real
                    tipo = anexos.EXTENSAO_PARA_CONTENT_TYPE[Path(info.filename).suffix]
                    if not anexos.ASSINATURAS[tipo](pedaco[:32]):
                        raise ErroBackup(f"O conteúdo do anexo {info.filename[:80]!r} não é do tipo da extensão")
                n += len(pedaco)
                if n > info.file_size:  # o cabeçalho mentiu sobre o tamanho
                    raise ErroBackup(f"A entrada {info.filename[:80]!r} é maior que o declarado")
                h.update(pedaco)
                dst.write(pedaco)
    except (zipfile.BadZipFile, EOFError, OSError, ZlibError) as e:
        raise ErroBackup(f"A entrada {info.filename[:80]!r} está corrompida") from e
    if n != info.file_size or n != esperado["tamanho"] or h.hexdigest() != esperado["sha256"]:
        raise ErroBackup(f"O sha256 de {info.filename[:80]!r} não confere com o manifest.json")


def _conferir_tipos_dos_centavos(conn: sqlite3.Connection) -> None:
    """Coluna `*_cents` só guarda inteiro (ou NULL). Texto passa pelo CHECK (`'abc' > 0`), soma
    como 0 no manifest e estoura quando o app faz conta com o valor."""
    for tabela in _nomes_tabelas(conn):
        if tabela in _NAO_DADOS:
            continue
        # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela validado por _IDENTIFICADOR
        for coluna in [r[1] for r in conn.execute(f'PRAGMA table_info("{tabela}")') if r[1].endswith("_cents")]:
            if not _IDENTIFICADOR.fullmatch(coluna):
                raise ErroBackup("O banco tem uma coluna com nome inválido")
            # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — identificadores validados por _IDENTIFICADOR; sem valores do usuário
            if conn.execute(f'SELECT 1 FROM "{tabela}" WHERE typeof("{coluna}") NOT IN (\'integer\', \'null\') LIMIT 1').fetchone():
                raise ErroBackup(f"A coluna {tabela}.{coluna} do backup tem valor que não é um número inteiro")


def _conferir_banco_extraido(staging_db: Path, manifest: dict) -> list[str]:
    """Checagens no banco como veio no zip, antes de qualquer migration. Devolve as migrations
    aplicadas nele."""
    with open(staging_db, "rb") as f:
        if f.read(16) != _ASSINATURA_SQLITE:
            raise ErroBackup("fincontrol.db não é um banco SQLite")
    conn = _abrir(staging_db, somente_leitura=True)
    try:
        try:
            # Schema malformado (ex.: comentário que engole uma coluna e quebra um índice) faz até
            # `PRAGMA encoding` falhar: tem de virar 422, não 500.
            if conn.execute("PRAGMA encoding").fetchone()[0] != "UTF-8":
                raise ErroBackup("O banco do backup não está em UTF-8")
            _verificar_integridade(conn)
            aplicadas = _migrations_aplicadas(conn)
            desconhecidas = sorted(set(aplicadas) - set(_migrations_do_app()))
            if desconhecidas:
                raise ErroBackup(
                    "O backup é de uma versão mais nova do FinControl (migrations desconhecidas: "
                    + ", ".join(desconhecidas[:MAXIMO_LISTADOS]) + "); atualize o app antes de importar"
                )
            vivo = db.connect()
            try:
                permitidos = set(_objetos_programaveis(vivo))
            finally:
                vivo.close()
            if set(_objetos_programaveis(conn)) - permitidos:
                raise ErroBackup("O banco do backup tem triggers ou views que o app não define")
            _conferir_tipos_dos_centavos(conn)
            if _resumo(conn) != manifest["tabelas"]:
                raise ErroBackup("O conteúdo do banco não confere com a contagem do manifest.json")
        except sqlite3.DatabaseError as e:
            raise ErroBackup("O banco do backup está corrompido ou não é um banco SQLite") from e
        return aplicadas
    finally:
        conn.close()


def _preparar_staging(staging_db: Path) -> None:
    """Saneia, migra para o schema atual e confere de novo. Só toca no arquivo do staging."""
    conn = _abrir(staging_db)
    try:
        _sanear(conn)
    finally:
        conn.close()
    try:
        db.migrate(staging_db)
    except Exception as e:
        _log.warning("migração do banco importado falhou: %s", type(e).__name__)
        raise ErroBackup("Não foi possível atualizar o banco do backup para a versão atual do app") from e
    conn = _abrir(staging_db)
    try:
        _sanear(conn)  # a migration 005 recria `refresh_version`
        _verificar_integridade(conn)
        diferenca = _diferencas_de_esquema(_esquema_completo(conn), _esquema_de_referencia())
        if diferenca:
            raise ErroBackup("O schema do banco do backup difere do schema do app: " + diferenca)
        _limitar_sequencias(conn)
        conn.commit()
        vivo = db.connect()
        try:
            tamanho_pagina = vivo.execute("PRAGMA page_size").fetchone()[0]
            auto_vacuum = vivo.execute("PRAGMA auto_vacuum").fetchone()[0]
            cache_padrao = vivo.execute("PRAGMA default_cache_size").fetchone()[0]
        finally:
            vivo.close()
        pagina_atual = conn.execute("PRAGMA page_size").fetchone()[0]
    finally:
        conn.close()
    # A API de backup exige o mesmo tamanho de página quando o destino está em WAL.
    _compactar(staging_db, tamanho_pagina if pagina_atual != tamanho_pagina else None, auto_vacuum, cache_padrao)


# ---------- importar: análise (dry-run) ----------


def _id_valido(importacao_id: str) -> Path:
    if not isinstance(importacao_id, str) or not _ID_IMPORTACAO.fullmatch(importacao_id):
        raise ErroBackup("Importação não encontrada", 404)
    pasta = _pasta_staging() / importacao_id
    if not pasta.is_dir():
        raise ErroBackup("Importação não encontrada ou expirada; analise o zip de novo", 404)
    return pasta


def preparar_importacao() -> tuple[str, Path]:
    """Cria um staging novo (apagando os anteriores) e devolve (id, onde gravar o zip)."""
    raiz = _pasta_staging()
    shutil.rmtree(raiz, ignore_errors=True)
    importacao_id = secrets.token_urlsafe(16)
    pasta = raiz / importacao_id
    pasta.mkdir(parents=True)
    return importacao_id, pasta / "entrada.zip"


def limpar_staging_vencido() -> int:
    """Apaga análises vencidas ou abandonadas (queda do processo no meio da análise): chamada na
    subida do app. Vale a idade da pasta e de `meta.json`, então uma análise em curso (pasta
    recém-criada) nunca é apagada. Devolve quantas apagou."""
    if not _trava.acquire(blocking=False):  # há importação em andamento: não é hora
        return 0
    try:
        raiz = _pasta_staging()
        if not raiz.is_dir():
            return 0
        apagadas = 0
        for pasta in raiz.iterdir():
            try:
                marcas = [pasta.stat().st_mtime]
                meta = pasta / "meta.json"
                if meta.is_file():
                    marcas.append(meta.stat().st_mtime)
                if time.time() - max(marcas) > VALIDADE_IMPORTACAO_S:
                    shutil.rmtree(pasta, ignore_errors=True)
                    apagadas += 1
            except OSError:
                _log.warning("não consegui examinar o staging %s", pasta.name)
        return apagadas
    finally:
        _trava.release()


def _livre(pasta: Path) -> int:
    return shutil.disk_usage(pasta).free


def _mesmo_disco(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return True  # na dúvida, soma (exige mais)


def _exigir_espaco(necessario: int, para: str, temporario: int = 0) -> None:
    """Recusa antes de gravar (507) se o disco não tem `MARGEM_ESPACO` × o que a etapa vai gastar.
    `temporario` é o que o VACUUM grava no diretório temporário do SQLite (uma cópia do banco):
    soma ao necessário se for o mesmo disco dos dados, senão é conferido no disco do temporário."""
    pasta_temp = Path(tempfile.gettempdir())
    if temporario and _mesmo_disco(pasta_temp, db.DATA_DIR):
        necessario, temporario = necessario + temporario, 0
    for pasta, preciso in ((db.DATA_DIR, necessario), (pasta_temp, temporario)):
        livre = _livre(pasta)
        if preciso and livre < preciso * MARGEM_ESPACO:
            raise ErroBackup(
                f"Espaço em disco insuficiente para {para}: são necessários cerca de "
                f"{int(preciso * MARGEM_ESPACO / MIB) + 1} MB livres e há {livre // MIB} MB",
                507,
            )


def _tamanho_banco_vivo() -> int:
    return sum(p.stat().st_size for p in (db.DB_PATH, db.DB_PATH.with_name(db.DB_PATH.name + "-wal")) if p.exists())


def descartar(importacao_id: str) -> None:
    if _ID_IMPORTACAO.fullmatch(importacao_id or ""):
        shutil.rmtree(_pasta_staging() / importacao_id, ignore_errors=True)


def _contar_anexos_vivos() -> tuple[int, int]:
    arquivos = _anexos_do_disco(anexos.UPLOADS_DIR)
    return len(arquivos), sum(p.stat().st_size for p in arquivos)


def _relatorio(importacao_id: str, manifest: dict, resumo_origem: dict, pendentes: list[str],
               staging_anexos: Path, referenciados: list[str], avisos: list[str]) -> dict:
    vivo = db.connect()
    try:
        resumo_destino = _resumo(vivo)
        ultima_destino = (_migrations_aplicadas(vivo) or [None])[-1]
    finally:
        vivo.close()
    tabelas = []
    for nome in sorted(set(resumo_origem) | set(resumo_destino)):
        o = resumo_origem.get(nome, {"linhas": 0, "somas_cents": {}})
        d = resumo_destino.get(nome, {"linhas": 0, "somas_cents": {}})
        colunas = sorted(set(o["somas_cents"]) | set(d["somas_cents"]))
        tabelas.append({
            "nome": nome,
            "origem": o["linhas"],
            "destino": d["linhas"],
            "iguais": o == d,
            "somas_cents": {c: {"origem": o["somas_cents"].get(c), "destino": d["somas_cents"].get(c)} for c in colunas},
        })
    arquivos_origem = sorted(staging_anexos.iterdir()) if staging_anexos.is_dir() else []
    n_vivos, bytes_vivos = _contar_anexos_vivos()
    nomes_origem = {p.name for p in arquivos_origem}
    return {
        "importacao_id": importacao_id,
        "expira_em": datetime.fromtimestamp(time.time() + VALIDADE_IMPORTACAO_S, timezone.utc).isoformat(timespec="seconds"),
        "origem": {
            "versao_app": manifest["versao_app"],
            "criado_em": manifest["criado_em"],
            "ultima_migration": (manifest["schema"]["migrations"] or [None])[-1],
        },
        "destino": {"versao_app": VERSAO, "ultima_migration": ultima_destino},
        "migrations_a_aplicar": pendentes,
        "tabelas": tabelas,
        "anexos": {
            "origem": len(arquivos_origem),
            "bytes_origem": sum(p.stat().st_size for p in arquivos_origem),
            "destino": n_vivos,
            "bytes_destino": bytes_vivos,
            "referenciados_sem_arquivo": sorted(set(referenciados) - nomes_origem)[:MAXIMO_LISTADOS],
        },
        "substitui": {
            "tabelas_com_dados_no_destino": [t["nome"] for t in tabelas if t["destino"] > 0],
            "anexos_do_destino": n_vivos,
        },
        "identico": all(t["iguais"] for t in tabelas) and len(arquivos_origem) == n_vivos,
        "conferido": {
            "sha256_dos_arquivos": len(manifest["arquivos"]),
            "integrity_check": "ok",
            "foreign_key_check": "ok",
            "contagens_do_manifest": "ok",
        },
        "avisos": avisos,
    }


def _anexos_referenciados(conn: sqlite3.Connection) -> list[str]:
    nomes = [r[0] for r in conn.execute("SELECT caminho_arquivo FROM anexos")]
    for nome in nomes:
        if not isinstance(nome, str) or not _NOME_ANEXO.fullmatch(nome):
            raise ErroBackup("O banco do backup tem um anexo com caminho inválido")
    return nomes


def analisar(importacao_id: str) -> dict:
    """Valida o zip recebido em `preparar_importacao`, monta o staging e devolve o relatório.
    Não toca no banco nem nos anexos vivos. Qualquer recusa apaga o staging."""
    pasta = _id_valido(importacao_id)
    try:
        arquivo_zip = pasta / "entrada.zip"
        staging = pasta / "staging"
        try:
            zf = zipfile.ZipFile(arquivo_zip)
        except (zipfile.BadZipFile, OSError) as e:
            raise ErroBackup("O arquivo enviado não é um zip válido") from e
        with zf:
            entradas = _validar_entradas(zf)
            manifest = _ler_manifest(zf, entradas)
            # extraído (o zip já está no disco) + `aplicar.db` + cópia prévia do banco vivo; o VACUUM
            # do banco do staging grava uma cópia dele no diretório temporário
            extraido = sum(i.file_size for i in entradas.values())
            banco_zip = entradas[NOME_DB].file_size if NOME_DB in entradas else 0
            _exigir_espaco(extraido + banco_zip + _tamanho_banco_vivo(), "analisar o backup", temporario=banco_zip)
            for nome, info in entradas.items():
                if nome != NOME_MANIFEST:
                    _extrair(zf, info, staging, manifest["arquivos"][nome])
        arquivo_zip.unlink()

        staging_db = staging / NOME_DB
        aplicadas = _conferir_banco_extraido(staging_db, manifest)
        pendentes = sorted(set(_migrations_do_app()) - set(aplicadas))
        _preparar_staging(staging_db)

        conn = _abrir(staging_db, somente_leitura=True)
        try:
            resumo_origem = _resumo(conn)
            referenciados = _anexos_referenciados(conn)
        finally:
            conn.close()
        pasta_anexos = staging / PASTA_UPLOADS
        _conferir_colisoes(pasta_anexos)
        avisos: list[str] = []
        faltando = set(referenciados) - {p.name for p in _anexos_do_disco(pasta_anexos)}
        if faltando:
            avisos.append(f"{len(faltando)} anexo(s) do banco não estão no zip; esses registros ficarão sem arquivo")
        relatorio = _relatorio(importacao_id, manifest, resumo_origem, pendentes, pasta_anexos, referenciados, avisos)

        meta = {
            "criado_em": time.time(),
            "sha256_db": _sha256_de(staging_db),
            "anexos": {p.name: manifest["arquivos"][f"{PASTA_UPLOADS}/{p.name}"]["sha256"] for p in _anexos_do_disco(pasta_anexos)},
        }
        (pasta / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return relatorio
    except BaseException:
        shutil.rmtree(pasta, ignore_errors=True)
        raise


def _conferir_colisoes(pasta_anexos: Path) -> None:
    """Anexo do zip com o nome de um anexo vivo, mas outro conteúdo: o nome é o sha256, então
    isso só acontece com arquivo adulterado. Recusa antes de qualquer cópia."""
    for novo in _anexos_do_disco(pasta_anexos):
        vivo = anexos.UPLOADS_DIR / novo.name
        if vivo.is_file() and _sha256_de(vivo) != _sha256_de(novo):
            raise ErroBackup(f"O anexo {novo.name[:80]!r} do zip tem o mesmo nome de um anexo do app, com outro conteúdo")


# ---------- importar: aplicar ----------


def _reverificar(pasta: Path) -> dict:
    """O staging ficou no disco entre as duas etapas: reconfere tudo antes de usar."""
    try:
        meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ErroBackup("Importação não encontrada ou expirada; analise o zip de novo", 404) from e
    if time.time() - meta["criado_em"] > VALIDADE_IMPORTACAO_S:
        shutil.rmtree(pasta, ignore_errors=True)
        raise ErroBackup("A análise expirou; analise o zip de novo", 404)
    staging = pasta / "staging"
    if _sha256_de(staging / NOME_DB) != meta["sha256_db"]:
        raise ErroBackup("O banco em staging mudou desde a análise; analise o zip de novo", 409)
    em_disco = {p.name for p in _anexos_do_disco(staging / PASTA_UPLOADS)}
    if em_disco != set(meta["anexos"]):
        raise ErroBackup("Os anexos em staging mudaram desde a análise; analise o zip de novo", 409)
    for nome, sha in meta["anexos"].items():
        if _sha256_de(staging / PASTA_UPLOADS / nome) != sha:
            raise ErroBackup("Um anexo em staging mudou desde a análise; analise o zip de novo", 409)
    return meta


def _colunas(conn: sqlite3.Connection, esquema: str, tabela: str) -> list[str]:
    """Nomes das colunas de `tabela`; o INSERT casa por NOME, nunca por posição."""
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — esquema e tabela vêm de constantes
    nomes = [r[1] for r in conn.execute(f'PRAGMA {esquema}.table_info("{tabela}")')]
    if not nomes or not all(_IDENTIFICADOR.fullmatch(n) for n in nomes):
        raise ErroBackup("Tabela de acesso com colunas inesperadas", 500)
    return nomes


def _transferir_acesso(staging_db: Path) -> None:
    """Passa do banco vivo para o staging o que é do aparelho (sessões, passkeys, push) e as
    credenciais da `config`: quem importa continua logado, com a mesma senha e 2FA."""
    conn = _abrir(staging_db)
    try:
        conn.execute("ATTACH DATABASE ? AS vivo", (str(db.DB_PATH),))
        vivas = {r[0] for r in conn.execute("SELECT name FROM vivo.sqlite_master WHERE type = 'table'")}
        for tabela in TABELAS_DE_ACESSO:
            if tabela in vivas:
                colunas = ", ".join(f'"{c}"' for c in _colunas(conn, "vivo", tabela))
                # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela vem da constante TABELAS_DE_ACESSO
                conn.execute(f'DELETE FROM main."{tabela}"')
                # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — nome de tabela vem da constante TABELAS_DE_ACESSO
                # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query — tabela de TABELAS_DE_ACESSO; colunas validadas por _IDENTIFICADOR
                conn.execute(f'INSERT INTO main."{tabela}" ({colunas}) SELECT {colunas} FROM vivo."{tabela}"')
        # `perfil_*` só do zip não pode ficar: um `perfil_email` de terceiro passa a ser exigido no login.
        conn.execute("DELETE FROM main.config WHERE chave LIKE 'perfil\\_%' ESCAPE '\\'")
        marcas = ",".join("?" * len(CHAVES_SEGREDO))
        conn.execute(
            f"INSERT OR REPLACE INTO main.config (chave, valor) SELECT chave, valor FROM vivo.config "
            f"WHERE chave IN ({marcas}) OR chave LIKE ? ESCAPE '\\'",
            (*CHAVES_SEGREDO, PREFIXO_PERFIL.replace("_", "\\_") + "%"),
        )
        conn.commit()
        conn.execute("DETACH DATABASE vivo")
    finally:
        conn.close()


def _copiar_anexos(origem: Path, destino: Path) -> None:
    """Acrescenta os anexos novos aos vivos (nome = sha256, nunca sobrescreve conteúdo diferente).
    Um nome temporário + rename: cópia interrompida não deixa anexo pela metade."""
    destino.mkdir(parents=True, exist_ok=True)
    for arquivo in _anexos_do_disco(origem):
        alvo = destino / arquivo.name
        if alvo.exists():
            continue
        parcial = alvo.with_name(f".{alvo.name}.parcial")
        shutil.copyfile(arquivo, parcial)
        parcial.replace(alvo)


def _progresso_troca(status: int, restantes: int, total: int) -> None:
    """Gancho do passo a passo da troca (os testes o usam para interromper no meio)."""


def _trocar_banco(staging_db: Path) -> None:
    """Sobrescreve o banco vivo pelo do staging com a API de backup do SQLite. A transação de
    escrita do destino fica aberta entre os passos e só vira definitiva no último: exceção ou
    queda no meio desfaz tudo, e quem lê vê o banco antigo ou o novo, nunca uma mistura."""
    origem = sqlite3.connect(staging_db)
    try:
        destino = db.connect()
        try:
            origem.backup(destino, pages=PAGINAS_POR_PASSO, progress=_progresso_troca)
        finally:
            destino.close()
    finally:
        origem.close()


def _guardar_orfaos(carimbo: str, mantidos: set[str]) -> int:
    """Move para `backups/uploads-pre-importacao-<carimbo>/` os anexos vivos que o banco novo não
    usa. Mover (e não apagar) deixa o desfazer possível; falha aqui só deixa sobra no disco."""
    vivo = db.connect()
    try:
        referenciados = set(_anexos_referenciados(vivo))
    finally:
        vivo.close()
    pasta = _pasta_backups() / f"uploads-pre-importacao-{carimbo}"
    movidos = 0
    for arquivo in _anexos_do_disco(anexos.UPLOADS_DIR):
        if arquivo.name in mantidos or arquivo.name in referenciados:
            continue
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            shutil.move(str(arquivo), pasta / arquivo.name)
            movidos += 1
        except OSError:
            _log.warning("não consegui guardar o anexo órfão %s", arquivo.name)
    return movidos


_COPIA_DB = re.compile(r"pre-importacao-(\d{8}-\d{6})(?:-(\d+))?\.db")
_COPIA_PASTA = re.compile(r"uploads-pre-importacao-(\d{8}-\d{6})")


def _podar_copias(protegidos: frozenset[str] = frozenset()) -> int:
    """Depois de uma importação que deu certo, só as `COPIAS_MANTIDAS` mais recentes de
    `pre-importacao-*.db` e de `uploads-pre-importacao-*` ficam. A ordem é a do CARIMBO no nome
    (o mtime é falsificável: arquivo com data no futuro empurraria a cópia nova para a poda) e o
    que está em `protegidos` (a cópia devolvida e a pasta de anexos desta importação) nunca é
    apagado. Só toca em nomes no formato exato. Devolve quantas apagou."""
    raiz = _pasta_backups()
    apagadas = 0
    for padrao, eh_pasta in ((_COPIA_DB, False), (_COPIA_PASTA, True)):
        try:
            itens = []
            for p in raiz.iterdir():
                m = padrao.fullmatch(p.name)
                if m and p.is_dir() == eh_pasta:
                    itens.append(((m.group(1), int(m.group(2) or 0) if padrao is _COPIA_DB else 0), p))
            itens.sort(key=lambda item: item[0])
        except OSError:
            continue
        for _, velho in itens[:-COPIAS_MANTIDAS]:
            if velho.name in protegidos:
                continue
            try:
                shutil.rmtree(velho) if eh_pasta else velho.unlink()
                apagadas += 1
            except OSError:
                _log.warning("não consegui apagar a cópia antiga %s", velho.name)
    return apagadas


def aplicar(importacao_id: str) -> dict:
    """Troca banco e anexos pelos do staging analisado. Ordem pensada para que a falha em
    qualquer ponto deixe o banco antigo como estava: cópia de segurança, anexos novos (só
    acrescentam), e por último a troca atômica do banco. Do início da cópia até os anexos órfãos
    guardados, as rotas de escrita do app devolvem 503 (`em_troca`): escrita nesse intervalo seria
    perdida pela troca."""
    pasta = _id_valido(importacao_id)
    meta = _reverificar(pasta)
    staging = pasta / "staging"
    novos = [p for p in _anexos_do_disco(staging / PASTA_UPLOADS) if not (anexos.UPLOADS_DIR / p.name).exists()]
    # `aplicar.db` + a troca (o banco novo inteiro passa pelo WAL do destino) + cópia prévia + anexos novos
    _exigir_espaco(
        2 * (staging / NOME_DB).stat().st_size + _tamanho_banco_vivo() + sum(p.stat().st_size for p in novos),
        "aplicar a importação",
    )
    carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
    with _troca_em_andamento():
        try:
            _pasta_backups().mkdir(parents=True, exist_ok=True)
            copia = _pasta_backups() / f"pre-importacao-{carimbo}.db"
            n = 1
            while copia.exists():
                copia = copia.with_name(f"pre-importacao-{carimbo}-{n}.db")
                n += 1
            parcial = copia.with_name(copia.name + ".parcial")
            _copiar_banco(db.DB_PATH, parcial)
            parcial.replace(copia)  # cópia interrompida não conta como backup

            # Trabalha numa cópia do banco do staging: se algo falhar, a análise segue válida.
            trabalho = pasta / "aplicar.db"
            shutil.copyfile(staging / NOME_DB, trabalho)
            _transferir_acesso(trabalho)
            _copiar_anexos(staging / PASTA_UPLOADS, anexos.UPLOADS_DIR)
            _trocar_banco(trabalho)
        except ErroBackup:
            raise
        except Exception as e:
            _log.warning("importação falhou: %s", type(e).__name__)
            raise ErroBackup("A importação falhou e os dados do app foram mantidos como estavam", 500) from e
        guardados = _guardar_orfaos(carimbo, set(meta["anexos"]))

    vivo = db.connect()
    try:
        resumo = _resumo(vivo)
    finally:
        vivo.close()
    n_vivos, _ = _contar_anexos_vivos()
    shutil.rmtree(pasta, ignore_errors=True)
    return {
        "aplicado": True,
        "copia_de_seguranca": copia.name,
        "tabelas": {nome: dado["linhas"] for nome, dado in resumo.items()},
        "anexos": n_vivos,
        "anexos_guardados_na_copia": guardados,
        "copias_antigas_apagadas": _podar_copias(frozenset((copia.name, f"uploads-pre-importacao-{carimbo}"))),
    }
