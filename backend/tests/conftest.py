import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# O ambiente precisa estar pronto ANTES de importar app.main (ele lê FINCONTROL_DATA,
# FINCONTROL_ENV e FINCONTROL_MODO no import). O import é puro: quem valida os
# segredos e roda as migrations é inicializar(), chamado logo abaixo uma vez; o
# lifespan de cada TestClient o chama de novo e ele não repete o trabalho.
os.environ["FINCONTROL_DATA"] = tempfile.mkdtemp(prefix="fincontrol-testes-")
os.environ["FINCONTROL_SECRET_KEY"] = "chave-de-teste-" + "0" * 40
os.environ["FINCONTROL_ENV"] = "dev"  # dev explícito: sem a variável o boot recusa subir
os.environ.pop("FINCONTROL_MODO", None)  # e fora do modo desktop (test_desktop_modo sobe o seu)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.db import connect  # noqa: E402
from app.inicializacao import inicializar  # noqa: E402
from app.main import app  # noqa: E402

inicializar()  # escopo de módulo: banco_limpo (autouse) e helpers usam connect() antes de qualquer TestClient

SENHA = "segredo-de-teste-123"


@pytest.fixture(autouse=True)
def banco_limpo():
    """Cada teste começa com uma conta configurada e nenhuma sessão aberta.

    Também desliga o limiter: o teto de 5 logins por minuto inviabiliza qualquer
    teste de sessão. Quem desliga e quem liga o limiter na suíte:

    | Arquivo                  | Como                                | Por quê                                              |
    |--------------------------|-------------------------------------|------------------------------------------------------|
    | conftest.py (banco_limpo)| desliga em todo teste (autouse)     | 5 logins/min barram os testes de sessão              |
    | test_login_429.py        | liga via `limiter_ligado`           | prova o teto de força bruta de /auth/login; também o teto por IP com `TestClient(app, client=(ip, porta))` |
    | test_ics.py              | liga via `limiter_ligado`           | 429 do feed `.ics` (10/min por IP)                   |
    | test_ia_erros.py         | não liga                            | erros opacos da IA não dependem do limiter           |
    | test_limite_429.py       | liga via `ia_sem_rede` (depende de `limiter_ligado`) | formato do 429 (detail + Retry-After), teto de 10/min da IA |
    | test_ia_limite.py        | liga via `ia_sem_rede` (depende de `limiter_ligado`) | 11ª chamada de cada endpoint de IA vira 429          |
    | test_importador.py       | liga via `limiter_ligado`           | teto de 10/min de analisar e confirmar               |
    | test_access_revogavel.py | liga inline, com try/finally        | teto de 5/min de /auth/mfa/desativar                 |
    | test_webauthn.py         | desliga só o login e deixa o limiter LIGADO no resto do teste | `_login_token` e um login avulso precisam passar; as rotas de passkey rodam sob 10/min (register/begin: 5/min); a fixture `webauthn_limpo` zera os contadores por teste com `auth.limiter.reset()` |

    O teardown daqui religa o limiter, deixando-o como a produção o deixa para
    o teste seguinte.
    """
    db = connect()
    db.execute("DELETE FROM refresh_tokens")
    db.execute("DELETE FROM config")
    auth._config_set(db, "senha_hash", auth.ph.hash(SENHA))
    db.commit()
    db.close()
    # O teto de 5 logins/minuto inviabiliza o teste do limite de sessões.
    auth.limiter.enabled = False
    yield
    auth.limiter.enabled = True


# Tabelas de movimento, filhas antes das mães (as FKs estão ligadas).
# NÃO inclui `categorias` (a migration 004 semeia as padrão, e vários testes
# dependem delas) nem `config`, que o banco_limpo já cuida.
# Nem `webauthn_*`: cada teste de passkey limpa as suas (fixture em test_webauthn).
TABELAS_MOVIMENTO = (
    # Integração com o Jarvis: a chave aponta para o token, então sai antes dele.
    "integracao_operacoes", "tokens_integracao",
    "lancamentos_variaveis", "parcelamentos", "compromissos",
    "lancamentos_fixos", "contas_fixas", "entradas",
    "metas_aportes", "metas_itens", "metas",
    "orcamentos",
    # Importador grava o lote em importacoes com FK para conta; filho precisa
    # sair ANTES da conta (mesma disciplina das outras FKs abaixo).
    "importacoes",
    "saldos_conta", "transferencias", "contas_bancarias",
    "lembretes", "lembretes_enviados", "push_subscriptions", "insights_cache",
    "conversa_mensagens",
    # Regras reescrevem lançamento na criação: quem afirme algo global sobre
    # lançamentos precisa partir de um motor zerado, senão uma regra criada por
    # outro teste muda a categoria alheia em silêncio.
    "regras",
)


def limpar_movimento(conn) -> None:
    """Zera todo dado de movimento.

    Use isto — em vez de listar tabelas à mão — em qualquer teste que afirme
    algo GLOBAL, como "nenhuma notificação foi enviada". Fixtures que listam só
    as tabelas do próprio assunto quebram em silêncio quando uma entidade nova
    passa a gerar aviso: foi o que aconteceu quando os compromissos entraram no
    job de lembretes e os testes de orçamento começaram a contar pushes alheios.
    """
    for t in TABELAS_MOVIMENTO:
        conn.execute(f"DELETE FROM {t}")
    conn.commit()


@pytest.fixture
def cliente():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def limiter_ligado():
    """Liga o limiter por UM teste, com os contadores zerados.

    Zera na entrada e na saída (os contadores são um singleton compartilhado, e
    uma contagem vazada derrubaria o teste seguinte) e deixa o limiter desligado
    ao sair; o teardown de `banco_limpo` é quem o religa para a produção.
    """
    auth.limiter.reset()
    auth.limiter.enabled = True
    yield
    auth.limiter.reset()
    auth.limiter.enabled = False


@pytest.fixture
def autenticado(cliente):
    """Cliente já logado — para testar o que vem DEPOIS do login.

    O fluxo de login em si (senha errada, MFA, rotação de sessão) é assunto de
    test_login_mfa/test_auth_sessoes e continua usando o `cliente` cru; repeti-lo
    em cada teste de funcionalidade só adiciona ruído e um ponto de quebra.
    """
    r = cliente.post("/api/auth/login", json={"senha": SENHA})
    assert r.status_code == 200, r.text
    cliente.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return cliente
