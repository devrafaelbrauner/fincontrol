# Phase 2: Rede de Testes - Research

**Researched:** 2026-12-19
**Domain:** testes de caracterização no frontend (vitest 4 + jsdom + Testing Library, React 18) e no backend (pytest 9 + FastAPI `TestClient` + SQLite real) de um app financeiro pessoal, sem mudar comportamento de produção
**Confidence:** HIGH. Os baselines (722 passed backend, 210 passed frontend) e todos os comportamentos que os testes novos vão fixar foram medidos nesta sessão com spikes descartáveis (apagados) contra o código real. Itens que dependem de julgamento estão como `[ASSUMED]` no Assumptions Log.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
(copiado de `02-CONTEXT.md` § "Implementation Decisions — Auto-decididas")
- Frontend: vitest 4 + jsdom + Testing Library já usados (`Login.test.tsx`, `Modal.test.tsx`); seguir esse padrão, arquivos `*.test.tsx` ao lado do código. Mockar `api.ts`/rede no limite do módulo, nunca o componente testado.
- Backend: pytest com os fixtures de `conftest.py` existentes; um arquivo `test_<modulo>.py` por módulo sem teste direto (`test_cripto.py`, `test_setup_user.py`, `test_gerar_vapid.py`, `test_dashboard.py`, `test_ics.py`).
- Mover (não duplicar) os testes de boot/resume de `Login.test.tsx` para `main.test.tsx`; o comportamento testado permanece idêntico.
- Limiter: teste do 429 ligando o limiter só dentro do teste (fixture explícita) e restaurando depois; `conftest.py` ganha comentário/tabela dos testes que o desligam.
- Importador: fixtures OFX/CSV realistas pequenas em `backend/tests/fixtures/`; limites exercitados com os valores reais de `MAX_LINHAS`/`LIMITE_ARQUIVO_BYTES` (ou monkeypatch deles para valores pequenos); binário renomeado (ex.: PNG/ZIP com extensão `.csv`/`.ofx`) deve ser rejeitado.
- Testes novos devem falhar quando o comportamento muda (assert em comportamento observável, sem testar fiação/echo).
- Nenhum teste novo depende de ordem de execução; sem rede real; sem relógio real quando houver data (fixar).

### Claude's Discretion
Escolha de quais páginas contam como "principais" (Dashboard, Entradas, Variaveis, ContasFixas no mínimo), granularidade dos casos, nomes de fixtures. Se um teste revelar bug real, registrar em SUMMARY (não corrigir código de produção nesta fase, salvo trivial e necessário) — correções pertencem às Fases 3–5.

### Deferred Ideas (OUT OF SCOPE)
- TEST-05 (ordem aleatória, `test_desktop_modo.py`/`test_desktop_boot.py`) — Fase 4.
- Correção de bugs achados pelos novos testes — Fases 3–5.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TEST-01 | Testes de boot e de resume do `main.tsx` num `main.test.tsx` próprio | `Login.test.tsx` hoje mistura 6 testes do Login com 11 testes do `main.tsx` (3 `describe`s de boot + 2 de resume). Mapa exato do que sobe e do que fica em "Split de `Login.test.tsx`" abaixo; contagem a conferir: 17 antes = 6 + 11 depois. |
| TEST-02 | Testes das páginas principais e do `AddTransacaoModal` (criar, editar, excluir) | Spike (descartado) provou o padrão: `vi.mock("./api")` parcial + `EstadoProvider`/`ToastProvider` reais + relógio `Date` fixo roda Entradas (excluir), AddTransacaoModal (criar), ContasFixas (editar) e Dashboard. O modal só **cria**; editar/excluir vivem nas páginas (ver Pitfall 2). |
| TEST-03 | `/auth/login` com limiter ligado (429 + `Retry-After`); `conftest.py` documenta quem desliga o limiter | Medido: 5 logins errados → `[401,401,401,401,401,429]`, `Retry-After: 60`, `detail` pt-BR. Inventário completo de quem mexe no limiter em "Inventário do limiter". Nenhum teste existente cobre `/auth/login` com limiter ligado. |
| TEST-04 | `cripto.py`, `setup_user.py`, `gerar_vapid.py`, `dashboard.py`, `ics.py` com teste direto | Spikes confirmaram os contratos testáveis de cada um (ver "Alvos do TEST-04"). `ics` e `dashboard` já têm cobertura indireta (compromissos), mas nenhum arquivo dedicado. |
| TEST-06 | Importador com OFX/CSV realistas, `MAX_LINHAS`, `LIMITE_ARQUIVO_BYTES`, binário renomeado rejeitado | Medido: PNG/ZIP/PDF com `.csv`/`.ofx` → 422 `arquivo ilegável: nenhuma linha com data e valor reconhecidos`; `/confirmar` com 2001 linhas → 422, com 2000 → 200; **`/analisar` NÃO limita linhas** (Pitfall 4). |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Não há `CLAUDE.md`. As diretrizes vivem em `AGENTS.md` (gerado do PROJECT.md/mapa do código) e têm a mesma autoridade:

- **Compatibilidade:** manter os quatro caminhos de execução do backend (VPS, desktop sidecar, Android embutido, Capacitor remoto). Esta fase é só teste, então a regra vira: **nenhuma edição em `backend/app/` ou `frontend/src/**` que não seja `*.test.*`** (exceção: ver Open Question 1).
- **Idioma:** comentários, nomes de teste e mensagens em pt-BR; identificadores sem acento (`descricao`, `versao`).
- **Testes backend:** `backend/tests/test_<assunto>.py`, funções `def test_<comportamento_em_portugues>()`, docstring de módulo dizendo o invariante e o porquê; sem classes; `monkeypatch` do pytest, nada de `unittest.mock`; asserts de status com `.text` para diagnóstico; dinheiro em centavos com `_`.
- **Testes frontend:** imports explícitos de `vitest`; `// @vitest-environment jsdom` na linha 1; `afterEach(cleanup)`; títulos `it` em pt-BR; sem globals; sem `console.log`.
- **Lint:** `ruff check .` (regras `E4,E7,E9,F`; `PLC0415` só em `app/main.py`) e `eslint . --max-warnings 0` (`no-unused-vars` é `error`, prefixo `_` ignora). **Os arquivos de teste entram nos dois gates.**
- **Nunca** testes que toquem rede, chave real do OpenRouter ou `backend/data/` real.
- **SQL em testes:** não usar literal numérico com `_` dentro de string SQL (`25_000`) — ver Pitfall 1.

## Summary

A fase é inteiramente de testes. Dois trabalhos mecânicos (split do `Login.test.tsx` e documentação/centralização do limiter), um trabalho de cobertura de frontend (4 páginas + modal) e um de cobertura de backend (5 módulos sem teste direto + importador). Nenhuma dependência nova é necessária: `@testing-library/user-event ^14.6.1`, `fake-indexeddb`, `jsdom ^30` e o `py-vapid` (transitivo do `pywebpush`, já no `requirements.lock`) já estão instalados.

O ambiente local importa: o `python3` padrão desta máquina (3.13, SQLite 3.45.3) **falha 15 testes e 35 erros** na suíte atual por causa de literais `25_000` em SQL (SQLite < 3.46) e do lock em cascata que isso causa. Com `uv venv --python 3.12` + `uv pip install --require-hashes -r requirements-dev.lock` (mesmo ambiente da CI, SQLite 3.53.1) a suíte dá **722 passed, 1 skipped em 45 s**, `ruff check .` verde, e o vitest dá **210 passed em 19 arquivos em ~2 s**. Todo plano desta fase deve verificar com esse ambiente.

Os dois achados que mudam o planejamento: (1) o `AddTransacaoModal` só **cria** (POST); "editar" e "excluir" do critério 2 são fluxos das páginas (`ContasFixas` tem modal de edição e exclusão; `Entradas`/`Variaveis` excluem; `Variaveis` edita categoria/conta inline por PATCH); (2) `POST /importar/analisar` não aplica `MAX_LINHAS` — só `/confirmar` aplica (via `Field(max_length=MAX_LINHAS)`, avaliado na definição da classe, portanto **não dá para monkeypatch**). O teste deve fixar o comportamento real em `/confirmar` e registrar a lacuna do `/analisar` no SUMMARY, sem alterar produção.

**Primary recommendation:** quatro planos independentes — (A) split `main.test.tsx`/`Login.test.tsx` (TEST-01); (B) testes de páginas + modal com um harness de teste local (TEST-02); (C) limiter: fixture `limiter_ligado` única no `conftest.py` + tabela de quem desliga + `test_login_429` (TEST-03); (D) backend direto + importador (TEST-04, TEST-06). Verificar sempre no venv 3.12 do lock.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Boot/resume/bloqueio de biometria (`main.tsx`) | Browser / Client | — | Decide bloqueio no boot e no `visibilitychange`; só toca `sessao`, `bloqueio`, `plataforma`, `backendLocal` (todos client-side). |
| Fluxos criar/editar/excluir das páginas | Browser / Client | API / Backend (contrato) | A UI monta o corpo/`If-Match` e reage a 409; o teste fixa o contrato HTTP no limite `api()`. |
| Rate limit de `/auth/login` | API / Backend | — | `slowapi` em `app/auth.py` + handler 429 em `app/main.py`. |
| Cálculo do dashboard mensal | API / Backend | Database / Storage | SQL agregado em `routers/dashboard.py`; o front só exibe. |
| Feed `.ics` | API / Backend | Database / Storage | `ics.gerar_feed(db)` + rota pública por token em `routers/calendario.py`. |
| Importador OFX/CSV (parse, limites, dedupe) | API / Backend | Database / Storage | Parse em Python, `origem_hash` no SQLite. |
| Cripto de chave de IA / VAPID / setup de usuário | API / Backend (CLI/lib) | Database / Storage (`config`) | Scripts e libs do backend; `setup_user` escreve em `config`. |

## Standard Stack

### Core (já instalado; nada a instalar)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| vitest | 4.1.11 (lock) `[VERIFIED: npx vitest run → "RUN v4.1.11"]` | runner frontend | já é o runner; config padrão, sem `test:` em `vite.config.ts` |
| jsdom | ^30 | DOM por arquivo (`// @vitest-environment jsdom`) | padrão do repo |
| @testing-library/react | ^16.3.2 | render/screen/waitFor | padrão do repo |
| @testing-library/user-event | ^14.6.1 `[VERIFIED: frontend/package.json devDependencies]` | `click/type/clear` realistas | já usado em `Modal.test.tsx`; spikes passaram com ele |
| pytest | 9.2.0 (lock) | runner backend | padrão |
| FastAPI `TestClient` (starlette/httpx) | fastapi 0.165 | HTTP em processo | padrão |
| py-vapid | 1.9.6 `[VERIFIED: backend/requirements.lock:1273]` | validar o que `gerar_vapid` imprime (`Vapid.from_string`) | transitivo do `pywebpush`, já no lock; não é dependência nova |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `vi.mock("./api")` parcial | `vi.stubGlobal("fetch")` | `api()` carrega cache offline, refresh de sessão e fila; stub de `fetch` arrasta tudo isso para cada teste de página. O `api` mockado no limite do módulo é o que CONTEXT.md decidiu. |
| Provider de contexto próprio | `EstadoProvider` real | Os contextos (`CompCtx`, `AtualCtx`) **não são exportados**; só o `EstadoProvider` real permite `atualizar()` refazer o fetch. Use o real + relógio `Date` fixo. |
| `pytest-randomly`, `pytest-cov`, `pytest-mock` | — | Não instalados e fora do escopo (TEST-05 é da Fase 4). Não adicionar. |

**Installation:** nenhuma. **Version verification:** nenhum pacote novo; versões acima lidas de `package.json`/locks nesta sessão.

## Package Legitimacy Audit

Esta fase **não instala nenhum pacote externo**. Nada a auditar; `gsd_run query package-legitimacy check` não foi necessário.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

Se o plano sentir falta de uma lib (ex.: `pytest-cov`), isso é desvio de escopo: parar e perguntar.

## Architecture Patterns

### System Architecture Diagram

```
FRONTEND (vitest, jsdom, 1 processo, ~2 s)
  main.test.tsx ──(import dinâmico após vi.resetModules)──► main.tsx ──► Raiz / iniciarLocal
        ▲ mocks: plataforma(isBackendLocal,isNativo,isDesktopLocal) sessao servidor
        │        nativo/biometria backendLocal offline/estadoOffline estado api(sincronizar) App
  Login.test.tsx ────────────────────────────────────────► pages/Login.tsx
        ▲ mocks: plataforma api(contaConfigurada,login,cadastrar,api) passkeys qrcode
  pages/*.test.tsx, components/AddTransacaoModal.test.tsx
        │   render(<EstadoProvider><ToastProvider>[<MemoryRouter>]<Pagina/>…)
        ├─► api()  ◄── vi.fn roteado por (método, path)  ── único ponto de rede mockado
        └─► Date fixa (vi.useFakeTimers({toFake:["Date"]})) + confirm() stubado

BACKEND (pytest, 1 processo, DB SQLite temporário compartilhado na sessão)
  conftest.banco_limpo(autouse: limiter OFF) ─► teste
     ├─ API:  cliente/autenticado ─► app (FastAPI) ─► SQLite real
     │        limiter_ligado (fixture única, ON só dentro do teste) ─► /auth/login → 429+Retry-After
     ├─ Lib:  cripto / ics.gerar_feed(db) / gerar_vapid.main() / setup_user.main()   (chamada direta)
     └─ Importador: tests/fixtures/*.ofx|csv + bytes sintéticos ─► POST /importar/analisar|confirmar
```

### Recommended Project Structure
```
frontend/src/
├── main.test.tsx                    # NOVO (TEST-01): boot + resume movidos de Login.test.tsx
├── pages/Login.test.tsx             # ENCOLHE: só saídas do Login + cadastro por plataforma (6 testes)
├── pages/Dashboard.test.tsx         # NOVO
├── pages/Entradas.test.tsx          # NOVO
├── pages/Variaveis.test.tsx         # NOVO
├── pages/ContasFixas.test.tsx       # NOVO
└── components/AddTransacaoModal.test.tsx   # NOVO
backend/tests/
├── conftest.py                      # + fixture limiter_ligado única + tabela "quem desliga o limiter"
├── fixtures/                        # NOVO: extrato_nubank.ofx, extrato_itau_sgml.ofx, fatura.csv, ...
├── test_login_429.py                # NOVO (ou ampliar test_limite_429.py)
├── test_cripto.py  test_setup_user.py  test_gerar_vapid.py  test_dashboard.py  test_ics.py   # NOVOS
└── test_importador_limites.py       # NOVO (arquivos reais + limites + binário renomeado)
```
`backend/tests/fixtures/` **não existe** hoje `[VERIFIED: ls backend/tests → sem fixtures/]`; criar com os arquivos e carregar com `Path(__file__).parent / "fixtures"`.

### Split de `Login.test.tsx` (TEST-01) — mapa exato
Estado atual `[VERIFIED: frontend/src/pages/Login.test.tsx, 231 linhas]`, 17 testes:

| `describe` atual | Testes | Destino |
|---|---|---|
| `saídas do Login por senha: a marca é gravada antes de navegar` | 3 | **fica** em `Login.test.tsx` |
| `cadastro em $plataforma` (`describe.each` ×3) | 3 | **fica** |
| `boot $plataforma: a abertura passa pela decisão da carga` (`describe.each` ×3, 3 `it`) | 9 | **vai** para `main.test.tsx` |
| `resume depois do cadastro no Android local` | 2 | **vai** |

O que cada arquivo precisa depois:
- **`main.test.tsx`** (em `frontend/src/`, paths dos mocks sem `../`: `"./plataforma"`, `"./sessao"`, `"./servidor"`, `"./nativo/biometria"`, `"./backendLocal"`, `"./offline/estadoOffline"`, `"./estado"`, `"./api"` (só `sincronizar`), `"./App"`). Leva: `m` (`isDesktopLocal`, `isBackendLocal`, `temSessao`, `limparSessao`, `observarBackend`), `emPlataforma`, `criarRoot` spy + `afterEach` que desmonta raízes, `bootar`, `visibilidade`, `capturarNavegacao`, `MARCA`, imports `LIMITE_RESUME_MS`, `marcarLoginPorSenha`, `ReactDOM`. **Não** precisa de `contaConfigurada`, `login`, `cadastrar`, `passkeys`, `qrcode`.
- **`Login.test.tsx`** encolhido: mantém `m.isDesktopLocal`, `m.isBackendLocal`, `m.contaConfigurada`; mocks de `../plataforma`, `../api` (`contaConfigurada`, `login`, `cadastrar`, `api` do `/auth/mfa/iniciar`), `../passkeys`, `qrcode`; `emPlataforma`, `capturarNavegacao`, `criarConta`, `MARCA`. Perde `ReactDOM`, `act` (só se não sobrar uso), `LIMITE_RESUME_MS`, `marcarLoginPorSenha`, `bootar`, `visibilidade`, o spy de `createRoot`, mocks de `sessao/servidor/biometria/backendLocal/estadoOffline/estado/App`. **ESLint `no-unused-vars` é `error`**: sobra de import quebra a CI.
- `capturarNavegacao`/`MARCA`/`emPlataforma` ficam **duplicados** (6–8 linhas cada), seguindo a convenção "fixtures inline por arquivo, sem pasta compartilhada" do `TESTING.md`. Comentário de uma linha em cada cópia apontando a outra.
- Prova de "mover, não duplicar": `npx vitest run src/main.test.tsx src/pages/Login.test.tsx` → **17 testes no total (11 + 6)**, mesmos títulos; `git diff` não pode mostrar título novo nem sumido.

### Pattern 1: harness de página (vale para os 4 arquivos de página e o modal)
**What:** `vi.hoisted` com `api` roteado; spread do módulo real; providers reais; `Date` fixa; `confirm` stubado. **Verificado por spike** (4 testes passaram em 1,3 s; arquivo apagado).
```tsx
// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Spread do original: brl/paraCents/ehConflito/hojeISO continuam reais; só a rede é de mentira.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import Entradas from "./Entradas";

// Só `Date`: setTimeout/rAF reais mantêm `waitFor`/`findBy*` funcionando (o provider usa competenciaAtual()).
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date("2026-08-15T12:00:00")); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); m.api.mockReset(); });

it("excluir entrada: confirma, manda If-Match e some da lista", async () => {
  let itens = [{ id: 1, versao: 3, descricao: "Salário", valor_cents: 500000, data: "2026-08-03", recorrente: 0, conta_id: null, conta_nome: null }];
  m.api.mockImplementation(async (path: string, op?: RequestInit) => {
    if (path.startsWith("/entradas?")) return { itens, total_cents: itens.reduce((s, i) => s + i.valor_cents, 0) };
    if (path === "/contas-bancarias") return { itens: [] };
    if (path === "/entradas/1" && op?.method === "DELETE") { itens = []; return { ok: true }; }
    throw new Error("rota inesperada " + path);          // falha alto: chamada não prevista é bug do teste
  });
  vi.stubGlobal("confirm", vi.fn(() => true));
  render(<EstadoProvider><ToastProvider><Entradas /></ToastProvider></EstadoProvider>);
  await userEvent.click(await screen.findByRole("button", { name: "Excluir" }));
  await waitFor(() => expect(screen.getByText("Nenhuma entrada lançada ainda.")).toBeTruthy());
  expect(m.api).toHaveBeenCalledWith("/entradas/1", { method: "DELETE", headers: { "If-Match": "3" } });
  expect(screen.getByText("Entrada excluída.")).toBeTruthy();
});
```
**Por que "falha alto":** `throw` na rota desconhecida transforma um GET novo da página (ex.: refactor da Fase 4) em falha ruidosa do teste em vez de `undefined` silencioso.

### Pattern 2: o que cada alvo de TEST-02 deve cobrir (sem fixar bugs conhecidos)
Todos os rótulos abaixo foram lidos do código nesta sessão.

| Arquivo | Casos (comportamento observável) |
|---|---|
| `AddTransacaoModal.test.tsx` | **Criar**: despesa → `POST /variaveis` com `{descricao, valor_cents, data, forma_pagamento:"pix", categoria_id:null, anexo_id:null, conta_id:null}` (valor digitado `"1.234,56"` → `123456`); receita (aba `role=tab` "Receita") → `POST /entradas` com `recorrente`; conta fixa → `POST /contas-fixas` `{nome, dia_vencimento, valor_estimado_cents}`; parcelada → `POST /variaveis/parcelado` `{valor_parcela_cents, parcelas, primeira_data}`. **Validação** sem chamar a rede: descrição vazia ("Informe uma descrição."), valor `0`/inválido ("Informe um valor válido."), parcelas fora de 2..72, dia fora de 1..31. **Erro do servidor**: `api` rejeita → toast de erro, `aoFechar` **não** chamado, campos preservados. **Sucesso**: `aoFechar` chamado uma vez, toast "Transação adicionada.", form limpo ao reabrir. **IA**: `/ia/interpretar` preenche tipo/descrição/valor e mostra "Preenchido pela IA — confira antes de salvar."; data não-ISO do modelo é ignorada (`dataUsavel`). |
| `Entradas.test.tsx` | Lista + total do mês; **excluir** (confirm=true → DELETE com `If-Match`; confirm=false → nenhum DELETE); 409 → toast de conflito **e** novo GET da lista; erro 500 → toast de erro, linha permanece; trocar conta → `PATCH /entradas/:id` `{conta_id}` com `If-Match`. |
| `Variaveis.test.tsx` | Lista/total/busca; **excluir** lançamento simples (`"Excluir este lançamento?"`) vs **parcela** (pergunta cita `n/total`) vs **compra inteira** (`DELETE /variaveis/parcelado/:id`); **editar** categoria inline (`PATCH` `{categoria_id}`); 409 recarrega; desdobrar: botão desabilitado enquanto a soma ≠ valor original (aqui o `useMemo` é a regra que o teste protege). |
| `ContasFixas.test.tsx` | Lista + KPIs (Total/Pago/Em aberto/Atrasado); **Pagar** → `POST /contas-fixas/lancamentos/:id/pagar` com `If-Match` = `versao` do lançamento; "Desfazer"; **editar** (botão `aria-label="Editar conta"` abre modal "Editar conta fixa", salvar → `PATCH /contas-fixas/:conta_fixa_id` com `If-Match` = **`conta_versao`**, não `versao`); **excluir** (`aria-label="Excluir conta"`, `DELETE` com `If-Match: conta_versao`). A diferença `versao` × `conta_versao` é a armadilha real da tela. |
| `Dashboard.test.tsx` | Precisa de `MemoryRouter` (usa `NavLink`) e de `vi.stubGlobal("matchMedia", () => ({ matches: true }))` (jsdom não tem `matchMedia`; sem ele `AnimatedNumber` anima de 0 em 700 ms reais — spike: com o stub renderiza o valor final direto). Casos: 6 chamadas `/dashboard/AAAA-MM` (6 meses terminando na competência), "Próximos vencimentos" com item `valor_cents: null` → texto "sem valor" (nunca "R$ 0,00"), lista vazia → "Nada pendente neste mês.", orçamentos acima de 80%/100%, erro da API → `<p class="erro">`, "Analisar mês" → `POST /ia/insights/:comp`. **Não** fixar o texto "fecha o mês com economia" para o mês zerado: é o BUG-03 da Fase 3 (Pitfall 3). |

### Anti-Patterns to Avoid
- **Fixar o bug BUG-03:** assert em `"No ritmo atual, fecha o mês com economia."` com tudo zerado vira "re-pin" que a Fase 3 tem de apagar (regra do hand-off: "NEVER re-pin"). Testar o caso zerado só pelo que é certo (cabeçalho, ausência de `NaN`/`undefined`).
- **Mockar o componente testado ou os providers:** CONTEXT.md proíbe. Só `api` (rede) é substituído.
- **`monkeypatch.setattr(importador, "MAX_LINHAS", 3)`:** não tem efeito (valor já foi lido na definição de `ConfirmarIn`). Ver Pitfall 4.
- **`importlib.reload` de módulo com leitura em import (`cripto`):** `TESTING.md` proíbe; teste `_master_key()` (função) com `monkeypatch.setenv`.
- **Testes dependentes do relógio real** em `status` de dashboard (`pendente`/`atrasado`): usar competências remotas (Pitfall 6).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| PNG/ZIP/PDF "renomeado" | arquivos binários commitados | gerar bytes em memória no teste (`struct`+`zlib` para PNG mínimo, `zipfile.ZipFile(io.BytesIO())`, `b"%PDF-1.4\n"+bytes(range(256))*8`) | sem binário no git; assinatura mágica real (`\x89PNG\r\n\x1a\n`, `PK\x03\x04`) que é o que o usuário de fato manda. |
| Provar que o VAPID gerado é utilizável | comparar tamanho de string | `Vapid.from_string(priv).sign({...})` + `ec.derive_private_key(int.from_bytes(priv,"big"), SECP256R1()).public_key()` == pública decodificada | é o caminho que `pywebpush` usa em `routers/push.py`; testa o contrato, não o formato. |
| Entrada interativa de `setup_user` | `subprocess` + stdin | `monkeypatch.setattr(setup_user.getpass, "getpass", ...)` + `monkeypatch.setattr("builtins.input", ...)` | padrão já provado em `test_auth_sessoes.py:259-271`. |
| Fatiar bytes para o limite do importador | gerar 10 MB toda vez | `monkeypatch.setattr(importador, "LIMITE_ARQUIVO_BYTES", 200)` — **funciona** (lido a cada chamada) — e manter o teste existente de 10 MB reais | provado: tamanho exato → 200, +1 byte → 413. |
| Provider de contexto fake | `createContext` espelho | `EstadoProvider` real | contextos não exportados; espelho divergiria do real. |

**Key insight:** o repositório já tem o padrão de cada um desses testes em algum arquivo; a fase é "completar a malha" copiando padrões existentes, não inventar infraestrutura.

## Alvos do TEST-04 (contratos que os testes diretos devem fixar)

Todos medidos por spike (arquivos apagados).

**`cripto.py`** `[VERIFIED: backend/app/cripto.py:20-45]`
- `descriptografar(criptografar(x)) == x`; `criptografar(x) != criptografar(x)` (Fernet usa IV aleatório); `descriptografar("lixo") is None`; token cifrado com outra chave → `None` (trocar `cripto._MASTER_KEY` por `Fernet.generate_key()` via `monkeypatch.setattr`, sem reload).
- `_master_key()` é função pura de ambiente: com `FINCONTROL_FERNET_KEY` explícita devolve `chave.encode()`; sem ela deriva `base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())` de `FINCONTROL_SECRET_KEY`. Usar `monkeypatch.setenv/delenv` e chamar `_master_key()`. O teste de ambiente `test_cripto_segue_funcionando_sem_as_variaveis` em `test_desktop_modo.py` **não** substitui isto (só prova que `_MASTER_KEY` foi resolvida no import).
- Não vazar a chave: assert que o texto cifrado não contém o texto claro.

**`setup_user.py`** `[VERIFIED: backend/app/setup_user.py:1-67]`
- `_pedir_senha`: insiste até senha válida (política `auth._validar_senha`: ≥12, letra, número, especial) e confirmação igual; imprime a razão e `"As senhas não conferem. Tente de novo."` (capturar com `capsys`).
- `main()`: grava `senha_hash` que `auth.ph.verify` aceita; com `input → "S"` grava `totp_secret` (base32) e imprime a URI `otpauth://totp/FinControl:dono?secret=...&issuer=FinControl` (formato do `pyotp.provisioning_uri`; conferir com regex, não com o texto exato); com `"n"` **apaga** `totp_secret` e imprime `"2FA desativado."`; sempre incrementa `refresh_version` e esvazia `refresh_tokens`; `KeyboardInterrupt`/`EOFError` → `SystemExit` com `"Cancelado — nada foi alterado."` **e o banco intacto** (senha antiga continua válida).
- Já existe `test_setup_user_bumpa_refresh_version` (`test_auth_sessoes.py:259`); `test_setup_user.py` cobre o resto e **não** o repete. O `banco_limpo` reescreve `senha_hash` no teste seguinte, então alterar a senha aqui não vaza.

**`gerar_vapid.py`** `[VERIFIED: spike — saída "FINCONTROL_VAPID_PUBLIC=<87 chars>" e "FINCONTROL_VAPID_PRIVATE=<43 chars>"]`
- `capsys` → duas linhas `FINCONTROL_VAPID_PUBLIC=` / `FINCONTROL_VAPID_PRIVATE=`; pública decodifica (base64url sem padding) para 65 bytes começando em `0x04`; privada para 32 bytes; a pública deriva da privada (ver Don't Hand-Roll); `Vapid.from_string(priv).sign(...)` devolve `Authorization`; duas execuções dão pares diferentes.

**`dashboard.py`** `[VERIFIED: backend/app/routers/dashboard.py:1-89]`
- `GET /api/dashboard/{comp}` com competência inválida (`2026-13`, `2026-8`) → 400 `"Competência deve estar no formato YYYY-MM"`; sem login → 401/403.
- Totais: `entradas_cents`, `variaveis_cents` (exclui `desdobrado = 1`), `fixas_cents` (soma de `lancamentos_fixos` da competência), `saldo_cents = entradas − fixas − variaveis`.
- Gera `lancamentos_fixos` on-access (idempotente: duas chamadas não duplicam).
- `proximos_vencimentos`: fixa **paga** não entra mas **conta** em `fixas_cents`; compromisso com `falta_cents = valor_total − soma(variaveis ligadas)`; quitado some; compromisso **sem valor** (`valor_total_cents` NULL, migration 016) aparece com `valor_cents: null`; sem `data_limite` fica fora; ordenado por `(vencimento, nome)`.
- Arranjo por SQL direto (como `test_busca.py`) com `limpar_movimento`; colunas: `contas_fixas(nome, valor_estimado_cents, dia_vencimento)`, `lancamentos_fixos(conta_fixa_id, competencia, valor_cents, data_pagamento)`, `compromissos(nome, credor, valor_total_cents, data_limite, ativo)`, `lancamentos_variaveis(descricao, valor_cents, data, compromisso_id, desdobrado)`, `entradas(descricao, valor_cents, data)` `[VERIFIED: migrations 001, 010, 016, 022]`.

**`ics.py`** `[VERIFIED: backend/app/ics.py + spike]`
- `gerar_feed(db)` usa `hoje()` do módulo (`ics.py:72`), **não** recebe data: fixar com `monkeypatch.setattr(ics, "hoje", lambda: date(2026, 8, 15))` (padrão já usado em `test_compromissos_integracao.py`, que importa `ics`). Com isso: 7 competências (`2026-08` … `2027-02`) por conta fixa ativa; `UID:fixa-<id>-<AAAA-MM>@fincontrol`; `DTSTART;VALUE=DATE:20260810`, `DTEND` = dia seguinte; `VALARM` com `TRIGGER:-P3D` só quando `lembrete_dias_antes > 0` e não pago; pago → `✅ ` no resumo e sem alarme; conta inativa fora; meta ativa vira `UID:meta-<id>@fincontrol` com `TRIGGER:-P7D`; meta com prazo inválido é pulada sem derrubar o feed.
- Escape RFC 5545 (`,` `;` `\` `\n`): `"Internet, fibra; ótima"` → `Internet\, fibra\; ótima`. Dobra de linha: nenhuma linha física > 75 octetos UTF-8 (usar nome longo com acentos/emoji); continuação começa com espaço; fim de linha `\r\n`; começa `BEGIN:VCALENDAR`, termina `END:VCALENDAR\r\n`.
- Rota pública: `GET /calendar/{token}.ics` com o token de `GET /api/calendario` → 200, `text/calendar; charset=utf-8`, `Cache-Control: private, no-store, max-age=0`; token errado → 404 `"Feed não encontrado"`; `POST /api/calendario/regenerar` invalida o token antigo (404).
- **Não** fixar o valor do `DTSTAMP` — só o formato `\d{8}T\d{6}Z`. Ver Pitfall 7.

### Inventário do limiter (TEST-03)

`[VERIFIED: grep em backend/tests e backend/app]`. Estado atual:
- `conftest.banco_limpo` (autouse): `auth.limiter.enabled = False` na entrada (`conftest.py:36`), `True` no teardown (`conftest.py:38`). **Isto é o "documentar quais testes desligam o limiter"**: hoje o desligamento é global e implícito.
- Quem **liga** de volta (cada um reimplementa try/finally ou fixture): `test_limite_429.py` (fixture `limiter_ligado` + falsifica OpenRouter), `test_ia_limite.py` (fixture `limiter_ligado`), `test_importador.py:501` (fixture `limiter_ligado`), `test_access_revogavel.py:222-229` (inline try/finally, `/auth/mfa/desativar`), `test_webauthn.py:61-65,262-266` (`_login_token` desliga → faz login → **religa e deixa ligado pelo resto do teste**: as rotas de passkey rodam sob limite de 10/min).
- Rotas com `@limiter.limit`: 25 decoradores em `auth.py`, `webauthn_routes.py`, `anexos.py`, `ia.py`, `importador.py`.
- `/auth/login` tem **dois** decoradores: `5/minute` por IP (`auth.py:383`) e `30/minute` com `key_func=lambda *_: "login"` (`auth.py:384`, teto global). **Nenhum teste exercita `/auth/login` com o limiter ligado.**

Plano recomendado: (1) mover a fixture para `conftest.py` como `limiter_ligado` única (zera contadores, liga, restaura `enabled=False` no fim — o `banco_limpo` religa depois) e apagar as 3 cópias locais (as fixtures locais de mesmo nome sobrescreveriam a do conftest); `test_limite_429.py` mantém só o falso-OpenRouter em fixture própria que **depende** de `limiter_ligado`; (2) docstring no `banco_limpo` com a tabela "arquivo → como liga → por quê"; (3) `test_login_429`.

Comportamento a fixar em `/auth/login` `[VERIFIED: spike]`: 5 tentativas com senha errada → 401 cada; a 6ª → 429, `Retry-After: "60"`, corpo `{"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."}`; com a senha **certa** a 6ª também é 429 (o limite conta tentativas, não falhas); após `auth.limiter.reset()` volta a 200. Usar o cliente cru (`cliente`), não `autenticado`.
**Cuidado de escopo:** SEC-02 (Fase 5) vai separar o limite por IP do global. O teste da Fase 2 deve afirmar só o comportamento "mesma origem, 6ª tentativa no minuto → 429 + `Retry-After`", **sem** afirmar quantos dos 5/30 vêm de qual decorador; assim a Fase 5 só acrescenta o caso do teto global.

### Alvos do TEST-06 (importador) `[VERIFIED: backend/app/routers/importador.py + spike]`
- Constantes: `LIMITE_ARQUIVO_BYTES = 10 * 1024 * 1024`, `MAX_LINHAS = 2000` (`importador.py:56-57`). `LIMITE_ARQUIVO_BYTES` é lido a cada requisição (linha 504-505) → monkeypatch funciona; `MAX_LINHAS` entra em `Field(max_length=MAX_LINHAS)` (linha 477) → só vale o número real.
- Já coberto (não repetir): 413 com 10 MB (`test_arquivo_grande_demais_e_413`), binário `bytes(range(256))*4` → 422, arquivo vazio, OFX SGML/XML/XXE, dedupe, regras, teto 10/min.
- **Faltam:** (a) fixtures realistas em arquivo (OFX 1.x SGML de banco com `OFXHEADER`, `CHARSET:1252` e acentos em latin-1; OFX 2.x XML com `<?xml?>`; CSV `;` com BOM + `R$` + parênteses contábeis + datas `DD/MM/AAAA`; CSV `,` ponto-decimal; extrato com linha inválida no meio) — os `OFX_HEADER`/`CSV_PTBR` atuais são strings embutidas mínimas; (b) **fronteira do limite**: com `LIMITE_ARQUIVO_BYTES=200` monkeypatchado, arquivo de exatamente 200 bytes → 200 e 201 → 413 (medido); (c) `MAX_LINHAS`: `/confirmar` com 2000 linhas → 200 `{"inseridos": 2000, ...}`, com 2001 → 422 (`too_long`, nada gravado: conferir `importacoes` vazia e contagem de `lancamentos_variaveis`); (d) **binário renomeado** parametrizado: PNG, ZIP, PDF × `.csv`/`.ofx` → 422 com `"arquivo ilegável"` e **nada** gravado (medido: todos `422 arquivo ilegável: nenhuma linha com data e valor reconhecidos`); a detecção é por conteúdo, nunca pelo nome da extensão — o teste prova justamente isso (nome `.ofx` com CSV válido → `formato: "csv"`; nome `.csv` com OFX válido → `formato: "ofx"`).
- Para o teste de 2000 linhas de `/confirmar`, montar as linhas direto (`{"data","valor_cents","descricao","sinal","conta_id"}` com descrições distintas para não colidir no dedupe) — evita parsear 2000 linhas de CSV. Para provar o caminho completo, um CSV de 500 linhas por `/analisar` → `/confirmar` com as linhas devolvidas (usa `corpo_linha`, já em `test_importador.py`).

## Common Pitfalls

### Pitfall 1: `python3` da máquina não reproduz a CI
**What goes wrong:** no 3.13/SQLite 3.45.3 a suíte atual tem `15 failed, 35 errors` (primeiro: `sqlite3.OperationalError: unrecognized token: "25_000"` em `test_busca.py:14`), e a falha deixa uma conexão com transação aberta → `database is locked` em cascata em dezenas de testes alheios.
**Why:** literais numéricos com `_` em SQL só existem no SQLite ≥ 3.46.
**How to avoid:** verificar com `uv venv --python 3.12 /tmp/fcvenv12 && uv pip install --python /tmp/fcvenv12/bin/python --require-hashes -r backend/requirements-dev.lock` (SQLite 3.53.1, mesmo Python da CI): **722 passed, 1 skipped, 45 s**. Em testes novos, passar valores por `?` (ou `25000` sem `_`), nunca `_` dentro de SQL.
**Warning signs:** muitos `database is locked` sem relação entre si.

### Pitfall 2: "criar, editar e excluir" no `AddTransacaoModal`
**What goes wrong:** o plano promete teste de editar/excluir do modal; ele só cria. `[VERIFIED: AddTransacaoModal.tsx — só POSTs; único uso em App.tsx:186]`.
**How to avoid:** modal = criar (4 tipos + validação + erro); editar/excluir = páginas (tabela do Pattern 2). Registrar no plano que o critério 2 é atendido pela união.

### Pitfall 3: fixar o texto do dashboard zerado
O texto `"No ritmo atual, fecha o mês com economia."` aparece com `saldo_cents >= 0`, inclusive tudo zerado `[VERIFIED: Dashboard.tsx, ramo `atual.saldo_cents >= 0`]`. É o BUG-03 (Fase 3). Testar zerado só por ausência de `NaN`/`undefined`/`Infinity` e pelos rótulos estáveis; testar saldo positivo/negativo com valores não nulos (`"Economia mensal"` × `"Faltando no mês"`, que são o que BUG-03 não muda).

### Pitfall 4: `/analisar` não limita linhas; `MAX_LINHAS` só vale no `/confirmar`
**What goes wrong:** um teste "analisar recusa >2000 linhas" falharia (medido: 2001 linhas → 200 com 2001 linhas). Mudar produção para fazê-lo passar viola o escopo.
**How to avoid:** fixar o que existe (`/confirmar` 2000 ok / 2001 → 422) e registrar no SUMMARY da fase: "`/analisar` aceita > `MAX_LINHAS`; o usuário só descobre no confirmar". Candidato às Fases 3–5 (não está em nenhum requisito hoje).

### Pitfall 5: `brl()` usa espaço não separável
`toLocaleString("pt-BR", {style:"currency"})` produz `R$` + U+00A0 + valor. Comparar com `getByText("R$ 5.000,00")` pode falhar se o normalizador não tratar NBSP `[ASSUMED]`. Preferir regex (`/R\$\s*5\.000,00/`, `\s` casa NBSP) ou importar `brl` do módulo real (já disponível pelo spread) para montar o esperado.

### Pitfall 6: `status` ("pendente"/"atrasado") depende do relógio do servidor
`status_lancamento` usa `hoje()` real (`util.py`). Em `test_dashboard.py` use competências bem distantes (ex.: `2020-01` → tudo `atrasado`; `2099-01` → `pendente`) ou `monkeypatch.setattr(util, "hoje", ...)` **no módulo `util`** (o `dashboard` importa `status_lancamento`, que resolve `hoje` no módulo `util`). Nunca assert dependente do mês atual.

### Pitfall 7: `DTSTAMP` do `.ics` está errado (não fixar; registrar)
`ics.py:73`: `datetime.now(TZ).strftime("%Y%m%dT%H%M%SZ")` rotula hora de São Paulo com `Z` (UTC). Medido: máquina `15:37 -03` gerou `DTSTAMP:20261219T153746Z` (UTC real: `18:37`). O teste afirma só o formato por regex; registrar o desvio de 3 h no SUMMARY (candidato a fase futura; RFC 5545 exige UTC com `Z`).

### Pitfall 8: `vi.resetModules()` + mocks hoisted no `main.test.tsx`
O boot roda ao importar `main.tsx`; cada teste faz `vi.resetModules()` e `await import("./main")` dentro de `act`. `vi.mock` precisa estar no topo do arquivo (hoisted) e usar o objeto `m` de `vi.hoisted` — copiar o bloco atual, só trocando `../` por `./`. Não deixar `vi.spyOn(ReactDOM, "createRoot")` sem o `afterEach` que desmonta as raízes (vazaria listeners de `visibilitychange` entre casos).

### Pitfall 9: `confirm()` e `window.location` no jsdom
`confirm` não está implementado no jsdom (imprime erro e devolve falso): sempre `vi.stubGlobal("confirm", vi.fn(() => true|false))` e `vi.unstubAllGlobals()` no `afterEach`. Navegação (`window.location.href = ...`) já tem o helper `capturarNavegacao`.

### Pitfall 10: estado do limiter vazando entre testes
O `banco_limpo` termina com `limiter.enabled = True` (produção) e o próximo teste começa com `False`. Um teste que liga sem `auth.limiter.reset()` herda contadores da fatia `"login"` (global 30/min) e de `127.0.0.1`/`testclient`. A fixture única deve chamar `reset()` na entrada **e** na saída (é o que as três cópias já fazem).

## Code Examples

### Limiter: fixture única + teste de `/auth/login` (backend)
```python
# conftest.py — acrescentar ao lado de banco_limpo
@pytest.fixture
def limiter_ligado():
    """Liga o rate limit SÓ dentro do teste (o banco_limpo o desliga em todos os outros).

    Zera os contadores na entrada e na saída: sem isso as tentativas de um teste
    contam no seguinte. O banco_limpo religa o limiter no teardown dele.
    """
    auth.limiter.reset()
    auth.limiter.enabled = True
    yield
    auth.limiter.reset()
    auth.limiter.enabled = False
```
```python
# test_login_429.py
from .conftest import SENHA

def test_sexta_tentativa_de_login_no_minuto_e_429_com_retry_after(cliente, limiter_ligado):
    """O teto de login (força bruta) precisa existir de verdade, e não só no decorador."""
    codigos = [cliente.post("/api/auth/login", json={"senha": "errada-12345!"}).status_code for _ in range(5)]
    r = cliente.post("/api/auth/login", json={"senha": "errada-12345!"})
    assert codigos == [401] * 5, codigos
    assert r.status_code == 429, r.text
    assert r.headers["Retry-After"] == "60"
    assert r.json() == {"detail": "Muitas tentativas. Aguarde um minuto e tente de novo."}

def test_o_limite_conta_tentativas_e_nao_so_falhas(cliente, limiter_ligado):
    for _ in range(5):
        cliente.post("/api/auth/login", json={"senha": "errada-12345!"})
    assert cliente.post("/api/auth/login", json={"senha": SENHA}).status_code == 429
```
Fonte: comportamento medido por spike nesta sessão; padrão do repo em `test_access_revogavel.py:217-230`.

### Importador: binário renomeado, sem arquivo binário no git
```python
import io, struct, zipfile, zlib
import pytest

def _png_minimo() -> bytes:
    def bloco(tipo, dados):
        corpo = struct.pack(">I", len(dados)) + tipo + dados
        return corpo + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + bloco(b"IEND", b""))

def _zip_minimo() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("extrato.csv", "01/11/2026;x;1,00\n")
    return buf.getvalue()

@pytest.mark.parametrize("nome", ["extrato.csv", "extrato.ofx"])
@pytest.mark.parametrize("conteudo", [_png_minimo(), _zip_minimo(), b"%PDF-1.4\n" + bytes(range(256)) * 8],
                         ids=["png", "zip", "pdf"])
def test_binario_com_extensao_de_extrato_e_rejeitado_e_nada_grava(autenticado, nome, conteudo):
    r = analisar(autenticado, conteudo, nome=nome)           # helper de test_importador.py
    assert r.status_code == 422, r.text
    assert "arquivo ilegável" in r.json()["detail"]
```
Medido: todas as 6 combinações dão `422 arquivo ilegável: nenhuma linha com data e valor reconhecidos`. (Reaproveitar `analisar`/`confirmar`/`corpo_linha` movendo-os para `conftest.py` **ou** importando de `.test_importador`; não copiar.)

### `ics` com relógio fixo e data de vencimento verificável
```python
from datetime import date
from app import ics

def test_feed_de_conta_fixa_tem_evento_por_mes_com_alarme(db, monkeypatch):
    monkeypatch.setattr(ics, "hoje", lambda: date(2026, 8, 15))   # gerar_feed não recebe a data
    db.execute("INSERT INTO contas_fixas (nome, valor_estimado_cents, dia_vencimento, lembrete_dias_antes) "
               "VALUES ('Internet, fibra; ótima', 12990, 10, 3)")
    db.commit()
    feed = ics.gerar_feed(db)
    assert "DTSTART;VALUE=DATE:20260810" in feed and "DTEND;VALUE=DATE:20260811" in feed
    assert "SUMMARY:Internet\\, fibra\\; ótima — R$ 129\\,90" in feed
    assert "TRIGGER:-P3D" in feed
    assert feed.count("BEGIN:VEVENT") == 7                    # MESES_A_FRENTE + 1
    assert all(len(l.encode()) <= 75 for l in feed.split("\r\n"))
```
Fonte: saída observada no spike (UIDs `fixa-1-2026-08@fincontrol` … , `\,`/`\;` escapados).

### `setup_user` sem terminal
```python
def test_sem_2fa_apaga_o_segredo_antigo(cliente, monkeypatch):
    senhas = iter(["NovaSenha-1234", "NovaSenha-1234"])
    monkeypatch.setattr(setup_user.getpass, "getpass", lambda *a, **k: next(senhas))
    monkeypatch.setattr("builtins.input", lambda *a, **k: "n")
    setup_user.main()
    db = connect(); assert auth.config_get(db, "totp_secret") is None; db.close()
```
Fonte: padrão `test_auth_sessoes.py:259-271`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `Login.test.tsx` testando Login **e** boot do `main.tsx` | arquivo por unidade (`main.test.tsx`) | esta fase | falha do boot aponta o arquivo certo |
| Limiter desligado implicitamente em todos os testes; 3 fixtures `limiter_ligado` iguais | 1 fixture no `conftest.py` + tabela documentada | esta fase | Fase 5 (SEC-02) muda um lugar só |
| `TESTING.md` (mapa) diz ~515 backend / ~193 frontend | medido hoje: 722 backend (+1 skip), 210 frontend (19 arquivos) | mapa de 2026-12-19 está defasado | usar os números medidos como baseline da fase |

**Deprecated/outdated:** nada a evitar; as libs em uso são as atuais do lock.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | O normalizador padrão do Testing Library colapsa NBSP (U+00A0) como espaço, então `getByText("R$ 5.000,00")` funcionaria | Pitfall 5 | Baixo: o plano já recomenda regex/`brl` importado; só muda a ergonomia. |
| A2 | Dashboard/Entradas/Variaveis/ContasFixas são "as páginas principais" (CONTEXT.md deixa a escolha com o planejador) | Pattern 2 | Médio: se o dono contava Compromissos/Metas, a cobertura fica menor que a esperada. |
| A3 | Mover `analisar/confirmar/corpo_linha` de `test_importador.py` para o `conftest.py` é aceitável (versus importar de `.test_importador`) | Code Examples | Baixo: é só organização; ambas as opções funcionam. |
| A4 | `Variaveis`: desdobrar é caso de "editar" suficiente para o critério 2, além do PATCH inline de categoria/conta | Pattern 2 | Baixo/médio: se o dono espera edição de descrição/valor, **não existe** tela para isso hoje (editar valor/descrição de variável não está em nenhuma UI lida) — não é lacuna de teste. |

## Open Questions (RESOLVED)

1. **Corrigir ou só registrar o `DTSTAMP` do `.ics` e a ausência de teto de linhas em `/analisar`?**
   - RESOLVED: só registrar o `DTSTAMP` e a ausência do teto `MAX_LINHAS` em `/analisar` nos SUMMARYs (02-07 e 02-08); nenhuma mudança em `backend/app/`.
   - What we know: ambos são comportamento atual, medido; CONTEXT.md manda registrar em SUMMARY e não corrigir produção nesta fase, "salvo trivial e necessário".
   - What's unclear: se o dono quer um item de backlog formal.
   - Recommendation: registrar os dois no SUMMARY da fase (com a evidência acima) e **não** tocar `backend/app/`. O `DTSTAMP` é trivial, mas não é necessário para nenhum teste passar.
2. **Quantos casos por página?** CONTEXT.md deixa a granularidade com o planejador. Recomendação: ~5–8 casos por página/modal (tabela do Pattern 2), cada um com uma razão de existir de uma linha.
   - RESOLVED: ~5–8 casos por página/modal; as páginas "principais" são Dashboard, Entradas, Variaveis e ContasFixas (planos 02-02 a 02-04).
3. **`conftest.py` ou `.test_importador` como casa dos helpers `analisar/confirmar`?** Ver A3; recomendação: `conftest.py` (assim `test_importador_limites.py` não importa de outro arquivo de teste).
   - RESOLVED: o 02-08 importa `analisar`, `confirmar` e `corpo_linha` de `.test_importador` (`from .test_importador import ...`), porque o 02-05 é dono do `conftest.py` e roda antes; nenhum helper é movido.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Node | vitest/eslint/tsc | ✓ | v22.22.3 | — |
| vitest (local) | frontend | ✓ | 4.1.11 | — |
| `uv` | venv 3.12 reprodutível | ✓ | `/opt/homebrew/bin/uv` | `python3.13 -m venv` (falha 15+35 testes por SQLite 3.45.3: Pitfall 1) |
| CPython 3.12 (via `uv`) | backend como na CI | ✓ (baixado) | 3.12.14, SQLite 3.53.1 | — |
| Venv de verificação | pytest/ruff | ✓ (temporário, fora do repo) | `/tmp/fcvenv12` (lock com hash) | recriar com o comando do Pitfall 1 |
| Rede (PyPI) | criar o venv | ✓ | — | — |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** `backend/.venv` não existe no repositório local; use o venv do Pitfall 1 (o `/tmp` pode sumir — recriar).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (backend), vitest 4.1.11 + jsdom + Testing Library (frontend) |
| Config file | backend: nenhum (tudo em `tests/conftest.py`; `ruff.toml` para lint); frontend: nenhum `test:` em `vite.config.ts`, sem setup file |
| Quick run command | `cd frontend && npx vitest run <arquivo>` / `cd backend && /tmp/fcvenv12/bin/python -m pytest tests/<arquivo>.py -q -p no:cacheprovider` |
| Full suite command | `cd frontend && npm run lint && npx tsc --noEmit && npx vitest run` ; `cd backend && /tmp/fcvenv12/bin/ruff check . && /tmp/fcvenv12/bin/python -m pytest tests -q` |
| Baseline medido | backend **722 passed, 1 skipped (45 s)**; ruff verde; frontend **210 passed / 19 arquivos (~2 s)** |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TEST-01 | boot (3 plataformas × 3 casos) e resume do `main.tsx` em arquivo próprio; Login só Login | component/boot (jsdom) | `cd frontend && npx vitest run src/main.test.tsx src/pages/Login.test.tsx` (esperado: 11 + 6 = 17) | ❌ Wave 0 (`main.test.tsx`) |
| TEST-02 | criar (modal: 4 tipos), editar/excluir (páginas), validação, 409/erro | component (jsdom) | `cd frontend && npx vitest run src/components/AddTransacaoModal.test.tsx src/pages` | ❌ Wave 0 |
| TEST-03 | 6ª tentativa de login → 429 + `Retry-After`; fixture única; tabela no conftest | integration | `cd backend && python -m pytest tests/test_login_429.py tests/test_limite_429.py tests/test_ia_limite.py tests/test_importador.py tests/test_access_revogavel.py -q` | ❌ Wave 0 (`test_login_429.py`) |
| TEST-04 | cripto, setup_user, gerar_vapid, dashboard, ics | unit/integration | `cd backend && python -m pytest tests/test_cripto.py tests/test_setup_user.py tests/test_gerar_vapid.py tests/test_dashboard.py tests/test_ics.py -q` | ❌ Wave 0 (5 arquivos) |
| TEST-06 | OFX/CSV realistas, `MAX_LINHAS`, `LIMITE_ARQUIVO_BYTES`, binário renomeado | integration | `cd backend && python -m pytest tests/test_importador_limites.py tests/test_importador.py -q` | ❌ Wave 0 (arquivo + `fixtures/`) |

### Sampling Rate
- **Per task commit:** o comando rápido do arquivo tocado (≤ 5 s cada).
- **Per wave merge:** backend `pytest tests -q` (45 s) e frontend `vitest run` (2 s) + `npm run lint` + `npx tsc --noEmit`.
- **Phase gate:** tudo verde (mesmos comandos da CI `testes.yml`) antes de `/gsd-verify-work`; contagem final = 722 + novos / 210 + novos, **sem** teste existente removido exceto os 11 movidos.
- **Mutation sanity (recomendado, 1 por alvo):** para provar que o teste "falha quando o comportamento muda", o executor altera temporariamente uma linha de produção (ex.: `5/minute`→`50/minute`, `MAX_LINHAS`→`2001`, `desdobrado = 0`→removido do SQL do dashboard) e confirma o vermelho, **revertendo em seguida** (não commitar). Ver Security/Validation nota abaixo.

### Wave 0 Gaps
- [ ] `frontend/src/main.test.tsx` — TEST-01
- [ ] `frontend/src/pages/{Dashboard,Entradas,Variaveis,ContasFixas}.test.tsx`, `frontend/src/components/AddTransacaoModal.test.tsx` — TEST-02
- [ ] `backend/tests/conftest.py` (fixture `limiter_ligado` + tabela) e `backend/tests/test_login_429.py` — TEST-03
- [ ] `backend/tests/test_{cripto,setup_user,gerar_vapid,dashboard,ics}.py` — TEST-04
- [ ] `backend/tests/fixtures/*` e `backend/tests/test_importador_limites.py` — TEST-06
- [ ] Framework install: nenhum (tudo instalado)

## Security Domain

`security_enforcement` está habilitado (`security_asvs_level: 1`, `security_block_on: high`). A fase só adiciona testes; a superfície de produção não muda.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | sim (testado, não alterado) | `auth.py` (argon2, TOTP); TEST-03 e `setup_user` protegem o contrato |
| V3 Session Management | sim (`setup_user` derruba sessões) | `_bump_refresh_version`, verificado em teste |
| V4 Access Control | sim | feed `.ics` por token (404 com token errado, token regenerável); dashboard exige login |
| V5 Input Validation | sim | importador: limite de bytes/linhas, DTD/XXE recusado (`defusedxml`), binário rejeitado |
| V6 Cryptography | sim | Fernet em `cripto.py` (não reimplementar; teste só consome) |
| V12 Files/Resources | sim | `LIMITE_ARQUIVO_BYTES` e `MAX_LINHAS` |

### Known Threat Patterns for {FastAPI + SQLite + React}

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Força bruta no login | Spoofing/DoS | `slowapi` 5/min por IP + 30/min global (TEST-03 prova o 429) |
| XXE / bilhão de risadas em OFX | Tampering/DoS | `defusedxml`, `forbid_dtd=True` (já testado; manter) |
| Upload gigante/binário disfarçado | DoS | teto de 10 MB + decodificação utf-8→latin-1 + triagem de linhas (TEST-06) |
| Token do `.ics` adivinhado/vazado | Information disclosure | `secrets.compare_digest`, `no-store`, `regenerar` (TEST-04) |
| Vazamento de segredo em teste | Information disclosure | chaves VAPID/Fernet de teste são descartáveis (`generate_key`), nunca valor de produção; nenhuma impressão de chave em log de falha de teste |

Nota: os testes de mutação sanity do plano **não** devem ser commitados; o diff final só contém arquivos `test*`, `conftest.py`, `fixtures/` e `*.test.tsx`.

## Sources

### Primary (HIGH confidence)
- Código lido nesta sessão: `frontend/src/main.tsx`, `pages/Login.test.tsx`, `pages/{Entradas,Variaveis,ContasFixas,Dashboard}.tsx`, `components/AddTransacaoModal.tsx`, `estado.tsx`, `components/Toast.tsx`, `components/ContaSelect.tsx`, `api.ts` (`brl`, `paraCents`, `ehConflito`), `bloqueio.ts`; `backend/app/{auth,cripto,setup_user,gerar_vapid,ics,util}.py`, `routers/{dashboard,calendario,importador}.py`, `main.py:118-140`; `backend/tests/{conftest,test_limite_429,test_importador,test_access_revogavel,test_auth_sessoes}.py`; `.github/workflows/testes.yml`; `frontend/eslint.config.js`, `backend/ruff.toml`; `.planning/codebase/TESTING.md`.
- Execuções desta sessão: `npx vitest run` (210 passed, 19 arquivos), `pytest tests` no venv 3.12 do lock (722 passed, 1 skipped, 45 s), `ruff check .` (verde), `pytest` no python 3.13/SQLite 3.45.3 (15 failed, 35 errors), 3 spikes descartáveis (2 frontend, 3 backend; arquivos apagados — `git status` limpo de arquivos de código).

### Secondary (MEDIUM confidence)
- Nenhuma fonte externa foi necessária: a fase usa só ferramentas já instaladas e padrões do próprio repositório.

### Tertiary (LOW confidence)
- Comportamento do normalizador de texto do Testing Library com NBSP (A1) — não verificado.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — nada novo; versões lidas dos locks e do runner.
- Architecture / padrões de teste: HIGH — cada padrão foi executado em spike verde antes de ser recomendado.
- Pitfalls: HIGH — 1, 2, 3, 4, 6, 7, 10 medidos/lidos; 5 é MEDIUM (A1).
- Escolha das "páginas principais": MEDIUM (A2, discrição do planejador).

**Research date:** 2026-12-19
**Valid until:** 2027-01-18 (30 dias; base estável. Reabrir antes se a Fase 3 mexer em `Dashboard.tsx`/`OfflineBar` ou a Fase 4 em `main.py`/`conftest.py`).
