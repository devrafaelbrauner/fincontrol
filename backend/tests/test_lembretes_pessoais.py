"""Lembretes pessoais: CRUD, conclusão, repetição e reabertura."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier, BrokenBarrierError

import pytest

from app.db import connect
from app.routers import lembretes_pessoais
from tests.conftest import limpar_movimento

URL = "/api/lembretes"


@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr("app.routers.lembretes_pessoais.hoje", lambda: date(2026, 1, 5))


def criar(autenticado, **campos):
    r = autenticado.post(URL, json={"titulo": "Regar as plantas"} | campos)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def editar(autenticado, lid, _headers=None, **campos):
    return autenticado.patch(f"{URL}/{lid}", json=campos, headers=_headers)


def abertos(autenticado):
    return autenticado.get(URL).json()


def concluidos(autenticado):
    return autenticado.get(f"{URL}?concluidos=1").json()


def concluir(autenticado, lid):
    r = editar(autenticado, lid, concluido=True)
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True}


def reabrir(autenticado, lid):
    r = editar(autenticado, lid, concluido=False)
    assert r.status_code == 200, r.text


def linha(db, lid):
    return dict(db.execute("SELECT * FROM lembretes WHERE id = ?", (lid,)).fetchone())


def test_criar_e_listar_na_ordem(db, autenticado):
    criar(autenticado, titulo="sem data")
    criar(autenticado, titulo="amanhã", data="2026-01-06")
    criar(autenticado, titulo="hoje sem hora", data="2026-01-05")
    criar(autenticado, titulo="hoje às 9", data="2026-01-05", hora="09:00")

    lista = abertos(autenticado)

    assert [i["titulo"] for i in lista] == ["hoje às 9", "hoje sem hora", "amanhã", "sem data"]
    assert set(lista[0]) == {
        "id", "titulo", "nota", "data", "hora", "repeticao", "concluido", "concluido_em", "versao",
    }
    assert lista[0]["concluido"] is False
    assert (lista[0]["repeticao"], lista[0]["versao"]) == ("nenhuma", 1)


@pytest.mark.parametrize(("campos", "mensagem"), [
    ({"titulo": "  "}, "Informe o título do lembrete"),
    ({"hora": "09:00"}, "Escolha uma data para usar um horário"),
    ({"repeticao": "semanal"}, "Escolha uma data para repetir o lembrete"),
])
def test_criacao_invalida_422(db, autenticado, campos, mensagem):
    r = autenticado.post(URL, json={"titulo": "x"} | campos)
    assert (r.status_code, r.json()["detail"]) == (422, mensagem)
    assert abertos(autenticado) == []


@pytest.mark.parametrize("hora", ["25:00", "9:00", "09:60", "09:00\n"])
def test_hora_invalida_422(db, autenticado, hora):
    r = autenticado.post(URL, json={"titulo": "x", "data": "2026-01-05", "hora": hora})
    assert r.status_code == 422
    lid = criar(autenticado, data="2026-01-05")
    assert editar(autenticado, lid, hora=hora).status_code == 422


def test_repeticao_desconhecida_422(db, autenticado):
    r = autenticado.post(URL, json={"titulo": "x", "data": "2026-01-05", "repeticao": "quinzenal"})
    assert r.status_code == 422


@pytest.mark.parametrize("campo", ["titulo", "repeticao", "concluido"])
def test_campo_obrigatorio_nulo_422(db, autenticado, campo):
    lid = criar(autenticado)
    assert editar(autenticado, lid, **{campo: None}).status_code == 422


def test_tirar_a_data_de_um_recorrente_422(db, autenticado):
    lid = criar(autenticado, data="2026-01-05", repeticao="semanal")
    antes = linha(db, lid)

    r = editar(autenticado, lid, data=None)

    assert (r.status_code, r.json()["detail"]) == (422, "Escolha uma data para repetir o lembrete")
    assert linha(db, lid) == antes


def test_concluir_sai_dos_abertos(db, autenticado):
    lid = criar(autenticado)

    concluir(autenticado, lid)

    assert abertos(autenticado) == []
    [item] = concluidos(autenticado)
    assert (item["id"], item["concluido"]) == (lid, True)
    assert item["concluido_em"]


def test_concluir_recorrente_cria_a_proxima(db, autenticado):
    lid = criar(autenticado, nota="as da varanda", data="2026-01-05", hora="08:30", repeticao="semanal")

    concluir(autenticado, lid)

    [prox] = abertos(autenticado)
    assert prox["id"] != lid
    assert (prox["titulo"], prox["nota"], prox["data"], prox["hora"], prox["repeticao"]) == (
        "Regar as plantas", "as da varanda", "2026-01-12", "08:30", "semanal")
    assert linha(db, prox["id"])["gerado_de"] == lid


def test_mensal_no_dia_31_volta_ao_31(db, autenticado):
    lid = criar(autenticado, data="2026-01-31", repeticao="mensal")

    concluir(autenticado, lid)
    [fev] = abertos(autenticado)
    assert fev["data"] == "2026-02-28"

    concluir(autenticado, fev["id"])
    [mar] = abertos(autenticado)
    assert mar["data"] == "2026-03-31"


def test_reenviar_a_mesma_data_e_repeticao_mantem_a_ancora(db, autenticado):
    concluir(autenticado, criar(autenticado, data="2026-01-31", repeticao="mensal"))
    [fev] = abertos(autenticado)

    r = editar(autenticado, fev["id"], titulo="outro nome", nota=None, data="2026-02-28",
               hora=None, repeticao="mensal")

    assert r.status_code == 200, r.text
    assert linha(db, fev["id"])["dia_ancora"] == 31
    concluir(autenticado, fev["id"])
    assert abertos(autenticado)[0]["data"] == "2026-03-31"


@pytest.mark.parametrize(("mudanca", "ancora"), [
    ({"data": "2026-02-10"}, 10),
    ({"repeticao": "anual"}, 31),
    ({"repeticao": "semanal"}, None),
])
def test_mudar_data_ou_repeticao_recalcula_a_ancora(db, autenticado, mudanca, ancora):
    lid = criar(autenticado, data="2026-01-31", repeticao="mensal")

    assert editar(autenticado, lid, **mudanca).status_code == 200

    assert linha(db, lid)["dia_ancora"] == ancora


def test_concluir_duas_vezes_gera_uma_so(db, autenticado):
    lid = criar(autenticado, data="2026-01-05", repeticao="diaria")

    concluir(autenticado, lid)
    antes = linha(db, lid)
    concluir(autenticado, lid)

    assert len(abertos(autenticado)) == 1
    assert linha(db, lid) == antes


def test_reabrir_remove_a_proxima_intocada(db, autenticado):
    lid = criar(autenticado, data="2026-01-05", repeticao="semanal")
    concluir(autenticado, lid)

    reabrir(autenticado, lid)

    assert [i["id"] for i in abertos(autenticado)] == [lid]
    assert concluidos(autenticado) == []


def test_reabrir_preserva_a_proxima_editada(db, autenticado):
    lid = criar(autenticado, data="2026-01-05", repeticao="semanal")
    concluir(autenticado, lid)
    [prox] = abertos(autenticado)
    assert editar(autenticado, prox["id"], titulo="editada").status_code == 200

    reabrir(autenticado, lid)
    assert {i["id"] for i in abertos(autenticado)} == {lid, prox["id"]}

    concluir(autenticado, lid)
    assert [i["id"] for i in abertos(autenticado)] == [prox["id"]]


def test_versao_velha_409(db, autenticado):
    lid = criar(autenticado)
    assert editar(autenticado, lid, titulo="novo").status_code == 200
    antes = linha(db, lid)

    r = editar(autenticado, lid, {"If-Match": "1"}, concluido=True)

    assert r.status_code == 409
    assert autenticado.delete(f"{URL}/{lid}", headers={"If-Match": "1"}).status_code == 409
    assert linha(db, lid) == antes


def test_excluir_e_404(db, autenticado):
    lid = criar(autenticado)

    r = autenticado.delete(f"{URL}/{lid}")

    assert (r.status_code, r.json()) == (200, {"ok": True})
    assert autenticado.delete(f"{URL}/{lid}").status_code == 404
    assert editar(autenticado, lid, titulo="x").status_code == 404


def test_patch_vazio_400(db, autenticado):
    lid = criar(autenticado)
    assert editar(autenticado, lid).status_code == 400


def test_id_de_lembrete_apagado_nao_e_reaproveitado(db, autenticado):
    """Reabrir apaga a sucessora; um aparelho desatualizado não pode acertar outro lembrete."""
    lid = criar(autenticado, data="2026-01-05", repeticao="semanal")
    concluir(autenticado, lid)
    [sucessora] = abertos(autenticado)
    reabrir(autenticado, lid)

    novo = criar(autenticado, titulo="outro")

    assert novo != sucessora["id"]
    r = editar(autenticado, sucessora["id"], {"If-Match": "1"}, concluido=True)
    assert r.status_code == 404


def juntos(monkeypatch, nome, *pedidos):
    """Dispara os pedidos ao mesmo tempo, segurando cada um logo depois de `nome`.

    Sem o lock de escrita os dois chegam à barreira com a mesma leitura; com ele,
    o segundo nem começa a ler, e a barreira desiste sozinha.
    """
    barreira = Barrier(len(pedidos))
    original = getattr(lembretes_pessoais, nome)

    def esperar(*args, **kwargs):
        resultado = original(*args, **kwargs)
        try:
            barreira.wait(timeout=0.5)
        except BrokenBarrierError:
            pass
        return resultado

    monkeypatch.setattr(lembretes_pessoais, nome, esperar)
    with ThreadPoolExecutor(len(pedidos)) as executor:
        return sorted(f.result().status_code for f in [executor.submit(p) for p in pedidos])


def test_duas_edicoes_simultaneas_com_a_mesma_versao(db, autenticado, monkeypatch):
    lid = criar(autenticado)

    status = juntos(monkeypatch, "conferir_versao",
                    lambda: editar(autenticado, lid, {"If-Match": "1"}, titulo="a"),
                    lambda: editar(autenticado, lid, {"If-Match": "1"}, titulo="b"))

    assert status == [200, 409]
    assert linha(db, lid)["versao"] == 2


def test_exclusao_simultanea_a_edicao_com_a_mesma_versao(db, autenticado, monkeypatch):
    lid = criar(autenticado)

    status = juntos(monkeypatch, "conferir_versao",
                    lambda: editar(autenticado, lid, {"If-Match": "1"}, titulo="a"),
                    lambda: autenticado.delete(f"{URL}/{lid}", headers={"If-Match": "1"}))

    # Quem chega depois vê a edição (409) ou a linha já apagada (404).
    assert status in ([200, 404], [200, 409])


def test_tirar_a_data_enquanto_outro_poe_hora_422(db, autenticado, monkeypatch):
    lid = criar(autenticado, data="2026-01-05")

    status = juntos(monkeypatch, "_validar",
                    lambda: editar(autenticado, lid, data=None),
                    lambda: editar(autenticado, lid, hora="09:00"))

    assert status == [200, 422]
