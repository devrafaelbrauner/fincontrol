# Phase 2: Rede de Testes - Pattern Map

**Mapped:** 2026-12-19
**Files analyzed:** 17 linhas de classificação (novos de teste/fixture e modificados: `Login.test.tsx`, `conftest.py`, cópias locais de `limiter_ligado`, `test_importador.py`)
**Analogs found:** 15 / 17 com analog direto (2 só parciais, ver No Analog Found) (todos TRACKED — conferido com `git ls-files`; nenhum espelho gitignored)

Fase só de testes: nenhuma edição em `backend/app/` nem em `frontend/src/**` que não seja `*.test.*`. Verificar sempre no venv 3.12 do lock (`/tmp/fcvenv12`, ver RESEARCH Pitfall 1), não no `python3` 3.13 da máquina.

## File Classification

| Arquivo novo/modificado | Role | Data Flow | Analog mais próximo | Qualidade |
|---|---|---|---|---|
| `frontend/src/main.test.tsx` (NOVO, TEST-01) | test (boot/resume) | event-driven | `frontend/src/pages/Login.test.tsx` L9-115, L166-231 (é de lá que sai) | exact (mover) |
| `frontend/src/pages/Login.test.tsx` (MODIFICA) | test (component) | request-response | ele mesmo, L117-164 ficam | exact |
| `frontend/src/pages/Dashboard.test.tsx` (NOVO) | test (page) | request-response (6 GETs) | `components/AvisoSair.test.tsx` (mock `../api` + provider) + harness do RESEARCH Pattern 1 | role-match |
| `frontend/src/pages/Entradas.test.tsx` (NOVO) | test (page) | CRUD | idem | role-match |
| `frontend/src/pages/Variaveis.test.tsx` (NOVO) | test (page) | CRUD | idem | role-match |
| `frontend/src/pages/ContasFixas.test.tsx` (NOVO) | test (page) | CRUD | idem | role-match |
| `frontend/src/components/AddTransacaoModal.test.tsx` (NOVO) | test (modal) | CRUD (só POST) | `components/Modal.test.tsx` (userEvent) + `AvisoSair.test.tsx` (mock api) | role-match |
| `backend/tests/conftest.py` (MODIFICA, TEST-03) | config de teste | — | ele mesmo: `banco_limpo` L26-38 + fixture `limiter_ligado` de `test_ia_limite.py` L158-169 | exact |
| `backend/tests/test_login_429.py` (NOVO) | test (API) | request-response | `backend/tests/test_limite_429.py` L123-130 + `test_access_revogavel.py` L217-230 | exact |
| `backend/tests/test_limite_429.py`, `test_ia_limite.py`, `test_importador.py` (MODIFICAM) | test | request-response | `conftest.limiter_ligado` (nova) | exact |
| `backend/tests/test_cripto.py` (NOVO) | test (unit) | transform | `test_desktop_modo.py` L236-241 | role-match |
| `backend/tests/test_setup_user.py` (NOVO) | test (CLI) | batch | `test_auth_sessoes.py` L259-271 | exact |
| `backend/tests/test_gerar_vapid.py` (NOVO) | test (CLI) | transform | nenhum (usar `capsys`) | no-analog → RESEARCH |
| `backend/tests/test_dashboard.py` (NOVO) | test (API+SQL) | CRUD/aggregate | `test_busca.py` L1-40 | exact |
| `backend/tests/test_ics.py` (NOVO) | test (lib+rota pública) | transform | `test_compromissos_integracao.py` L1-60, L161-178 | exact |
| `backend/tests/test_importador_limites.py` (NOVO) | test (API) | file-I/O | `test_importador.py` L92-112 (helpers), L485-521 (limites) | exact |
| `backend/tests/fixtures/*.ofx\|*.csv` (NOVO) | fixture | file-I/O | strings `OFX_HEADER`/`OFX_XML`/`CSV_PTBR` de `test_importador.py` L22-60 | role-match |

## Pattern Assignments

### `frontend/src/main.test.tsx` (test, boot/resume, event-driven) — TEST-01

**Analog:** `frontend/src/pages/Login.test.tsx` — **mover, não duplicar**. Mapa exato (17 testes = 11 + 6, mesmos títulos):

| Trecho de `Login.test.tsx` | Destino |
|---|---|
| `describe.each(... "boot $plataforma: a abertura passa pela decisão da carga")` L166-199 (3 plataformas × 3 `it` = 9) | `main.test.tsx` |
| `describe("resume depois do cadastro no Android local ...")` L201-231 (2 `it`) | `main.test.tsx` |
| `describe("saídas do Login por senha ...")` L117-149 (3) e `describe.each("cadastro em $plataforma")` L151-164 (3) | ficam |

**Imports + hoisted + mocks** (copiar L1-55, trocando `../x` por `./x`; `main.test.tsx` vive em `src/`, não em `src/pages/`):
```tsx
// @vitest-environment jsdom
import { act, cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import ReactDOM from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LIMITE_RESUME_MS, marcarLoginPorSenha } from "./bloqueio";

const m = vi.hoisted(() => ({
  isDesktopLocal: vi.fn(() => false),
  isBackendLocal: vi.fn(() => false),
  temSessao: vi.fn(() => false),
  limparSessao: vi.fn(async (_opcoes?: { preservarFila?: boolean }) => {}),
  observarBackend: vi.fn(async (aoMudar: (e: { estado: "pronto" }) => void) => {
    aoMudar({ estado: "pronto" });
    return () => {};
  }),
}));
vi.mock("./plataforma", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  isDesktopLocal: m.isDesktopLocal, isBackendLocal: m.isBackendLocal, isNativo: () => true,
}));
vi.mock("./sessao", () => ({ carregarSessao: async () => {}, limparSessao: m.limparSessao, temSessao: m.temSessao }));
vi.mock("./servidor", () => ({ carregarServidor: async () => {}, temApiBase: () => true }));
vi.mock("./nativo/biometria", () => ({
  biometriaDisponivel: async () => true,
  autenticarBiometrico: () => new Promise<boolean>(() => {}),   // prompt pendente: tela de bloqueio fica
}));
vi.mock("./backendLocal", () => ({ abrirPastaDeDados: async () => {}, baseLocal: () => null, observarBackend: m.observarBackend, reiniciar: async () => {} }));
vi.mock("./offline/estadoOffline", () => ({ atualizarContadores: async () => {}, definirOffline: () => {} }));
vi.mock("./estado", () => ({ EstadoProvider: ({ children }: { children: ReactNode }) => children }));
vi.mock("./api", () => ({ sincronizar: async () => {} }));   // só `sincronizar` (main.tsx importa só ele)
vi.mock("./App", () => ({ default: () => "app" }));
```
**NÃO levar:** `contaConfigurada`, `login`, `cadastrar`, `api`, `passkeys`, `qrcode` (só o Login usa) nem `render`/`waitFor` se sobrarem sem uso — ESLint `no-unused-vars` é `error` e quebra a CI.

**Helpers + teardown** (L57-115 → levar `MARCA`, `Plataforma`, `emPlataforma`, `criarRoot`, `bootar`, `visibilidade`, `capturarNavegacao`, `afterEach`):
```tsx
const criarRoot = vi.spyOn(ReactDOM, "createRoot");
async function bootar(p: Plataforma) {
  emPlataforma(p);
  document.body.innerHTML = '<div id="root"></div>';
  vi.resetModules();
  await act(async () => { await import("./main"); });   // import dinâmico: boot roda ao importar
}
afterEach(() => {
  cleanup();
  act(() => { for (const r of criarRoot.mock.results) if (r.type === "return") r.value.unmount(); });
  criarRoot.mockClear(); m.observarBackend.mockClear();
  vi.unstubAllGlobals(); sessionStorage.clear();
  Reflect.deleteProperty(document, "visibilityState"); vi.useRealTimers();
});
```
Duplicar `capturarNavegacao`/`MARCA`/`emPlataforma` nos dois arquivos é a convenção (fixtures inline por arquivo); pôr comentário de uma linha apontando a outra cópia. Resume (L201-231) usa `vi.setSystemTime` sem `useFakeTimers` explícito — manter idêntico (comportamento testado não muda).

**`Login.test.tsx` encolhido:** remover `ReactDOM`, `act` (se sem uso), `LIMITE_RESUME_MS`, `marcarLoginPorSenha`, `bootar`, `visibilidade`, `criarRoot`, `m.temSessao/limparSessao/observarBackend`, e os mocks de `sessao/servidor/biometria/backendLocal/estadoOffline/estado/App`; o `afterEach` fica só com `cleanup(); vi.unstubAllGlobals(); sessionStorage.clear();`. **Manter** mocks de `../plataforma` (sem `isNativo` se não usado), `../api` (`contaConfigurada/login/cadastrar/api`), `../passkeys`, `qrcode`. Prova: `npx vitest run src/main.test.tsx src/pages/Login.test.tsx` → 17 testes.

---

### `frontend/src/pages/{Dashboard,Entradas,Variaveis,ContasFixas}.test.tsx` e `components/AddTransacaoModal.test.tsx` (test, page/modal, CRUD) — TEST-02

**Analog (estrutura/imports/teardown):** `frontend/src/components/AvisoSair.test.tsx` L1-40 (`vi.mock("../api", ...)` no topo, `userEvent`, `screen`, `waitFor`, `afterEach(cleanup)`) e `components/Modal.test.tsx` L1-8 (cabeçalho jsdom + `afterEach(cleanup)`). Não há analog de página com providers reais: usar o harness verificado em spike do RESEARCH (Pattern 1) — copiar literalmente.

**Mock de rede no limite do módulo** (única diferença do `AvisoSair.test.tsx`: spread do módulo real para manter `brl/paraCents/ehConflito/hojeISO` reais):
```tsx
const m = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));
// modal: caminho "../api" também (components/); páginas: "../api" (pages/)
```
**Providers reais** (contextos `CompCtx`/`AtualCtx` NÃO são exportados — `estado.tsx` L45-81 só expõe `EstadoProvider`, `useCompetencia`, `useAtualizacao`):
```tsx
render(<EstadoProvider><ToastProvider><Entradas /></ToastProvider></EstadoProvider>);
// Dashboard: + <MemoryRouter> (usa NavLink, Dashboard.tsx L2) e vi.stubGlobal("matchMedia", () => ({ matches: true }))
```
**Relógio e confirm** (competência vem de `competenciaAtual()`; `confirm` não existe no jsdom):
```tsx
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date("2026-08-15T12:00:00")); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); m.api.mockReset(); });
vi.stubGlobal("confirm", vi.fn(() => true));
```
**Roteador de `api` que falha alto** em rota não prevista (`throw new Error("rota inesperada " + path)`), com estado mutável (`let itens = [...]`) para o GET seguinte refletir o DELETE.

**Pontos de produção que cada teste fixa** (rótulos/chamadas lidos do código):

| Arquivo | Âncoras em produção | Assert chave |
|---|---|---|
| `Entradas.test.tsx` | `Entradas.tsx` L40-47 (`confirm("Excluir esta entrada?")`, `DELETE /entradas/:id` + `If-Match: versao`, 409 → `carregar()`), L59 (PATCH `{conta_id}`), L106 (`aria-label="Excluir"`) | `expect(m.api).toHaveBeenCalledWith("/entradas/1", { method: "DELETE", headers: { "If-Match": "3" } })`; confirm=false → nenhum DELETE |
| `Variaveis.test.tsx` | `Variaveis.tsx` L117-119 (excluir simples), L126-129 (compra inteira: `If-Match: parcelamento_versao`), L145-155 (PATCH categoria, 1 parcela vs todas), L171 (PATCH `conta_id`), L213-221 (desdobrar POST + `If-Match`); aria-labels L304, L327-342 | três exclusões distintas; PATCH inline; botão de desdobrar desabilitado até a soma fechar |
| `ContasFixas.test.tsx` | `ContasFixas.tsx` L51 (pagar: `If-Match: l.versao`), L64-66 (excluir: **`conta_versao`**), L77-79 (editar: `edicao.versao` = `conta_versao`), L138-139 (`aria-label="Editar conta"`/`"Excluir conta"`) | `versao` × `conta_versao` — a armadilha da tela |
| `Dashboard.test.tsx` | `Dashboard.tsx` (6 GET `/dashboard/AAAA-MM`, "Nada pendente neste mês.", `valor_cents: null` → "sem valor") | **não** fixar "fecha o mês com economia" no mês zerado (BUG-03/Fase 3) |
| `AddTransacaoModal.test.tsx` | `AddTransacaoModal.tsx` L1-60 (props `{aberto, aoFechar}`; `api("/categorias")` ao abrir; `useToast`, `useAtualizacao`, `useContasAtivas`) | só CRIA: POST `/variaveis`, `/entradas`, `/contas-fixas`, `/variaveis/parcelado`; validação sem rede; erro → `aoFechar` não chamado |

Moeda: `brl()` devolve NBSP; comparar com regex `/R\$\s*5\.000,00/` ou usando o `brl` real exposto pelo spread.

---

### `backend/tests/conftest.py` + `test_login_429.py` + limpeza das cópias de `limiter_ligado` (test config, request-response) — TEST-03

**Analog:** `conftest.py` L26-38 (`banco_limpo`, onde o limiter é desligado) e a fixture repetida em `test_ia_limite.py` L158-169 / `test_limite_429.py` L109-120 / `test_importador.py` L500-507.

**Estado atual a documentar** (`conftest.py` L35-38):
```python
    # O teto de 5 logins/minuto inviabiliza o teste do limite de sessões.
    auth.limiter.enabled = False
    yield
    auth.limiter.enabled = True
```
**Fixture única a acrescentar ao `conftest.py`** (junto de `cliente`/`autenticado`, L77-94) — reset na entrada **e** na saída, restaura `False` (o `banco_limpo` religa no teardown dele):
```python
@pytest.fixture
def limiter_ligado():
    auth.limiter.reset()
    auth.limiter.enabled = True
    yield
    auth.limiter.reset()
    auth.limiter.enabled = False
```
Apagar as cópias locais (fixture local de mesmo nome sobrescreve a do conftest): `test_ia_limite.py` L158-169, `test_importador.py` L500-507. `test_limite_429.py` L109-120 mantém só a falsificação do OpenRouter, em fixture própria que **depende** de `limiter_ligado`:
```python
@pytest.fixture
def ia_sem_rede(monkeypatch, limiter_ligado):
    def sem_rede(*_a, **_k):
        raise openrouter.OpenRouterError("sem rede nos testes")
    monkeypatch.setattr(openrouter, "chamar", sem_rede)
    monkeypatch.setattr(openrouter, "chamar_json", sem_rede)
```
(e `test_ia_limite.py` idem). Os try/finally inline também podem usar a fixture: `test_access_revogavel.py` L222-229 (`/auth/mfa/desativar`) e `test_webauthn.py` L61-65 / L262-266 — **estes dois últimos fazem o inverso** (desligam, logam, religam e deixam LIGADO no resto do teste: rotas de passkey rodam sob 10/min); não converter sem ver o efeito.

**Tabela para a docstring de `banco_limpo`** (conteúdo, de RESEARCH "Inventário do limiter"): `banco_limpo` desliga em todos; liga de volta via `limiter_ligado`: `test_login_429.py`, `test_limite_429.py`, `test_ia_limite.py`, `test_importador.py` (teto 10/min); inline: `test_access_revogavel.py` (mfa/desativar); `test_webauthn.py` (`_login_token` desliga só o login e deixa ligado).

**`test_login_429.py`** — padrão de asserts de `test_limite_429.py` L123-130:
```python
def test_429_traz_detail_em_portugues_e_retry_after(autenticado, limiter_ligado):
    ...
    assert r.status_code == 429
    assert r.json() == {"detail": MENSAGEM}
    assert r.headers["Retry-After"] == "60"
```
Aplicar com o cliente **cru** (`cliente`, não `autenticado`): 5 logins errados → `[401]*5`, 6º → 429 + `Retry-After: "60"` + `{"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."}`; 6º com a senha certa também 429. Importar `SENHA` de `.conftest`. **Não** afirmar qual decorador (5/min IP × 30/min global) disparou (SEC-02 da Fase 5).

---

### `backend/tests/test_setup_user.py` (test, CLI, batch) — TEST-04

**Analog:** `backend/tests/test_auth_sessoes.py` L259-271 (`monkeypatch` de `getpass`/`input`; já cobre só o bump de `refresh_version` — **não repetir**):
```python
    from app import setup_user
    senhas = iter(["NovaSenha-1234", "NovaSenha-1234"])
    monkeypatch.setattr(setup_user.getpass, "getpass", lambda *a, **k: next(senhas))
    monkeypatch.setattr("builtins.input", lambda *a, **k: "n")
    setup_user.main()
    db = connect()
    ... auth.config_get(db, "refresh_version") ...
```
**Contratos novos** (`setup_user.py` L18-60): `_pedir_senha` insiste após senha inválida (imprime `"  {problema}. Tente de novo."`) e após confirmação diferente (`"  As senhas não conferem. Tente de novo."`, capturar com `capsys`); `"S"` grava `totp_secret` e imprime URI `otpauth://totp/FinControl:dono?...`; `"n"` apaga `totp_secret` e imprime `"2FA desativado."`; `KeyboardInterrupt`/`EOFError` no getpass → `SystemExit` com `"Cancelado — nada foi alterado."` e senha antiga ainda válida (`auth.ph.verify`). `banco_limpo` reescreve `senha_hash` por teste: sem vazamento.

---

### `backend/tests/test_cripto.py` (test, unit, transform) — TEST-04

**Analog:** `backend/tests/test_desktop_modo.py` L236-241 (só prova que `_MASTER_KEY` resolveu no import; não substitui):
```python
def test_cripto_segue_funcionando_sem_as_variaveis(monkeypatch):
    chave = cripto._MASTER_KEY
    ...
    assert cripto.descriptografar(cripto.criptografar("sk-teste")) == "sk-teste"
```
**Imports:** `from app import cripto`; `from cryptography.fernet import Fernet`. **Contratos** (`cripto.py` L20-45): roundtrip; `criptografar(x) != criptografar(x)`; texto cifrado não contém o claro; `descriptografar("lixo") is None`; chave trocada via `monkeypatch.setattr(cripto, "_MASTER_KEY", Fernet.generate_key())` → `None`; `_master_key()` com `monkeypatch.setenv("FINCONTROL_FERNET_KEY", ...)` devolve `chave.encode()`, e com `delenv` + `FINCONTROL_SECRET_KEY` deriva `base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())`. **Proibido** `importlib.reload(cripto)` (TESTING.md).

---

### `backend/tests/test_gerar_vapid.py` (test, CLI, transform) — TEST-04

**Analog:** nenhum teste existente captura `print` de script. Usar `capsys` + padrão do RESEARCH ("Alvos do TEST-04"). `gerar_vapid.py` L11-27 imprime `FINCONTROL_VAPID_PUBLIC=<87 chars>` e `FINCONTROL_VAPID_PRIVATE=<43 chars>`. Excerpt (base64url sem padding, igual ao helper de `test_webauthn.py` L50-52):
```python
def _b64url_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
```
Assert: pública → 65 bytes começando em `0x04`; privada → 32 bytes; a pública deriva da privada (`ec.derive_private_key(int.from_bytes(priv, "big"), ec.SECP256R1()).public_key()`); `Vapid.from_string(priv)` aceita (caminho de `routers/push.py`); duas execuções → pares diferentes. Sem chave real: pares descartáveis, nunca logar a privada em mensagem de assert.

---

### `backend/tests/test_dashboard.py` (test, API + SQL, aggregate) — TEST-04

**Analog:** `backend/tests/test_busca.py` L1-40 (fixture `db` que limpa tabelas, arranja por SQL direto, helper que chama o endpoint com `autenticado`):
```python
@pytest.fixture
def db():
    conn = connect()
    ... DELETE / INSERT INTO ...
    conn.commit()
    yield conn
    conn.close()

def buscar(autenticado, **params):
    r = autenticado.get("/api/busca", params=params)
    assert r.status_code == 200, r.text
    return r.json()
```
Trocar a limpeza manual por `limpar_movimento(conn)` de `.conftest` (padrão de `test_compromissos_integracao.py` L21-28). **ARMADILHA (Pitfall 1):** `test_busca.py` L14-17 usa literais `25_000` dentro de SQL (SQLite ≥ 3.46); em teste novo passar valores por `?` ou sem `_`. **Relógio (Pitfall 6):** `status_lancamento` usa `hoje()` real de `util.py`; usar competências remotas (`2020-01` → atrasado, `2099-01` → pendente) ou `monkeypatch.setattr(util, "hoje", ...)` no módulo `util`. Contratos: 400 em `2026-13`/`2026-8` (`"Competência deve estar no formato YYYY-MM"`), 401/403 sem login, `saldo_cents = entradas − fixas − variaveis`, `desdobrado = 1` fora de `variaveis_cents`, fixa paga fora de `proximos_vencimentos` mas dentro de `fixas_cents`, compromisso sem valor (`valor_cents: null`), duas chamadas não duplicam `lancamentos_fixos`.

---

### `backend/tests/test_ics.py` (test, lib + rota pública, transform) — TEST-04

**Analog:** `backend/tests/test_compromissos_integracao.py` — fixture `db` L21-28 e uso de `ics.gerar_feed(db)` L163-178:
```python
from app import ics
...
feed = ics.gerar_feed(db)
assert "Quitado ics" not in feed
```
Diferença: aquele arquivo usa o relógio real (`em()`); `test_ics.py` precisa de data fixa: `gerar_feed` chama `hoje()` do módulo `ics` (`ics.py:72`) → `monkeypatch.setattr(ics, "hoje", lambda: date(2026, 8, 15))`. Contratos: 7 competências/conta ativa, `UID:fixa-<id>-<AAAA-MM>@fincontrol`, `DTSTART;VALUE=DATE:20260810`/`DTEND` +1 dia, `TRIGGER:-P3D` só com `lembrete_dias_antes > 0` e não pago, pago → `✅ ` e sem alarme, conta inativa fora, meta → `UID:meta-<id>@fincontrol` `TRIGGER:-P7D`, escape (`Internet\, fibra\; ótima`), nenhuma linha física > 75 octetos UTF-8, `\r\n`. Rota pública: `GET /calendar/{token}.ics` (token de `GET /api/calendario`) → 200 `text/calendar; charset=utf-8`, `Cache-Control: private, no-store, max-age=0`; token errado → 404; `POST /api/calendario/regenerar` invalida o antigo. `DTSTAMP`: só regex `\d{8}T\d{6}Z` (Pitfall 7: hoje rotula hora de SP como UTC; registrar no SUMMARY, não fixar).

---

### `backend/tests/test_importador_limites.py` + `backend/tests/fixtures/` (test, API, file-I/O) — TEST-06

**Analog:** `backend/tests/test_importador.py` — helpers L92-112 e teste de limite L485-492.

**Helpers a reaproveitar (não copiar)** — mover para `conftest.py` (recomendação RESEARCH A3) ou importar de `.test_importador`:
```python
def analisar(autenticado, conteudo: bytes, nome="extrato.ofx", **campos):
    parts = {"arquivo": (nome, conteudo, "application/octet-stream")}
    data = {k: str(v) for k, v in campos.items() if v is not None and v != ""}
    return autenticado.post("/api/importar/analisar", files=parts, data=data)

def confirmar(autenticado, linhas, nome="extrato.ofx", formato="ofx"):
    return autenticado.post("/api/importar/confirmar",
                            json={"arquivo": nome, "formato": formato, "linhas": linhas})

def corpo_linha(linha):
    return {k: linha[k] for k in ("data", "valor_cents", "descricao", "sinal", "conta_id")}
```
Se mover, atualizar `test_importador.py` (imports) — mudança de organização apenas; nenhum teste muda de comportamento.

**Limpeza por arquivo:** fixture autouse `_limpo` de `test_importador.py` L72-80 (`limpar_movimento` + `DELETE FROM importacoes`).

**Limite de bytes** — analog `test_arquivo_grande_demais_e_413` (L493-498) usa 10 MB reais; adicionar a fronteira rápida (lido a cada requisição, monkeypatch funciona):
```python
monkeypatch.setattr(importador, "LIMITE_ARQUIVO_BYTES", 200)   # 200 bytes → 200; 201 → 413
```
**`MAX_LINHAS`** NÃO é monkeypatchável (`Field(max_length=MAX_LINHAS)` avaliado na definição da classe, `importador.py:477`): usar o valor real, 2000 linhas em `/confirmar` → 200 (`inseridos == 2000`), 2001 → 422 e nada gravado (`importacoes` e `lancamentos_variaveis` vazias). Descrições distintas para não colidir no dedupe. `/analisar` **não** limita linhas (Pitfall 4) — não testar “recusa”; registrar lacuna no SUMMARY.

**Binário renomeado** (sem binário no git; bytes gerados no teste) — parametrizar PNG/ZIP/PDF × `.csv`/`.ofx` → 422 contendo `"arquivo ilegável"`; copiar `_png_minimo`/`_zip_minimo` do RESEARCH ("Code Examples"). Já coberto, não repetir: `bytes(range(256))*4`, arquivo vazio, SGML/XML/XXE, dedupe, regras.

**Fixtures de arquivo** — `backend/tests/fixtures/` não existe (0 tracked). Criar e carregar com `Path(__file__).parent / "fixtures"`; basear nas strings de `test_importador.py` L22-60 (`OFX_HEADER` SGML 1.x com `CHARSET:1252`, `OFX_XML`, `OFX_MEMO`, `CSV_PTBR` `;` com `R$`/parênteses/`DD/MM/AAAA`), mas **realistas**: SGML em latin-1 com acentos, XML com `<?xml?>`, CSV com BOM, CSV `,` ponto-decimal, extrato com linha inválida no meio. Gravar OFX latin-1 via bytes (verificar `.gitattributes` não normaliza EOL).

---

## Shared Patterns

### Cabeçalho e teardown de teste frontend
**Fonte:** `frontend/src/components/Modal.test.tsx` L1-8 e `Login.test.tsx` L1-5
**Aplicar a:** todos os `*.test.tsx` novos
```tsx
// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
afterEach(cleanup);
```
Imports explícitos de `vitest` (sem globals); títulos `it` em pt-BR; sem `console.log`; sem import nem variável sem uso (`eslint . --max-warnings 0`, `_` prefixa o ignorado).

### Mock hoisted (objeto `m`)
**Fonte:** `Login.test.tsx` L9-22 — `const m = vi.hoisted(() => ({ ... }))` e `vi.mock(...)` lendo de `m`. Aplicar a `main.test.tsx` e a todos os testes de página/modal.

### Fixture de banco / movimento em teste backend
**Fonte:** `conftest.py` L41-74 (`limpar_movimento`) + `cliente`/`autenticado` L77-94
**Aplicar a:** `test_dashboard.py`, `test_ics.py`, `test_importador_limites.py`
```python
from .conftest import SENHA, limpar_movimento
...
@pytest.fixture
def db():
    conn = connect()
    limpar_movimento(conn)
    conn.commit()
    yield conn
    conn.close()
```
`autenticado` (já logado) para o que vem depois do login; `cliente` cru só para o fluxo de login. Asserts de status sempre com `.text`: `assert r.status_code == 200, r.text`.

### Convenções de arquivo backend
**Fonte:** `test_importador.py` L1-20 (docstring de módulo com o invariante e o porquê), `test_busca.py` L1.
Funções `def test_<comportamento_em_portugues>()`, sem classes, `monkeypatch` do pytest (nunca `unittest.mock`), dinheiro em centavos, nada de rede/OpenRouter real/`backend/data/` real. Ruff `E4,E7,E9,F`: imports no topo (usar `# noqa: E402` só onde o `conftest` precisa).

### Relógio fixo
**Frontend:** `vi.useFakeTimers({ toFake: ["Date"] })` + `vi.setSystemTime(...)` (setTimeout/rAF reais mantêm `waitFor`). **Backend:** `monkeypatch.setattr(<modulo>, "hoje", lambda: date(...))` (padrão de `HOJE = date(2026, 8, 15)` em `test_compromissos_integracao.py` L45).

### Independência de ordem (sem TEST-05 ainda)
Cada teste novo restaura o que muda: limiter (fixture única), `monkeypatch` (auto-revertido), `vi.unstubAllGlobals()`, `limpar_movimento` na entrada. Nenhum teste depende do resíduo de outro.

## No Analog Found

| Arquivo | Role | Data Flow | Motivo |
|---|---|---|---|
| `backend/tests/test_gerar_vapid.py` | test (CLI) | transform | nenhum teste existente captura `print` de script nem valida par EC; usar RESEARCH ("Alvos do TEST-04" + "Don't Hand-Roll") |
| `frontend/src/pages/*.test.tsx` (providers reais) | test (page) | CRUD | nenhum teste existente renderiza página com `EstadoProvider`+`ToastProvider`; harness vem do spike do RESEARCH Pattern 1 (estrutura de mock de `api` copiada de `AvisoSair.test.tsx`) |

## Metadata

**Analog search scope:** `frontend/src/{pages,components}/*.test.tsx`, `frontend/src/*.test.ts`, `backend/tests/*.py`, `backend/app/{cripto,setup_user,gerar_vapid}.py`, `frontend/src/{main,estado,api}.ts*`, `frontend/src/pages/{Entradas,Variaveis,ContasFixas,Dashboard}.tsx`
**Tracked-source gate:** todos os analogs conferidos em `git ls-files`; nenhum caminho de espelho/instalação gitignored.
**Files scanned:** ~40
**Pattern extraction date:** 2026-12-19
