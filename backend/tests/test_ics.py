"""ics.py e a rota pública do feed: o calendário que o dono assina no celular.

O feed é público e protegido só pelo token na URL, então tem de (1) ser RFC 5545
válido para os clientes de calendário aceitarem e (2) nunca responder a token
errado ou antigo. A data é fixada por monkeypatch em `ics.hoje` (gerar_feed não
recebe a data); o DTSTAMP vem do relógio real e por isso só o formato é afirmado.
"""

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import ics
from app.db import connect
from app.main import app

from .conftest import limpar_movimento

HOJE = date(2026, 8, 15)


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    limpar_movimento(conn)
    conn.close()


@pytest.fixture
def relogio(monkeypatch):
    monkeypatch.setattr(ics, "hoje", lambda: HOJE)


@pytest.fixture
def publico():
    """Cliente genuinamente anônimo.

    `autenticado` e `cliente` são o MESMO objeto (o login grava o Authorization
    nele), então pedir o feed por qualquer um dos dois não provaria que a rota é
    pública. Este é um TestClient novo contra o mesmo app e o mesmo banco.
    """
    with TestClient(app) as c:
        assert "Authorization" not in c.headers
        assert len(c.cookies) == 0
        yield c


def conta_fixa(db, nome: str = "Internet", valor: int = 12000, dia: int = 10, lembrete: int = 3,
               ativa: int = 1) -> int:
    cur = db.execute(
        "INSERT INTO contas_fixas (nome, dia_vencimento, valor_estimado_cents, lembrete_dias_antes, ativa) "
        "VALUES (?, ?, ?, ?, ?)",
        (nome, dia, valor, lembrete, ativa),
    )
    db.commit()
    return cur.lastrowid


def meta(db, nome: str, prazo: str, ativa: int = 1) -> int:
    cur = db.execute(
        "INSERT INTO metas (nome, valor_total_cents, prazo, ativa) VALUES (?, ?, ?, ?)",
        (nome, 500000, prazo, ativa),
    )
    db.commit()
    return cur.lastrowid


def desdobrar(feed: str) -> str:
    """Desfaz a dobra de linha (RFC 5545 §3.1): CRLF + espaço some."""
    return feed.replace("\r\n ", "")


def eventos(feed: str) -> dict[str, str]:
    """Bloco de cada VEVENT, indexado pelo UID."""
    out = {}
    for bloco in re.findall(r"BEGIN:VEVENT\r\n.*?END:VEVENT", desdobrar(feed), flags=re.S):
        uid = re.search(r"^UID:(.*)$", bloco, flags=re.M).group(1).strip()
        out[uid] = bloco
    return out


# --- gerar_feed -------------------------------------------------------------


def test_estrutura_do_calendario(db, relogio):
    feed = ics.gerar_feed(db)

    assert feed.startswith("BEGIN:VCALENDAR\r\n")
    assert feed.endswith("END:VCALENDAR\r\n")
    assert "VERSION:2.0" in feed.split("\r\n")
    assert "X-WR-CALNAME:FinControl" in feed.split("\r\n")
    assert "\n" not in feed.replace("\r\n", "")


def test_conta_fixa_ativa_gera_um_evento_por_competencia(db, relogio):
    cid = conta_fixa(db, dia=10)

    feed = ics.gerar_feed(db)
    evs = eventos(feed)

    assert feed.count("BEGIN:VEVENT") == 7
    esperados = {f"fixa-{cid}-{c}@fincontrol" for c in
                 ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02"]}
    assert set(evs) == esperados
    ago = evs[f"fixa-{cid}-2026-08@fincontrol"]
    assert "DTSTART;VALUE=DATE:20260810" in ago
    assert "DTEND;VALUE=DATE:20260811" in ago
    assert re.search(r"DTSTAMP:\d{8}T\d{6}Z", ago)


def test_o_dia_de_vencimento_31_cai_no_ultimo_dia_do_mes_curto(db, relogio):
    cid = conta_fixa(db, dia=31)

    ev = eventos(ics.gerar_feed(db))[f"fixa-{cid}-2026-09@fincontrol"]

    assert "DTSTART;VALUE=DATE:20260930" in ev
    assert "DTEND;VALUE=DATE:20261001" in ev


def test_o_alarme_so_existe_para_conta_nao_paga_com_lembrete(db, relogio):
    com = conta_fixa(db, nome="Com lembrete", lembrete=3)
    sem = conta_fixa(db, nome="Sem lembrete", lembrete=0)

    evs = eventos(ics.gerar_feed(db))

    assert "TRIGGER:-P3D" in evs[f"fixa-{com}-2026-08@fincontrol"]
    assert "BEGIN:VALARM" in evs[f"fixa-{com}-2026-08@fincontrol"]
    assert "VALARM" not in evs[f"fixa-{sem}-2026-08@fincontrol"]


def test_conta_paga_ganha_check_no_resumo_e_perde_o_alarme(db, relogio):
    cid = conta_fixa(db, nome="Luz", lembrete=3)
    db.execute(
        "INSERT INTO lancamentos_fixos (conta_fixa_id, competencia, valor_cents, data_pagamento) VALUES (?, ?, ?, ?)",
        (cid, "2026-09", 12000, "2026-09-08"),
    )
    db.commit()

    evs = eventos(ics.gerar_feed(db))
    paga = evs[f"fixa-{cid}-2026-09@fincontrol"]
    aberta = evs[f"fixa-{cid}-2026-10@fincontrol"]

    assert re.search(r"^SUMMARY:✅ Luz", paga, flags=re.M)
    assert "VALARM" not in paga
    assert "pago" in paga
    assert "✅" not in aberta
    assert "TRIGGER:-P3D" in aberta


def test_conta_inativa_fica_fora_do_feed(db, relogio):
    cid = conta_fixa(db, ativa=0)

    feed = ics.gerar_feed(db)

    assert feed.count("BEGIN:VEVENT") == 0
    assert f"fixa-{cid}-" not in feed


def test_meta_ativa_vira_evento_com_alarme_de_7_dias(db, relogio):
    mid = meta(db, "Viagem", "2026-12-20")
    meta(db, "Meta arquivada", "2026-12-21", ativa=0)

    evs = eventos(ics.gerar_feed(db))

    assert set(evs) == {f"meta-{mid}@fincontrol"}
    ev = evs[f"meta-{mid}@fincontrol"]
    assert "DTSTART;VALUE=DATE:20261220" in ev
    assert "TRIGGER:-P7D" in ev
    assert "Viagem" in ev


def test_meta_com_prazo_invalido_e_pulada_sem_derrubar_o_feed(db, relogio):
    meta(db, "Prazo quebrado", "amanhã")
    ok = meta(db, "Prazo bom", "2026-11-01")

    evs = eventos(ics.gerar_feed(db))

    assert set(evs) == {f"meta-{ok}@fincontrol"}


def test_escape_rfc5545_no_resumo(db, relogio):
    cid = conta_fixa(db, nome="Internet, fibra; ótima")
    cid2 = conta_fixa(db, nome="Barra\\invertida\nquebra")

    evs = eventos(ics.gerar_feed(db))

    r1 = re.search(r"^SUMMARY:(.*?)\r?$", evs[f"fixa-{cid}-2026-08@fincontrol"], flags=re.M).group(1)
    r2 = re.search(r"^SUMMARY:(.*?)\r?$", evs[f"fixa-{cid2}-2026-08@fincontrol"], flags=re.M).group(1)
    assert r1.startswith("Internet\\, fibra\\; ótima")
    assert r2.startswith("Barra\\\\invertida\\nquebra")


def test_nenhuma_linha_fisica_passa_de_75_octetos(db, relogio):
    nome = "Assinatura 🎬 de streaming com nome muito comprido e acentuação: são João, coração, ação e emoção " * 2
    cid = conta_fixa(db, nome=nome)

    feed = ics.gerar_feed(db)
    linhas = feed.split("\r\n")

    assert linhas[-1] == ""
    assert max(len(l.encode("utf-8")) for l in linhas) <= 75
    assert any(l.startswith(" ") for l in linhas)
    # a dobra não perde conteúdo: desdobrado, o nome inteiro está lá
    assert nome.replace(",", "\\,").replace(";", "\\;") in desdobrar(feed)
    assert f"fixa-{cid}-2026-08@fincontrol" in feed


def test_dtstamp_tem_o_formato_de_utc_com_z(db, relogio):
    conta_fixa(db)

    selos = re.findall(r"^DTSTAMP:(.*?)\r?$", ics.gerar_feed(db), flags=re.M)

    assert len(selos) == 7
    assert all(re.fullmatch(r"\d{8}T\d{6}Z", s) for s in selos)


def test_compromisso_aberto_vira_evento_e_sem_data_fica_fora(db, relogio):
    db.execute(
        "INSERT INTO compromissos (nome, credor, valor_total_cents, data_limite, lembrete_dias_antes) "
        "VALUES (?, ?, ?, ?, ?)",
        ("IPVA", "Detran", 100000, "2026-09-30", 5),
    )
    cid = db.execute("SELECT id FROM compromissos WHERE nome = ?", ("IPVA",)).fetchone()["id"]
    db.execute("INSERT INTO compromissos (nome, valor_total_cents, data_limite) VALUES (?, ?, ?)",
               ("Sem prazo", 1000, None))
    db.commit()

    evs = eventos(ics.gerar_feed(db))

    assert set(evs) == {f"compromisso-{cid}@fincontrol"}
    assert "TRIGGER:-P5D" in evs[f"compromisso-{cid}@fincontrol"]
    assert "DTSTART;VALUE=DATE:20260930" in evs[f"compromisso-{cid}@fincontrol"]


# --- rota pública por token -------------------------------------------------


def test_o_feed_publico_responde_com_o_token_a_quem_nao_esta_logado(autenticado, publico, db):
    conta_fixa(db)
    r = autenticado.get("/api/calendario")
    assert r.status_code == 200, r.text
    caminho = r.json()["caminho"]
    assert re.fullmatch(r"/calendar/[\w-]+\.ics", caminho)

    # o cliente é anônimo de verdade: a rota protegida o barra...
    assert publico.get("/api/calendario").status_code == 401
    # ...e o feed por token não.
    feed = publico.get(caminho)

    assert feed.status_code == 200
    assert "text/calendar" in feed.headers["content-type"]
    assert "charset=utf-8" in feed.headers["content-type"]
    assert "no-store" in feed.headers["cache-control"]
    assert "private" in feed.headers["cache-control"]
    assert feed.text.startswith("BEGIN:VCALENDAR")


def test_token_errado_e_404(publico):
    r = publico.get("/calendar/token-inexistente.ics")

    assert r.status_code == 404
    assert "Feed não encontrado" in r.json()["detail"]


def test_token_nao_ascii_e_404_e_nao_500(autenticado, publico):
    assert autenticado.get("/api/calendario").status_code == 200

    assert publico.get("/calendar/tókén.ics").status_code == 404


def test_regenerar_invalida_o_token_antigo(autenticado, publico):
    antigo = autenticado.get("/api/calendario").json()["caminho"]
    assert publico.get(antigo).status_code == 200

    r = autenticado.post("/api/calendario/regenerar")
    assert r.status_code == 200, r.text
    novo = r.json()["caminho"]

    assert novo != antigo
    assert publico.get(antigo).status_code == 404
    assert publico.get(novo).status_code == 200


MENSAGEM_429 = "Muitas tentativas. Aguarde um minuto e tente de novo."


def test_feed_publico_acima_do_limite_vira_429(publico, limiter_ligado):
    """10/minuto por IP; o 404 de token errado também conta (é o que um chute de token produz)."""
    for i in range(10):
        r = publico.get("/calendar/token-inexistente.ics")
        assert r.status_code == 404, f"chamada {i + 1}: {r.status_code}"

    r = publico.get("/calendar/token-inexistente.ics")

    assert r.status_code == 429
    assert r.json() == {"detail": MENSAGEM_429}
    assert r.headers["Retry-After"] == "60"
