import os
import re
import sqlite3
from pathlib import Path

from .util import normalizar_busca

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("FINCONTROL_DATA", BASE_DIR / "data"))
DB_PATH = DATA_DIR / "fincontrol.db"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: cada requisição tem sua própria conexão, mas o FastAPI
    # pode criar/encerrar o generator de dependência em threads diferentes do handler.
    # A conexão nunca é usada concorrentemente (uma requisição por vez), então é seguro.
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")  # espera locks (writes concorrentes) em vez de falhar
    # `norm(x)` deixa o LIKE da busca insensível a acento e caixa — o do SQLite
    # sozinho só dobra caixa em ASCII. Ver util.normalizar_busca.
    # deterministic=True: mesma entrada, mesma saída — permite ao SQLite usá-la
    # em índices e views, e evita reavaliações desnecessárias.
    conn.create_function("norm", 1, normalizar_busca, deterministic=True)
    return conn


def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# Script que pede FKs desligadas (rebuild de tabela-pai, como a 016): só o comando no
# início da linha (menção em comentário `--` não conta) e com qualquer valor falso
# que o SQLite aceita (OFF, 0, FALSE, NO, com ou sem aspas).
_FK_OFF = re.compile(r"^\s*PRAGMA\s+foreign_keys\s*=\s*['\"]?(off|0|false|no)\b", re.IGNORECASE | re.MULTILINE)


# Tabelas que um script cria, apaga, renomeia ou altera: o nome logo depois de
# CREATE/DROP/ALTER TABLE, INSERT INTO, REPLACE INTO, DELETE FROM e UPDATE (e o
# destino de um RENAME TO). Aspas (", `, [ ], ') e prefixo `main.` (também citado) são aceitos.
_NOME = r"""(?:["`\[']?main["`\]']?\s*\.\s*)?["`\[']?(\w+)["`\]']?"""
_TABELAS_DO_SCRIPT = re.compile(
    rf"""\b(?:
        CREATE\s+(?:TEMP(?:ORARY)?\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?
      | DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?
      | ALTER\s+TABLE\s+
      | INSERT\s+(?:OR\s+\w+\s+)?INTO\s+
      | REPLACE\s+INTO\s+
      | DELETE\s+FROM\s+
      | UPDATE\s+(?:OR\s+\w+\s+)?
      | RENAME\s+TO\s+
    ){_NOME}""",
    re.IGNORECASE | re.VERBOSE,
)
_COMENTARIOS_SQL = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)


def _tabelas_a_conferir(conn: sqlite3.Connection, script: str) -> tuple[set[str], set[str]]:
    """(tabelas existentes que o script mexe, tabelas só-filhas: têm FK para uma mexida).

    `pragma_foreign_key_check(t)` confere as linhas de `t` contra os pais dela. Num rebuild
    do pai o órfão aparece nos filhos (que a migration nem toca), então eles entram também.
    """
    citadas = {m.group(1).lower() for m in _TABELAS_DO_SCRIPT.finditer(_COMENTARIOS_SQL.sub(" ", script))}
    existentes = [
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    ]
    mexidas = {t for t in existentes if t.lower() in citadas}
    filhas = {
        t
        for t in existentes
        if t not in mexidas
        and any(fk[0].lower() in {m.lower() for m in mexidas}
                for fk in conn.execute('SELECT "table" FROM pragma_foreign_key_list(?)', (t,)))
    }
    return mexidas, filhas


def _conferir_orfaos(conn: sqlite3.Connection, migration: str, script: str) -> None:
    """Levanta IntegrityError (em português, sem dados do usuário) se a migration deixou órfãos.

    Tabela que a migration mexe: todas as FKs dela. Tabela só-filha: só as linhas cujo pai é
    uma tabela mexida; um órfão antigo para outro pai não é culpa (nem assunto) da migration.
    """
    mexidas, filhas = _tabelas_a_conferir(conn, script)
    pais_mexidos = {t.lower() for t in mexidas}
    por_par: dict[tuple[str, str], int] = {}
    for tabela in sorted(mexidas | filhas):
        for linha in conn.execute("SELECT * FROM pragma_foreign_key_check(?)", (tabela,)):
            if tabela in filhas and linha[2].lower() not in pais_mexidos:
                continue
            par = (linha[0], linha[2])
            por_par[par] = por_par.get(par, 0) + 1
    if not por_par:
        return
    exemplos = "; ".join(f"{filha} -> {pai}: {n} linha(s)" for (filha, pai), n in list(por_par.items())[:5])
    if len(por_par) > 5:
        exemplos += f"; e mais {len(por_par) - 5} relação(ões)"
    raise sqlite3.IntegrityError(
        f"A migração {migration} deixaria registros órfãos (chave estrangeira sem o registro "
        f"de origem): {exemplos}. A migração foi desfeita e o banco ficou como estava; "
        f"restaure a cópia de antes da migração (pasta backups) ou procure o suporte."
    )


def migrate() -> None:
    """Aplica as migrations pendentes, cada uma numa transação só.

    A migration e a sua linha em `schema_migrations` entram juntas ou não entram:
    erro ou app fechado no meio não deixa o banco pela metade, e a próxima abertura
    roda a migration de novo do zero. Por isso nenhuma migration pode abrir ou fechar
    a própria transação (BEGIN/COMMIT/SAVEPOINT/VACUUM).
    """
    conn = connect()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " nome TEXT PRIMARY KEY,"
            " aplicada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.commit()
        aplicadas = {r["nome"] for r in conn.execute("SELECT nome FROM schema_migrations")}
        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if sql_file.name in aplicadas:
                continue
            script = sql_file.read_text(encoding="utf-8")
            # Dentro de uma transação, `PRAGMA foreign_keys` não faz nada (doc do
            # SQLite): o OFF do script viraria no-op e, no rebuild da 016, o DROP de
            # `compromissos` levaria junto os pagamentos de `lancamentos_variaveis`.
            # Então desligamos na conexão antes do BEGIN — só para quem pede, as
            # outras continuam rodando com as FKs ligadas, como sempre.
            fk_off = bool(_FK_OFF.search(script))
            if fk_off:
                conn.execute("PRAGMA foreign_keys=OFF")
            try:
                # O BEGIN vai no próprio script: `executescript` faz COMMIT do que
                # estiver pendente antes de começar, então um BEGIN separado não valeria.
                conn.executescript("BEGIN IMMEDIATE;\n" + script)
                if fk_off:
                    # Com as FKs desligadas o rebuild não é conferido pelo SQLite:
                    # checa antes do COMMIT, e um órfão derruba a migration inteira
                    # (rollback abaixo) em vez de ficar no banco para sempre. Só as
                    # tabelas que a migration mexe (e as que apontam para elas): um
                    # órfão antigo e alheio a ela não pode derrubar o boot.
                    _conferir_orfaos(conn, sql_file.name, script)
                conn.execute("INSERT INTO schema_migrations (nome) VALUES (?)", (sql_file.name,))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.rollback()
                raise
            finally:
                if fk_off:
                    conn.execute("PRAGMA foreign_keys=ON")
    finally:
        conn.close()
