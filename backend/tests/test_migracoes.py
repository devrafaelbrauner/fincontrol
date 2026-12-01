"""`db.migrate()`: cada migration roda inteira numa transação, ou não roda.

Antes, `executescript` gravava comando a comando: uma migration que parava no meio
deixava tabelas e linhas sem registro em `schema_migrations`, e a abertura seguinte
falhava para sempre ("table b already exists"). Aqui cada teste usa um banco e um
diretório de migrations próprios (sintéticas), fora do banco compartilhado da suíte.
"""

import sqlite3

import pytest

from app import db

REBUILD_PAI = """
PRAGMA foreign_keys=OFF;
CREATE TABLE pai_novo (id INTEGER PRIMARY KEY, nome TEXT);
INSERT INTO pai_novo (id, nome) SELECT id, nome FROM pai;
DROP TABLE pai;
ALTER TABLE pai_novo RENAME TO pai;
PRAGMA foreign_keys=ON;
"""


@pytest.fixture
def banco(tmp_path, monkeypatch):
    """Banco vazio e diretório de migrations vazio só deste teste."""
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    monkeypatch.setattr(db, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "data" / "fincontrol.db")
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)
    return migrations


def _tabelas() -> set[str]:
    conn = db.connect()
    try:
        return {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def _registradas() -> list[str]:
    conn = db.connect()
    try:
        return [r["nome"] for r in conn.execute("SELECT nome FROM schema_migrations ORDER BY nome")]
    finally:
        conn.close()


def _pai_e_filhos(migrations):
    (migrations / "001_pai_filho.sql").write_text(
        "CREATE TABLE pai (id INTEGER PRIMARY KEY, nome TEXT NOT NULL);\n"
        "CREATE TABLE filho (id INTEGER PRIMARY KEY,"
        " pai_id INTEGER REFERENCES pai(id) ON DELETE CASCADE);\n"
        "INSERT INTO pai (id, nome) VALUES (1, 'um'), (2, 'dois');\n"
        "INSERT INTO filho (id, pai_id) VALUES (10, 1), (11, 1), (20, 2);\n",
        encoding="utf-8",
    )


def test_migration_que_falha_no_meio_nao_deixa_nada_e_roda_depois_de_corrigida(banco):
    (banco / "001_ok.sql").write_text("CREATE TABLE a (x INTEGER);\n", encoding="utf-8")
    quebrada = banco / "002_quebra.sql"
    quebrada.write_text(
        "CREATE TABLE b (x INTEGER);\n"
        "INSERT INTO b VALUES (1);\n"
        "ISTO NAO E SQL;\n",
        encoding="utf-8",
    )

    with pytest.raises(sqlite3.OperationalError):
        db.migrate()

    # A 001 ficou aplicada e registrada; da 002 não sobra tabela, linha nem registro.
    assert "a" in _tabelas()
    assert "b" not in _tabelas()
    assert _registradas() == ["001_ok.sql"]

    quebrada.write_text(
        "CREATE TABLE b (x INTEGER);\n"
        "INSERT INTO b VALUES (1);\n",
        encoding="utf-8",
    )
    db.migrate()
    db.migrate()

    conn = db.connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM b").fetchone()[0] == 1
    finally:
        conn.close()
    assert _registradas() == ["001_ok.sql", "002_quebra.sql"]


@pytest.mark.parametrize("pragma", ["PRAGMA foreign_keys=OFF;", "pragma foreign_keys = 0;"])
def test_rebuild_com_foreign_keys_off_preserva_filhos_e_religa_fks(banco, pragma):
    _pai_e_filhos(banco)
    (banco / "002_rebuild.sql").write_text(
        REBUILD_PAI.replace("PRAGMA foreign_keys=OFF;", pragma), encoding="utf-8"
    )
    # Roda na mesma conexão do rebuild: o CASCADE só apaga o filho 20 se o `finally`
    # religou as FKs depois da 002.
    (banco / "003_apaga_pai.sql").write_text("DELETE FROM pai WHERE id = 2;\n", encoding="utf-8")

    db.migrate()

    conn = db.connect()
    try:
        # Com as FKs ligadas na transação, o DROP do pai teria levado os filhos (CASCADE).
        assert [r["id"] for r in conn.execute("SELECT id FROM filho ORDER BY id")] == [10, 11]
        assert [r["nome"] for r in conn.execute("SELECT nome FROM pai ORDER BY id")] == ["um"]
        # O REFERENCES do filho continua no nome que a tabela reconstruída volta a ter.
        assert [r["table"] for r in conn.execute("PRAGMA foreign_key_list(filho)")] == ["pai"]
    finally:
        conn.close()
    assert _registradas() == ["001_pai_filho.sql", "002_rebuild.sql", "003_apaga_pai.sql"]


def test_rebuild_que_deixa_orfao_falha_e_faz_rollback_inteiro(banco):
    _pai_e_filhos(banco)
    # Rebuild que "esquece" o pai 2: o filho 20 fica órfão e, com as FKs desligadas,
    # o SQLite não reclama sozinho. O foreign_key_check antes do COMMIT tem de pegar.
    (banco / "002_rebuild_ruim.sql").write_text(
        REBUILD_PAI.replace("SELECT id, nome FROM pai;", "SELECT id, nome FROM pai WHERE id = 1;"),
        encoding="utf-8",
    )

    with pytest.raises(sqlite3.IntegrityError, match="002_rebuild_ruim.sql"):
        db.migrate()

    # Rollback total: pai original intacto, tabela nova não existe, sem registro.
    conn = db.connect()
    try:
        assert [r["id"] for r in conn.execute("SELECT id FROM pai ORDER BY id")] == [1, 2]
        assert [r["id"] for r in conn.execute("SELECT id FROM filho ORDER BY id")] == [10, 11, 20]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()
    assert "pai_novo" not in _tabelas()
    assert _registradas() == ["001_pai_filho.sql"]


def _orfao_antigo_em_tabela_alheia(migrations):
    """001 com pai/filho e uma tabela sem relação com o rebuild, já com um órfão dentro."""
    _pai_e_filhos(migrations)
    (migrations / "001b_alheia.sql").write_text(
        "CREATE TABLE outro (id INTEGER PRIMARY KEY);\n"
        "CREATE TABLE solto (id INTEGER PRIMARY KEY, outro_id INTEGER REFERENCES outro(id));\n",
        encoding="utf-8",
    )
    db.migrate()
    conn = db.connect()
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("INSERT INTO solto (id, outro_id) VALUES (1, 999)")
        conn.commit()
        assert len(conn.execute("PRAGMA foreign_key_check").fetchall()) == 1
    finally:
        conn.close()


def test_orfao_antigo_em_outra_tabela_nao_bloqueia_o_rebuild(banco):
    _orfao_antigo_em_tabela_alheia(banco)
    (banco / "002_rebuild.sql").write_text(REBUILD_PAI, encoding="utf-8")

    db.migrate()

    assert _registradas() == ["001_pai_filho.sql", "001b_alheia.sql", "002_rebuild.sql"]
    conn = db.connect()
    try:
        assert [r["id"] for r in conn.execute("SELECT id FROM filho ORDER BY id")] == [10, 11, 20]
        # O órfão antigo continua lá, intocado: a migration não é dona dele.
        assert conn.execute("SELECT outro_id FROM solto").fetchone()[0] == 999
    finally:
        conn.close()


# (como citar uma tabela, como citar o destino de um RENAME TO — que não aceita `main.`)
_GRAFIAS = [
    (lambda n: n, lambda n: n),
    (lambda n: f'"{n}"', lambda n: f'"{n}"'),
    (lambda n: f"`{n}`", lambda n: f"`{n}`"),
    (lambda n: f"[{n}]", lambda n: f"[{n}]"),
    (lambda n: f"'{n}'", lambda n: f"'{n}'"),
    (lambda n: f"main.{n}", lambda n: n),
    (lambda n: f'"main"."{n}"', lambda n: f'"{n}"'),
]


@pytest.mark.parametrize(("citar", "citar_destino"), _GRAFIAS)
def test_orfao_criado_pela_migration_bloqueia_mesmo_com_orfao_antigo_alheio(banco, citar, citar_destino):
    _orfao_antigo_em_tabela_alheia(banco)
    ruim = REBUILD_PAI.replace("SELECT id, nome FROM pai;", "SELECT id, nome FROM pai WHERE id = 1;")
    ruim = ruim.replace("RENAME TO pai;", f"RENAME TO {citar_destino('pai')};")
    ruim = ruim.replace("TABLE pai;", f"TABLE {citar('pai')};")
    for nome in ("pai_novo",):
        ruim = ruim.replace(f" {nome} ", f" {citar(nome)} ")
    ruim = ruim.replace("FROM pai WHERE", f"FROM {citar('pai')} WHERE")
    (banco / "002_rebuild_ruim.sql").write_text(ruim, encoding="utf-8")

    with pytest.raises(sqlite3.IntegrityError) as erro:
        db.migrate()

    mensagem = str(erro.value)
    assert "002_rebuild_ruim.sql" in mensagem
    assert "filho -> pai: 1 linha(s)" in mensagem  # só o que a migration criou, sem ids de linha
    assert "solto" not in mensagem
    assert _registradas() == ["001_pai_filho.sql", "001b_alheia.sql"]
    assert "pai_novo" not in _tabelas()


def _neto_com_orfao(migrations, coluna):
    """`neto` é filha de `pai` (mexido pelo rebuild) e de `outro` (que o rebuild não toca)."""
    _pai_e_filhos(migrations)
    (migrations / "001b_neto.sql").write_text(
        "CREATE TABLE outro (id INTEGER PRIMARY KEY);\n"
        "CREATE TABLE neto (id INTEGER PRIMARY KEY,"
        " pai_id INTEGER REFERENCES pai(id), outro_id INTEGER REFERENCES outro(id));\n",
        encoding="utf-8",
    )
    db.migrate()
    conn = db.connect()
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(f"INSERT INTO neto (id, {coluna}) VALUES (1, 999)")
        conn.commit()
    finally:
        conn.close()


def test_orfao_antigo_de_filha_para_tabela_nao_mexida_nao_bloqueia(banco):
    _neto_com_orfao(banco, "outro_id")
    (banco / "002_rebuild.sql").write_text(REBUILD_PAI, encoding="utf-8")

    db.migrate()

    assert _registradas()[-1] == "002_rebuild.sql"


def test_orfao_antigo_de_filha_para_tabela_mexida_continua_bloqueando(banco):
    # Decisão: com o pai reconstruído, a migration confere quem aponta para ele, inclusive o
    # que já estava órfão (não há como saber se foi ela quem quebrou; o banco fica como estava).
    _neto_com_orfao(banco, "pai_id")
    (banco / "002_rebuild.sql").write_text(REBUILD_PAI, encoding="utf-8")

    with pytest.raises(sqlite3.IntegrityError, match=r"neto -> pai: 1 linha\(s\)"):
        db.migrate()

    assert "002_rebuild.sql" not in _registradas()


def test_pragma_so_em_comentario_roda_com_fks_ligadas(banco):
    _pai_e_filhos(banco)
    (banco / "002_apaga_pai.sql").write_text(
        "-- aqui não precisa de PRAGMA foreign_keys=OFF\n"
        "DELETE FROM pai WHERE id = 2;\n",
        encoding="utf-8",
    )

    db.migrate()

    conn = db.connect()
    try:
        # O CASCADE apagou o filho 20: as FKs não foram desligadas pelo comentário.
        assert [r["id"] for r in conn.execute("SELECT id FROM filho ORDER BY id")] == [10, 11]
    finally:
        conn.close()


class _SemFechar:
    """Repassa tudo à conexão real, menos o `close()` — para olhar a conexão do migrate() depois."""

    def __init__(self, conn):
        self.conn = conn

    def __getattr__(self, nome):
        return getattr(self.conn, nome)

    def close(self):
        pass


def test_rebuild_que_falha_no_meio_mantem_pai_e_filhos(banco, monkeypatch):
    _pai_e_filhos(banco)
    db.migrate()
    (banco / "002_rebuild.sql").write_text(
        REBUILD_PAI.replace("ALTER TABLE pai_novo RENAME TO pai;", "ISTO NAO E SQL;"),
        encoding="utf-8",
    )
    connect_real = db.connect
    abertas = []
    monkeypatch.setattr(db, "connect", lambda: abertas.append(_SemFechar(connect_real())) or abertas[-1])

    with pytest.raises(sqlite3.OperationalError):
        db.migrate()

    # A mesma conexão em que a 002 falhou voltou a ter as FKs ligadas (o `finally`).
    (usada,) = abertas
    assert usada.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert not usada.conn.in_transaction
    usada.conn.close()
    monkeypatch.setattr(db, "connect", connect_real)

    conn = db.connect()
    try:
        assert [r["nome"] for r in conn.execute("SELECT nome FROM pai ORDER BY id")] == ["um", "dois"]
        assert [r["id"] for r in conn.execute("SELECT id FROM filho ORDER BY id")] == [10, 11, 20]
        assert "pai_novo" not in _tabelas()
    finally:
        conn.close()
    assert _registradas() == ["001_pai_filho.sql"]


def test_migrations_reais_aplicam_do_zero_e_sao_idempotentes(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "fincontrol.db")
    reais = sorted(p.name for p in db.MIGRATIONS_DIR.glob("*.sql"))

    db.migrate()
    assert _registradas() == reais

    db.migrate()
    assert _registradas() == reais
