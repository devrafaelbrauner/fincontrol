# Phase 3: Bugs Conhecidos do Cliente - Pattern Map

**Mapped:** 2026-12-19
**Files analyzed:** 16 (11 modificados, 1 novo de teste de componente, 4 arquivos de teste existentes a estender/ajustar)
**Analogs found:** 16 / 16 (todos os caminhos abaixo estão em `git ls-files`; todos relativos a `frontend/`)

Fase só-cliente (React 18 + TS, vitest + jsdom + fake-indexeddb). Nenhuma dependência nova. Código, comentários e textos em português (convenção do repo: comentários explicam o *porquê*, `// @vitest-environment jsdom` por arquivo de teste de DOM).

## File Classification

| New/Modified File (em `frontend/src/`) | Role | Data Flow | Closest Analog | Match Quality |
|----------------------------------------|------|-----------|----------------|---------------|
| `offline/banco.ts` (Armazem.adicionar, migração v3, memória com contador) | model/storage | CRUD (IndexedDB transacional) | `offline/banco.ts` (`migrarFila` v1→v2, `ArmazemIndexedDB.com`) — mesmo arquivo | exact (self) |
| `offline/fila.ts` (`enfileirar` via `adicionar`, sem `proximoId`, `atualizarItem` com formato v3) | service | CRUD | `offline/fila.ts` (mesmo arquivo) | exact (self) |
| `offline/estadoOffline.ts` (campo `recusadas`) | store | pub-sub (`useSyncExternalStore`) | `offline/estadoOffline.ts` campo `conflitos` | exact (self) |
| `offline/sincronizador.ts` (ramo 429, `esperaDoRetryAfter`, `Resultado.retryAfterMs`, colapsar ramo duplicado) | service | batch / request-response | `offline/sincronizador.ts` ramo 5xx (`marcarErro`) + ramo 401 | exact (self) |
| `api.ts` (`executarDaFila` lê `Retry-After`; `sincronizar()` reagenda com `naoAntesDe`; hook de teste) | service | request-response + event-driven (timer) | `api.ts` `sincronizar()` single-flight (L383-394) + `_definirBackendParaTeste`/`_definirArmazemParaTeste` | exact (self) |
| `components/OfflineBar.tsx` (bloco "recusadas", confirmação inline) | component | event-driven (UI) | `components/OfflineBar.tsx` bloco de conflitos + `components/AvisoSair.tsx` (`contarFila`, `recusadas`, `ocupado`, efeito `[estado]` com flag `vivo`) | exact |
| `app.css` (`.offline-erro`, `.offline-recusadas`, `.offline-confirma`, `@media (pointer: coarse)`) | config (estilo) | — | `app.css` L1148-1158 (`.offline-*`) e L336-355 (`.btn`, `.btn-perigo`) | exact |
| `pages/Dashboard.tsx` (estado zerado do hero) | component | request-response (render) | `pages/Dashboard.tsx` L242-259 (mesmo arquivo; ramo `saldo_cents >= 0`) | exact (self) |
| `offline/offline.test.ts` (+concorrência memória, +429, +`esperaDoRetryAfter`, +contador não reaproveita) | test | unit | `offline/offline.test.ts` "5xx vira erro retentável…" / "422 vira erro permanente…" | exact |
| `offline/banco.idb.test.ts` (ajustes + migração v2→v3 + concorrência IDB) | test | integration (fake-indexeddb) | `offline/banco.idb.test.ts` `abrirV1` / `describe("migração do banco v1 → v2")` | exact |
| `components/OfflineBar.test.tsx` **(NOVO)** | test | component (jsdom) | `components/AvisoSair.test.tsx` | role-match (mesmo domínio: fila/estadoOffline/mock de `../api`) |
| `pages/Dashboard.test.tsx` (fixar mês zerado + casos parciais) | test | component (jsdom) | `pages/Dashboard.test.tsx` `comAgosto`/`rotulo`/`heroValor`/`zerado` | exact (self) |
| `api.test.ts` (429 + `Retry-After` com fake timers) | test | unit | `api.test.ts` "escrita enfileirável sem backend pronto…" (L318-338) + `describe("desktop: backend local")` helpers `json`, `chamadas` | role-match |
| `components/AvisoSair.test.tsx`, `sessaoOffline.test.ts` | test | unit | n/a (só **rodar** para confirmar; `Resultado` ganha campo opcional; `{...armazemMemoria(), limpar}` em `sessaoOffline.test.ts:120` continua válido se `Armazem` ganhar `adicionar`) | verificar |

---

## Pattern Assignments

### `offline/banco.ts` (storage, CRUD) — BUG-01

**Analog:** o próprio arquivo — `migrarFila` (v1→v2) é o molde da migração v3; `com()` é o molde de `adicionar`.

**Padrão de migração existente a ESTENDER** (`banco.ts` L26-47) — o mesmo esqueleto `getAll().onsuccess → deleteObjectStore → createObjectStore → put`:
```ts
function migrarFila(db: IDBDatabase, tx: IDBTransaction): void {
  if (!db.objectStoreNames.contains(LOJA_FILA)) {
    db.createObjectStore(LOJA_FILA, { keyPath: KEY_PATH });
    return;
  }
  const velha = tx.objectStore(LOJA_FILA);
  if (velha.keyPath === KEY_PATH) return;
  const todos = velha.getAll();
  todos.onsuccess = () => {
    db.deleteObjectStore(LOJA_FILA);
    const nova = db.createObjectStore(LOJA_FILA, { keyPath: KEY_PATH });
    for (const r of todos.result as { chave?: unknown; valor?: unknown }[]) {
      if (typeof r?.chave === "string" && r.valor !== undefined) nova.put({ chave: r.chave, valor: r.valor });
    }
  };
}
```
Mudar para v3: `VERSAO = 3`; config `{ keyPath: "id", autoIncrement: true }`; guarda "já migrada" = `velha.keyPath === "id" && velha.autoIncrement` (a v1 também tem `keyPath === "id"` — checar `autoIncrement`, Pitfall 2); `put(valor)` ordenado por `id` para os com `Number.isInteger(id) && id > 0`, `add(resto-sem-id)` para legíveis sem id válido, descartar só registros sem `valor` objeto. Esqueleto completo validado em spike: 03-RESEARCH.md §"Code Examples — Migração v3". Atualizar o comentário de cabeçalho de versão (v1→v2→v3) — hoje só descreve v1→v2.

**`onupgradeneeded` existente — manter** (L55-59): `cache` continua `{ keyPath: "chave" }`; só `migrarFila` muda.
```ts
req.onupgradeneeded = () => {
  const db = req.result;
  if (!db.objectStoreNames.contains(LOJA_CACHE)) db.createObjectStore(LOJA_CACHE, { keyPath: KEY_PATH });
  migrarFila(db, req.transaction!);
};
```

**Helper transacional a REUSAR para `adicionar`** (L77-91): `com<T>(loja, modo, fn)` só resolve no `oncomplete` e devolve `req.result` — para `add()` esse `result` é a chave gerada.
```ts
async adicionar<T extends { id: number }>(loja: string, valor: Omit<T, "id">): Promise<T> {
  const id = await this.com<number>(loja, "readwrite", (s) => s.add(valor));
  return { ...valor, id } as T;
}
```
Para a `fila` v3 não há envelope: `gravar(fila, chave, item)` → `put(item)`; `ler/apagar` com `Number(chave)`; `listar` devolve registros crus. Distinguir por descritor `envelope` por loja dentro de `ArmazemIndexedDB` (decisão do planner; ver Open Question 2 do RESEARCH). `cache` mantém `put({ chave, valor })`.

**Armazém em memória** (L130-143) — acrescentar contador sincrônico por loja:
```ts
export function armazemMemoria(): Armazem {
  const lojas = new Map<string, Map<string, unknown>>();
  const loja = (n: string) => {
    if (!lojas.has(n)) lojas.set(n, new Map());
    return lojas.get(n)!;
  };
  return {
    ler: async (l, c) => loja(l).get(c) as never,
    gravar: async (l, c, v) => { loja(l).set(c, v); },
    listar: async (l) => [...loja(l).values()] as never,
    apagar: async (l, c) => { loja(l).delete(c); },
    limpar: async (l) => { loja(l).clear(); },
  };
}
```
Novo: `const seq = new Map<string, number>()`; `adicionar` incrementa e grava **sem `await` entre ler o contador e gravar** (atômico no event loop); `gravar` com `id` numérico faz `seq = max(seq, id)`; `apagar`/`limpar` **não** reduzem o contador (igual a `clear()` do IDB).

---

### `offline/fila.ts` (service, CRUD) — BUG-01

**Analog:** o próprio arquivo.

**Remover por completo** `proximoId` (L33-36) e trocar o corpo de `enfileirar` (L38-50):
```ts
// ANTES (corrida: leitura e escrita em operações separadas)
const item: ItemFila = { id: await proximoId(), method: novo.method, ... status: "pendente" };
await armazem().gravar(LOJA_FILA, String(item.id), item);
return item;
```
```ts
// DEPOIS
const semId: Omit<ItemFila, "id"> = {
  method: novo.method, path: novo.path, body: novo.body ?? null,
  ifMatch: novo.ifMatch ?? null, criadoEm: new Date().toISOString(), status: "pendente",
};
return armazem().adicionar<ItemFila>(LOJA_FILA, semId);
```
**Manter as demais APIs** (`removerItem`, `marcarErro`, `marcarPermanente`, `descartarConflito`, `listarFila` ordenada por `id`): `atualizarItem` (L68-73) continua `gravar(LOJA_FILA, String(id), { ...item, ...patch })` — com o descritor v3 isso vira `put(item)` (item carrega `id`). Pitfall 7: leitura-depois-escrita em `atualizarItem` é risco residual **fora do escopo**.

`removerItem(id)` (L61-63) **já é o "descartar" que a OfflineBar vai usar** — não criar função nova.

---

### `offline/estadoOffline.ts` (store, pub-sub) — BUG-02

**Analog:** o próprio arquivo, campo `conflitos` (L8-16, L40-48).

```ts
export interface EstadoOffline {
  offline: boolean;
  pendentes: number;
  conflitos: number;
  /** ISO do último snapshot servido do cache (null = nada do cache em uso). */
  cacheEm: string | null;
}
let estado: EstadoOffline = { offline: false, pendentes: 0, conflitos: 0, cacheEm: null };
...
export async function atualizarContadores(): Promise<void> {
  const itens = await listarFila();
  definir({
    pendentes: itens.filter((i) => i.status === "pendente" || i.status === "erro").length,
    conflitos: itens.filter((i) => i.status === "conflito").length,
  });
}
```
Adicionar `recusadas: number` (valor inicial `0` no literal; `itens.filter((i) => i.status === "permanente").length`). **Regra do snapshot:** `useSyncExternalStore` exige objeto trocado inteiro (`definir` já faz `{ ...estado, ...patch }`) — não mutar. Verificar outros literais de `EstadoOffline` (grep `pendentes: 0` em testes) ao adicionar o campo obrigatório.

---

### `offline/sincronizador.ts` (service, batch) — BUG-02 (429)

**Analog:** o próprio arquivo — ramo 5xx (marcarErro + `erros += 1`) e ramo de rede para o formato de `Resultado`/early-exit.

**Cabeçalho de política** (L5-18): atualizar a lista ("429: erro retentável; para o replay e respeita `Retry-After`").

**`RespostaFila` / `Resultado`** (L20-37): adicionar campos **opcionais** (para que literais existentes — `AvisoSair.test.tsx:23` `resultado()` — continuem válidos):
```ts
export interface RespostaFila { status: number; detail?: string; retryAfter?: string | null; }
export interface Resultado { aplicados: number; conflitos: number; erros: number; parouPorRede: boolean; precisaLogin: boolean; retryAfterMs?: number; }
```

**Ramo novo ANTES do 4xx genérico** (a cadeia atual, L74-95, trata 429 como `permanente`; também tem dois ramos finais idênticos que devem colapsar num só `else` — Pitfall 8):
```ts
} else if (resposta.status >= 500) {
  await marcarErro(item.id, resposta.detail ?? `HTTP ${resposta.status}`);
  erros += 1;
} else if (resposta.status === 429) {          // NOVO, antes do 4xx
  await marcarErro(item.id, resposta.detail ?? "HTTP 429");
  erros += 1;
  retryAfterMs = esperaDoRetryAfter(resposta.retryAfter);
  break; // não return: cai no rabo comum (definirOffline(false), limparCache se aplicados>0, atualizarContadores)
} else {
  await marcarPermanente(item.id, resposta.detail ?? `HTTP ${resposta.status}`);
  erros += 1;
}
```
**NÃO** setar `parouPorRede: true` nem `definirOffline(true)` (faria a barra/`AvisoSair` dizerem "Sem conexão" — falso). O `return` final inclui `retryAfterMs`. `esperaDoRetryAfter(valor, agora = Date.now())` é função pura exportada: vazio/inválido → 60_000; só dígitos → `s*1000`; senão `Date.parse` → `data-agora`; clamp `[1_000, 300_000]` (A1 assumido). Tabela de asserts em RESEARCH §"Parse de Retry-After".

**Early-exit existente a imitar na forma** (rede, L46-49):
```ts
} catch {
  definirOffline(true);
  await atualizarContadores();
  return { aplicados, conflitos, erros, parouPorRede: true, precisaLogin: false };
}
```

---

### `api.ts` (service, request-response + timer) — BUG-02 (429)

**Analog:** o próprio arquivo.

**`executarDaFila`** (L362-378): já tem o `Response`; só acrescentar o header ao ramo `!res.ok`:
```ts
if (!res.ok) {
  const corpo = await res.json().catch(() => null);
  return { status: res.status, detail: mensagemDeErro(corpo?.detail, res.statusText),
           retryAfter: res.headers.get("Retry-After") };   // NOVO
}
```
(Retorno tipado hoje como `Promise<{ status: number; detail?: string }>` — trocar por `RespostaFila`.)

**`sincronizar()` single-flight a ESTENDER** (L384-394):
```ts
let sincronizacaoEmVoo: Promise<Resultado> | null = null;
export function sincronizar(): Promise<Resultado> {
  if (!sincronizacaoEmVoo) {
    sincronizacaoEmVoo = drenarFila(executarDaFila, async () => Boolean(await renovar()))
      .finally(() => { sincronizacaoEmVoo = null; });
  }
  return sincronizacaoEmVoo;
}
```
Acrescentar estado de módulo `naoAntesDe`/`reagendamento` (um único `setTimeout`, `clearTimeout` ao reagendar; **nunca** `setInterval`) e o guarda que devolve `Resultado` sintético com `retryAfterMs: restante` se `Date.now() < naoAntesDe` — esboço completo em RESEARCH Pattern 2. **Hook de teste:** seguir o padrão `_definir…ParaTeste` do repo (`_definirArmazemParaTeste` em `banco.ts`, `_definirBackendParaTeste` em `backendLocal`), p.ex. `_reiniciarSincronizacaoParaTeste()` que zera `naoAntesDe`, limpa o timer e `sincronizacaoEmVoo` (Pitfall 5).

---

### `components/OfflineBar.tsx` (component, event-driven) — BUG-02 (UI)

**Analogs:** o próprio arquivo (bloco de conflitos) **+** `components/AvisoSair.tsx` (efeito com flag de cancelamento e `ocupado`).

**Bloco de conflitos a ESPELHAR** (L50-65):
```tsx
{estado.conflitos > 0 && (
  <div className="offline-conflitos">
    <strong>{estado.conflitos} edição(ões) em conflito</strong>
    <ul>
      {itens.map((i) => (
        <li key={i.id}>
          <span>{i.method} {i.path}</span>
          <button className="btn" onClick={() => aceitarServidor(i.id)}>Atualizar dados</button>
          <button className="btn btn-perigo" onClick={() => manterMinha(i.id)}>Manter minha edição</button>
        </li>
      ))}
    </ul>
  </div>
)}
```
Novo bloco `recusadas` vai **depois** (último), com `className="offline-conflitos offline-recusadas"`, `<p className="offline-erro">`, `<small className="offline-erro">Servidor: {erro}</small>` dentro do `<span>`; estrutura e strings exatas em **03-UI-SPEC.md** (Copywriting §A e "Interaction & Layout Contract") — não replicar aqui; o plano deve citá-lo.

**Efeito de carga — padrão com flag de cancelamento** (AvisoSair.tsx L84-86):
```tsx
contarFila().then((c) => { if (vivo) setContagem(c); }).catch(() => {});
return () => { vivo = false; };
```
Substituir o efeito atual (L17-20, `[estado.conflitos]`) por **um único** efeito `[estado]` que chama `listarFila()` uma vez e separa conflitos e recusadas (sem dupla leitura do IDB):
```tsx
useEffect(() => {
  let vivo = true;
  listarFila().then((todos) => { if (!vivo) return;
    setConflitos(todos.filter((i) => i.status === "conflito"));
    setRecusadas(todos.filter((i) => i.status === "permanente")); }).catch(() => {});
  return () => { vivo = false; };
}, [estado]);
```
**Condição de retorno nulo** (L38): `if (!estado.offline && estado.pendentes === 0 && estado.conflitos === 0 && estado.recusadas === 0) return null;`

**Descartar** — reusar o fluxo de `aceitarServidor` (L22-26): `removerItem(id)` → `atualizarContadores()` → `window.dispatchEvent(new Event("fincontrol:atualizar"))` → `useToast()` (`"ok"`/`"erro"`; importar de `./Toast`, mesmo padrão de `AddTransacaoModal.tsx:8,24`). Falha: **não engolir** — toast de erro, item permanece, botões habilitados. Estado de UI: `confirmando: number | null`, `descartando: number | null`; foco conforme UI-SPEC "Accessibility Contract" (`Cancelar` ao abrir; `Descartar` ao cancelar; primeiro `Descartar` restante ao sucesso). `aria-busy` no `li` ocupado.

**Estado "ocupado" análogo** em AvisoSair.tsx L89-91 (foco quando botões desabilitam soltam o foco para `<body>`):
```tsx
useEffect(() => { if (ocupado) corpo.current?.focus(); }, [ocupado]);
```
Texto do erro do servidor: só como **texto React** (nunca `dangerouslySetInnerHTML`); truncar em 280 + `…` com `title` completo (ASVS V5).

---

### `app.css` (estilo)

**Analog:** `app.css` L1148-1158 (dentro de `@layer components`, antes de `} /* fim @layer components */`), e `.btn`/`.btn-perigo` L336-355 (já existentes, **reusar**, sem `.btn-primario`).
```css
.offline-texto { font-weight: 600; }
.offline-conflitos ul { list-style: none; margin: 0.4rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.offline-conflitos li { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; color: var(--content); }
.offline-conflitos li > span { flex: 1 1 12rem; min-width: 0; overflow-wrap: anywhere; }
```
Inserir logo após `li > span`: o CSS mínimo literal está no UI-SPEC (`.offline-erro`, `.offline-recusadas ul`, `.offline-recusadas .offline-confirma`, `@media (pointer: coarse) { .offline-barra .btn { min-height: 44px; } }`). **Só tokens existentes** (`--content-2`, `--negative`…); CSS novo só em 4px/8px.

---

### `pages/Dashboard.tsx` (component, render) — BUG-03

**Analog:** o próprio arquivo, L242-259. Edição local, sem componente novo e sem mexer no ramo não-zerado.
```tsx
<div className="eyebrow">{atual.saldo_cents >= 0 ? "Economia mensal" : "Faltando no mês"}</div>
<span className="hero-valor num" style={{ color: atual.saldo_cents >= 0 ? "var(--positive)" : "var(--negative)" }}>
...
<p className="leitura">
  Você recebeu <b className="num">{brl(atual.entradas_cents)}</b>
  {atual.entradas_cents > 0 && <> e comprometeu <b>{...}%</b> disso</>}
  {" "}com contas fixas e gastos variáveis.{" "}
  {atual.saldo_cents >= 0 ? "No ritmo atual, fecha o mês com economia." : "No ritmo atual, o mês fecha no vermelho."}
</p>
<FioDoMes entradas={atual.entradas_cents} fixas={atual.fixas_cents} variaveis={atual.variaveis_cents} />
```
Adicionar `const zerado = atual.entradas_cents === 0 && atual.fixas_cents === 0 && atual.variaveis_cents === 0;` (os **três** — não `saldo_cents === 0`: mês com entradas=despesas>0 mantém "Economia mensal") e ramificar: eyebrow `Saldo do mês`; cor `var(--content)`; `.leitura` = `Nenhuma entrada nem gasto registrado neste mês. Quando houver lançamentos, o resumo aparece aqui.`; `{!zerado && <FioDoMes … />}`. **Não** tocar no chip `varSaldo` (L247-251, `variacao()` já devolve `null` se `ant === 0`).

---

### `offline/offline.test.ts` (test, unit) — BUG-01 / BUG-02

**Analog:** o próprio arquivo (setup memória + executor fake).
```ts
beforeEach(() => { _definirArmazemParaTeste(armazemMemoria()); });
...
it("422 vira erro permanente e NÃO é tratado como conflito", async () => {
  await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
  const executor = vi.fn(async (): Promise<RespostaFila> => ({ status: 422, detail: "inválido" }));
  const r = await drenarFila(executor);
```
Novos: (a) concorrência `Promise.all` de 10 `enfileirar` ⇒ 10 ids distintos e 10 itens em `listarFila` — **escrever vermelho primeiro** (spike: ids 1,1 e uma só escrita); (b) contador não reaproveita id após `apagar`/`limpar`; (c) 429: executor `{ status: 429, retryAfter: "30" }` ⇒ item `erro`, `aProcessar()` o inclui, itens seguintes intocados (executor chamado 1×), `r.retryAfterMs === 30_000`, `parouPorRede: false`, `erros: 1`; (d) `esperaDoRetryAfter` (tabela de asserts). **Não quebra:** `[1,2]` e `…enfileirar(...).id).toBe(4)`.

### `offline/banco.idb.test.ts` (test, integration)

**Analog:** o próprio arquivo — `abrirV1`/`terminar` e `describe("migração do banco v1 → v2")`.
```ts
function abrirV1(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("fincontrol-offline", 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore("cache", { keyPath: "chave" });
      req.result.createObjectStore("fila", { keyPath: "id" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
```
Criar `abrirV2()` análogo (`version 2`, `fila` com `keyPath: "chave"`, itens `{chave, valor}` com ids não sequenciais 10/2/7 e um de id inválido) e testes: ordem por `id` preservada, próximo id = `max+1`, item de id inválido entra por `add` (não é descartado), `{id:6,lixo:true}` descartado, cache intacto. **Ajustes obrigatórios (Pitfall 3):** `describe.each([LOJA_CACHE, LOJA_FILA])` e "não mistura as lojas" → só `LOJA_CACHE` (fila v3 não aceita valor sem `id` nem chave arbitrária; fila segue coberta por "fila de escritas sobre IndexedDB"); renomear `describe("migração do banco v1 → v2")` para v1/v2 → v3 (asserção do `DataError` na v1 continua válida; "rejeita … outra aba" continua válido, app agora pede v3). Concorrência IDB: `Promise.all` de `enfileirar` **mais** `add` direto por 2ª conexão (`indexedDB.open("fincontrol-offline", 3)`) para simular duas abas (padrão do Spike 2). Reset por teste já existe:
```ts
beforeEach(() => { globalThis.indexedDB = new IDBFactory(); _definirArmazemParaTeste(null); });
```

### `components/OfflineBar.test.tsx` (NOVO)

**Analog:** `components/AvisoSair.test.tsx` — cabeçalho jsdom, `vi.mock("../api")`, reset do singleton `estadoOffline` e armazém em memória:
```tsx
// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { sincronizar } from "../api";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { atualizarContadores, definirOffline } from "../offline/estadoOffline";
import { enfileirar, listarFila, marcarPermanente } from "../offline/fila";

vi.mock("../api", () => ({ sincronizar: vi.fn() }));   // OfflineBar só importa `sincronizar`

beforeEach(async () => {
  _definirArmazemParaTeste(armazemMemoria());
  definirOffline(false);
  await atualizarContadores();
  vi.mocked(sincronizar).mockReset();
});
afterEach(() => { cleanup(); _definirArmazemParaTeste(null); });
```
Semear: `const pend = (path) => enfileirar({ method: "POST", path, body: "{}" })` + `marcarPermanente(id, "valor_cents deve ser maior que zero")` + `await atualizarContadores()`. Para asserir o toast, embrulhar em `ToastProvider` (default do contexto é no-op). Casos exigidos (UI-SPEC "UI Considerations"): barra só com `recusadas` aparece; sem nada → `container.firstChild` nulo; título n=1/n=2; `Servidor: sem detalhe da recusa` sem `/undefined/`; erro de 400 chars → 280+`…` e `title`; confirmação 2 etapas + `document.activeElement`; cancelar não remove (`listarFila()` ainda tem o item); sucesso remove + listener de `fincontrol:atualizar` chamado; falha (`vi.spyOn` do módulo `fila`/armazém rejeitando) mantém item e habilita `Sim, descartar`; `removerItem` pendente → botões `disabled`, `li[aria-busy="true"]`.

### `pages/Dashboard.test.tsx` (test, component)

**Analog:** o próprio arquivo — helpers `mes()`, `zerado()`, `comAgosto()`, `rotulo()`, `heroValor()`, `abrir()`; relógio `vi.useFakeTimers({ toFake: ["Date"] })`.
```ts
const zerado = (competencia: string): Dash => mes(competencia, { entradas_cents: 0, fixas_cents: 0, variaveis_cents: 0, saldo_cents: 0 });
const comAgosto = (extra: Partial<Dash>) => { dashes["2026-08"] = mes("2026-08", extra); };
const rotulo = () => document.querySelector(".visao-hero .eyebrow")?.textContent;
```
Alterar o teste `mês zerado…` (L129-141): **remover** o comentário L138-139 ("fixá-lo viraria re-pin") e fixar `rotulo() === "Saldo do mês"`, `.leitura.textContent` exato, `container.textContent` sem `/economia|vermelho/i`, sem `.fio`. Casos parciais novos (um `it` cada, mantendo comportamento atual): entradas>0 e despesa 0 → `Economia mensal`/`fecha o mês com economia`; entradas 0 e variáveis>0 → `Faltando no mês`/`fecha no vermelho`; entradas=despesas>0 (saldo 0) → `Economia mensal`; mês anterior com saldo≠0 + atual zerado → chip de variação presente e eyebrow `Saldo do mês`.

### `api.test.ts` (test, unit) — 429 + `Retry-After`

**Analog:** `api.test.ts` L318-338 (enfileirar + `sincronizar()` com `fetch` stubado) e helper local `json` (L269-270):
```ts
const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
...
vi.stubGlobal("fetch", fetchMock);
await sincronizar();
```
Novo `describe`: `vi.useFakeTimers()`; fetch mock devolve `new Response("{}", { status: 429, headers: { "Retry-After": "30" } })` na 1ª chamada e 200 depois; asserir: aos 29 s nenhum novo fetch; chamada manual de `sincronizar()` antes de 30 s **não** chama fetch e devolve `retryAfterMs`; aos 30 s novo drain (`vi.advanceTimersByTimeAsync`). `afterEach`: `vi.useRealTimers()` + `_reiniciarSincronizacaoParaTeste()`. Não presumir leitura do header em modo nativo (Pitfall 4: CORS sem `expose_headers`; o teste injeta via `Response`).

---

## Shared Patterns

### Nunca perder escrita em silêncio
**Fonte:** `offline/sincronizador.ts` L7-8 (regra de ouro) e `offline/fila.ts`.
**Aplicar a:** migração v3, ramo 429, descarte na OfflineBar.
- Migração nunca descarta `valor` legível (id inválido ⇒ `add`); upgrade que lança aborta o banco inteiro (Pitfall 1).
- 429 ⇒ `erro` (elegível em `aProcessar`), nunca `permanente`.
- Descarte exige confirmação explícita; falha mantém o item.

### Armazém injetável + reset por teste
**Fonte:** `offline/banco.ts` (`_definirArmazemParaTeste`, `armazemMemoria`); usado em `offline.test.ts`, `AvisoSair.test.tsx`, `sessaoOffline.test.ts`, `api.test.ts`.
**Aplicar a:** todo teste novo. Qualquer novo método em `Armazem` (`adicionar`) deve existir em `armazemMemoria()` **e** em `ArmazemIndexedDB` com a mesma semântica de gerador; testes que fazem `{ ...armazemMemoria(), limpar }` (`sessaoOffline.test.ts:120`) continuam válidos por spread.

### Estado externo como objeto trocado inteiro (`useSyncExternalStore`)
**Fonte:** `offline/estadoOffline.ts` `definir()`; consumo em `OfflineBar.tsx` L13 e `AvisoSair.tsx`.
**Aplicar a:** campo `recusadas` e efeito `[estado]` da OfflineBar (nunca mutar `estado`).

### Revalidação de telas após mudar a fila
**Fonte:** `OfflineBar.tsx` L22-26 e `sincronizador.ts` L99-101:
```ts
if (typeof window !== "undefined") window.dispatchEvent(new Event("fincontrol:atualizar"));
```
**Aplicar a:** descarte de item `permanente`.

### Feedback via Toast
**Fonte:** `components/Toast.tsx` (`useToast()`, contexto com default no-op, `aria-live="polite"`); uso em `AddTransacaoModal.tsx:24`. **Aplicar a:** descarte (sucesso/erro). **Não** usar `window.confirm` nem `Modal`.

### Padrão de teste de componente
**Fonte:** `AvisoSair.test.tsx` / `Dashboard.test.tsx` — `// @vitest-environment jsdom` na 1ª linha, `cleanup()` em `afterEach`, `userEvent`, `vi.mock("../api", …)`. Ambiente padrão do vitest é node (sem bloco `test:` em `vite.config.ts`).

### Entrada não confiável do servidor
**Aplicar a:** `Retry-After` (parse defensivo com clamp 1 s–5 min; inválido ⇒ 60 s) e `item.erro` (só texto React, truncado em 280).

---

## No Analog Found

Nenhum arquivo sem analog. Pontos **sem precedente direto** (usar RESEARCH.md):

| Elemento | Role | Data Flow | Reason |
|----------|------|-----------|--------|
| Reagendamento por `setTimeout` em `sincronizar()` (`naoAntesDe`) | service | event-driven | Nenhum timer de retry existe hoje no repo; usar o esboço de RESEARCH Pattern 2 e fake timers (Pitfall 5). |
| Confirmação inline em duas etapas com gestão de foco | component | event-driven | Nenhum componente do repo faz confirmação inline; contrato inteiro está em 03-UI-SPEC.md (Accessibility Contract). Para o padrão de foco/`ocupado`, `AvisoSair.tsx` é o vizinho mais próximo (usa `Modal`, que aqui é proibido). |

## Verificação obrigatória pelo planner (fora de escopo de edição)

- Comandos rápidos por arquivo: `cd frontend && npx vitest run src/offline src/components/OfflineBar.test.tsx src/pages/Dashboard.test.tsx src/api.test.ts src/components/AvisoSair.test.tsx src/sessaoOffline.test.ts` (baseline 99 verdes, ~1,2 s); gate de fase: `npm test && npm run lint && npx tsc --noEmit`.
- Backend inalterado; `Access-Control-Expose-Headers: Retry-After` (backend `main.py:280-281`) vira item de backlog, não de esta fase.

## Metadata

**Analog search scope:** `frontend/src/{offline,components,pages}`, `frontend/src/api.ts`, `frontend/src/app.css`, testes colocalizados.
**Files scanned/read:** 17 (todos git-tracked; nenhum espelho `.gsd/capabilities` usado como analog).
**Pattern extraction date:** 2026-12-19
