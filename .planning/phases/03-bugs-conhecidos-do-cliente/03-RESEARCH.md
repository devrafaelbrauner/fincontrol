# Phase 3: Bugs Conhecidos do Cliente - Research

**Researched:** 2026-12-19
**Domain:** Fila offline em IndexedDB (React 18 + TypeScript, vitest + jsdom + fake-indexeddb), replay HTTP com 429/`Retry-After`, UI de itens recusados, estado zerado da Visão geral
**Confidence:** HIGH (todo o código-fonte relevante foi lido nesta sessão; a migração e a corrida do id foram reproduzidas em spikes executados com o `fake-indexeddb` do repo)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Id atômico da fila (BUG-01)**
- Recriar a loja `fila` no banco IndexedDB v3 com `autoIncrement` e keyPath `id`, migrando os itens existentes preservando a ordem; remover `proximoId()` (leitura-depois-escrita) em favor do id gerado pela própria loja na transação — **Reversibility:** costly — desfazer exige outro bump de versão do banco com nova migração, e itens enfileirados em campo precisam sobreviver à migração.
- O armazém em memória dos testes deve imitar o auto-incremento atômico para o teste de concorrência (duas chamadas `enfileirar` intercaladas nunca devolvem o mesmo `id`); o teste prova a falha antes da correção.

**Item `permanente` na OfflineBar (BUG-02)**
- Mostrar o item (método, caminho e texto do erro do servidor) e a ação "Descartar"; o detalhe de confirmação, estilo e se há "Tentar de novo" ficam a critério do Claude (delegado pelo usuário), seguindo o padrão visual dos botões de conflito e o contrato do UI-SPEC.
- Itens `permanente` entram no contador/estado de `estadoOffline` (novo campo) para que a barra apareça mesmo sem pendentes/conflitos/offline; `atualizarContadores` conta cada status.

**Texto da Visão geral zerada (BUG-03)**
- Com entradas, fixas e variáveis todas em R$ 0,00, a frase de projeção não afirma economia nem vermelho; texto exato e eventual rótulo neutro no hero ficam a critério do Claude (delegado), dentro do UI-SPEC. Não alterar o comportamento com valores não zerados.

**Decided autonomously**
- [429] Q: "como tratar 429 no replay" → Selected: "status `erro` (retentável), parar o drain como falha de rede e reagendar o próximo drain após Retry-After (segundos ou data HTTP, com teto e padrão de 60s quando ausente)" — reversible: lógica local em sincronizador.ts, sem contrato persistido
- [Testes] Q: "como provar concorrência" → Selected: "teste que intercala duas chamadas enfileirar sobre o armazém de teste e, se o fake-indexeddb já existir no repo, um teste de integração em IndexedDB fake; nenhuma dependência nova" — reversible: só arquivos de teste
- [Escopo] Q: "bugs achados pelos testes da fase 2 ficam fora" → Selected: "só BUG-01..03 (ex.: 409 duplo carregar em Variaveis fica para depois)" — reversible: backlog

### Claude's Discretion
Texto e rótulos finais (BUG-03), confirmação/ações extras da UI de itens `permanente` (BUG-02), nomes internos.

### Deferred Ideas (OUT OF SCOPE)
- 409 que recarrega a lista duas vezes em `Variaveis`; `desfazerDesdobramento` sem teste (achados da fase 2).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| BUG-01 | Duas abas enfileirando escritas offline ao mesmo tempo nunca geram o mesmo `id` (id atômico na loja IndexedDB), com teste de concorrência | Bug reproduzido (spike: ids `1,1`, uma escrita sobrescrita em silêncio, tanto em memória quanto em IndexedDB). Migração v2→v3 validada em spike (§Pattern 1). Desenho de `Armazem.adicionar`, memória com contador atômico e plano de testes em §Pattern 1 / §Validation Architecture. |
| BUG-02 | Itens `permanente` aparecem na `OfflineBar` com "Descartar"; um 429 vira erro retentável que respeita `Retry-After` | UI: UI-SPEC aprovado + integração com `estadoOffline` (§Pattern 3). 429: onde o header chega (`executarDaFila` já tem o `Response`), ramo novo em `drenarFila`, reagendamento em `sincronizar()` (§Pattern 2). Limitação de CORS documentada (§Pitfall 4). |
| BUG-03 | Texto da Visão geral zerado não diz "fecha o mês com economia" | Condição exata e cópia no UI-SPEC; pontos de edição em `Dashboard.tsx` L242-259; testes a adicionar/alterar em `Dashboard.test.tsx` (§Pattern 4). |
</phase_requirements>

## Summary

Os três bugs são de código só-cliente e estão todos localizados em poucos arquivos pequenos: `offline/{banco,fila,estadoOffline,sincronizador}.ts`, `api.ts` (`executarDaFila`, `sincronizar`), `components/OfflineBar.tsx` (+ `app.css`) e `pages/Dashboard.tsx`. Nenhuma dependência nova é necessária: `fake-indexeddb ^6.2.8` (instalado, 6.2.8) já é devDependency e já é usado por `banco.idb.test.ts`. Backend não muda.

**BUG-01 é real e reproduzível.** Spike executado nesta sessão: `Promise.all([enfileirar(A), enfileirar(B)])` devolve `id 1` e `id 1` e deixa **uma só** escrita na fila (`['/b']`) — a primeira é sobrescrita em silêncio (a chave é `String(id)`). Isso acontece tanto no armazém em memória quanto no IndexedDB fake, então o teste de concorrência prova a falha antes da correção nos dois. A correção validada por spike: loja `fila` com `{ keyPath: "id", autoIncrement: true }` e `add()` sem `id` numa transação `readwrite` — três `add` concorrentes por duas conexões distintas (simulando duas abas) devolveram `11, 12, 13`, e o gerador partiu de `max(id migrado)+1`. Como o formato guardado muda (de envelope `{chave, valor}` para o próprio `ItemFila` com `id` inline), `Armazem`, `fila.ts`, `banco.idb.test.ts` e a migração precisam mudar juntos.

**BUG-02 tem duas metades independentes.** (a) UI: `OfflineBar` hoje só lê conflitos; precisa do campo novo `recusadas` em `estadoOffline`, do bloco "recusadas" e da confirmação inline em duas etapas (contrato completo no UI-SPEC; não há teste de `OfflineBar` hoje — criar `OfflineBar.test.tsx`). (b) 429: `drenarFila` hoje trata 429 como 4xx genérico → `permanente` (e o item some do replay para sempre); precisa de um ramo antes do 4xx, que marca `erro`, interrompe o drain e devolve `retryAfterMs`; o reagendamento fica em `api.sincronizar()` (dono do single-flight e das chamadas de `online`/foreground/boot). O header chega por `res.headers.get("Retry-After")` em `executarDaFila`, que já tem o `Response` — mas o CORS do backend **não** expõe `Retry-After` cross-origin (§Pitfall 4), então o padrão de 60 s é o caminho real nos apps nativos/modo local.

**BUG-03** é uma ramificação local em `Dashboard.tsx` (eyebrow, cor do hero, parágrafo `.leitura`, omitir `FioDoMes`) guardada por `entradas===0 && fixas===0 && variaveis===0`; o teste `mês zerado` hoje deliberadamente não fixa o texto e passa a fixá-lo.

**Primary recommendation:** três trilhas independentes (BUG-01 / 429+BUG-02-lógica / UI OfflineBar / BUG-03), TDD "vermelho primeiro" para o teste de concorrência, e migração v3 que **nunca** descarta item com `valor` legível (item sem `id` válido entra por `add`, não é descartado).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Geração atômica do `id` da fila | Browser / Client (IndexedDB) | — | Só o gerador da própria loja, dentro da transação, é atômico entre abas. Nenhum servidor participa. |
| Migração do esquema `fila` v2→v3 | Browser / Client (IndexedDB `onupgradeneeded`) | — | Esquema vive no navegador/WebView. |
| Classificação do 429 e `Retry-After` | Browser / Client (`sincronizador.ts`) | API / Backend (apenas emite o header; **inalterado**) | Política de replay é do cliente; `backend/app/main.py:124-139` já envia `Retry-After`. |
| Reagendamento do drain | Browser / Client (`api.ts`) | — | `sincronizar()` é o ponto único de disparo (`online`, foreground, boot, botão). |
| Exibir/descartar itens `permanente` | Browser / Client (React `OfflineBar`) | Browser (IndexedDB via `fila.removerItem`) | Escrita recusada nunca saiu do aparelho; só o cliente pode descartá-la. |
| Texto da Visão geral zerada | Browser / Client (`Dashboard.tsx`) | — | Dado do dashboard já vem do backend (`/dashboard/{mes}`); só apresentação muda. |

## Standard Stack

Nenhuma biblioteca nova. Tudo reutiliza o que o repo já tem.

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| IndexedDB (nativo) | — | Loja `fila` com `autoIncrement` | Único mecanismo atômico entre abas; `add()` devolve a chave gerada pela loja. [CITED: developer.mozilla.org/en-US/docs/Web/API/IDBObjectStore/add] |
| fake-indexeddb | 6.2.8 (instalado) | Teste de integração em IndexedDB fake | Já usado por `banco.idb.test.ts`. [VERIFIED: frontend/package.json:57 `"fake-indexeddb": "^6.2.8"`; node_modules/fake-indexeddb/package.json version 6.2.8] |
| vitest | ^4.1.10 (roda 4.1.11) | Runner | [VERIFIED: frontend/package.json:64; saída `RUN v4.1.11`] |
| @testing-library/react + user-event | ^16.3.2 / ^14.6.1 | Teste de `OfflineBar` | Já usados por `AvisoSair.test.tsx`. [VERIFIED: frontend/package.json:48-50] |
| jsdom | ^30.0.1 | Ambiente DOM por arquivo (`// @vitest-environment jsdom`) | Convenção do repo. [VERIFIED: frontend/package.json:59] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `useToast()` (`components/Toast.tsx`) | interno | Feedback do descarte | Contexto com default no-op: seguro em testes sem provider; para **asserir** o toast, embrulhar em `ToastProvider`. [VERIFIED: Toast.tsx `createContext<…>(() => {})`] |
| `vi.useFakeTimers` | vitest | Provar o reagendamento por `Retry-After` | Testes de `sincronizar()`; no Dashboard o padrão é `toFake:["Date"]`. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `autoIncrement` na loja | Gerar `id` no cliente (UUID/`Date.now()+random`) | Descartado pelo CONTEXT (decisão travada); mudaria o tipo `id: number` e o id otimista negativo `-item.id` (`api.ts`, `otimista.ts:114`). |
| `idb` (wrapper) | — | Não usar: dependência nova desnecessária; `banco.ts` já tem seu wrapper (`com()`). |

**Installation:** nenhuma.

**Version verification:** `fake-indexeddb` 6.2.8 lido de `node_modules/fake-indexeddb/package.json`. Nenhum pacote novo é recomendado, logo não há registro a consultar.

## Package Legitimacy Audit

Esta fase não instala pacote externo. `fake-indexeddb` já é devDependency declarada e instalada antes da fase (anterior a esta pesquisa; usada em `banco.idb.test.ts`).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| fake-indexeddb (já instalada) | npm | — | — | — | not re-audited (pré-existente, sem mudança) | Approved — nenhuma instalação nova |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 aba A / aba B                                   (cada aba = uma conexão IDB própria)
 api(POST /variaveis) ──fetch falha (TypeError)──┐
                                                 ▼
                     enfileirar(novo) ──► Armazem.adicionar("fila", itemSemId)
                                                 │  IDB: tx readwrite → store.add(valor) → key gerada na MESMA tx
                                                 ▼
                              IndexedDB `fincontrol-offline` v3
                              cache{keyPath:"chave"}   fila{keyPath:"id", autoIncrement}
                                                 │
 online / foreground / boot / botão "Sincronizar" ─► api.sincronizar()  (single-flight + "não antes de")
                                                 ▼
                             drenarFila(executarDaFila, renovar)
                                  │  para cada item aProcessar (pendente|erro), em ordem de id
                                  ▼
                       executarDaFila → fetch → {status, detail, retryAfter?}
        ┌───────────┬─────────────┼──────────────┬───────────────┬────────────────┐
       2xx        409         404+DELETE        429             5xx          demais 4xx
     remove     conflito      remove (ok)   marcarErro +     marcarErro     marcarPermanente
                                            BREAK do drain   (segue)         (segue)
                                            Resultado.retryAfterMs
                                                 ▼
                   api.sincronizar(): setTimeout(sincronizar, retryAfterMs) + "naoAntesDe"
                                                 ▼
          atualizarContadores() → estadoOffline {pendentes, conflitos, recusadas, …}
                                                 ▼
          OfflineBar (useSyncExternalStore) ── blocos: offline | pendentes | conflitos | RECUSADAS
                         └─ Descartar → confirmar → removerItem → atualizarContadores → evento fincontrol:atualizar + Toast
```

### Recommended Project Structure
```
frontend/src/
├── offline/
│   ├── banco.ts            # Armazem + migração v3 + armazemMemoria com contador atômico
│   ├── fila.ts             # enfileirar via Armazem.adicionar; sem proximoId
│   ├── estadoOffline.ts    # + campo `recusadas`
│   ├── sincronizador.ts    # + ramo 429, esperaDoRetryAfter(), Resultado.retryAfterMs
│   ├── offline.test.ts     # + testes de 429 e concorrência em memória
│   └── banco.idb.test.ts   # ajustes + migração v3 + concorrência em IDB fake
├── api.ts                  # executarDaFila lê Retry-After; sincronizar() reagenda
├── components/
│   ├── OfflineBar.tsx      # bloco "recusadas"
│   └── OfflineBar.test.tsx # NOVO
├── pages/Dashboard.tsx     # estado zerado
└── app.css                 # .offline-erro / .offline-recusadas / .offline-confirma
```

### Pattern 1: Loja `fila` autoIncrement + migração v3 (BUG-01)

**Estado atual (lido):** `VERSAO = 2`, `KEY_PATH = "chave"`. Ambas as lojas guardam envelope `{ chave, valor }` (`banco.ts` `gravar` → `s.put({ chave, valor })`). `enfileirar` faz `proximoId()` (lista tudo, `max+1`) e depois `gravar(LOJA_FILA, String(item.id), item)` — duas operações assíncronas separadas, e a chave é o próprio id, então a segunda sobrescreve a primeira. Histórico: v1 criou `fila` com keyPath `"id"` (sem autoIncrement), onde todo `put` falhava (DataError); a v2 recriou com `"chave"`.

**Spike 1 — o bug (executado, fake-indexeddb 6.2.8):**
```
MEM ids 1 1 fila [ '/b' ]      // armazemMemoria: duas enfileirar concorrentes
IDB ids 1 1 fila [ '/b' ]      // IndexedDB fake: idem — a escrita '/a' sumiu
```
→ O teste de concorrência escrito **antes** da correção fica vermelho nos dois armazéns (`expect(new Set(ids).size).toBe(2)` e `expect(fila).toHaveLength(2)`).

**Spike 2 — migração v2→v3 + `add` concorrente (executado):** v2 com itens `{chave, valor:{id:10|2|7,…}}` → upgrade v3 lendo `getAll()`, `deleteObjectStore`, `createObjectStore("fila",{keyPath:"id",autoIncrement:true})` e `put(valor)` ordenado por `id`:
```
MIGRADO [ 2, 7, 10 ]          // ordem preservada por id
ADD ids [ 11, 12, 13 ]        // 3 add concorrentes em 2 conexões; gerador = max migrado + 1
STORED shape {"method":"POST","path":"/c","status":"pendente","id":13}   // id injetado no registro
```
O padrão `getAll().onsuccess` → `deleteObjectStore` → `createObjectStore` → `put` dentro de `onupgradeneeded` é o mesmo que a v2 já usa (`migrarFila`) e funciona porque a transação `versionchange` segue ativa dentro do callback de uma request pendente. (O spike foi apagado; os dois acima são a evidência.)

**Desenho recomendado (Claude pode refinar nomes):**

```ts
// banco.ts
export interface Armazem {
  ler<T>(loja: string, chave: string): Promise<T | undefined>;
  gravar<T>(loja: string, chave: string, valor: T): Promise<void>;
  listar<T>(loja: string): Promise<T[]>;
  apagar(loja: string, chave: string): Promise<void>;
  limpar(loja: string): Promise<void>;
  /** Só lojas autoIncrement (`fila`): a loja gera o id dentro da transação. */
  adicionar<T extends { id: number }>(loja: string, valor: Omit<T, "id">): Promise<T>;
}
const VERSAO = 3;

// ArmazemIndexedDB
async adicionar<T extends { id: number }>(loja: string, valor: Omit<T, "id">): Promise<T> {
  const id = await this.com<number>(loja, "readwrite", (s) => s.add(valor)); // req.result = chave gerada
  return { ...valor, id } as T;
}
```
- **Formato da `fila` v3:** o próprio `ItemFila` (com `id` inline, sem envelope). `cache` continua `{chave, valor}`. Para `fila`, `ler/apagar` convertem `chave` com `Number(chave)`, `gravar(fila, chave, item)` faz `put(item)` (o `item` já carrega o `id`), `listar` devolve os registros crus (sem `.valor`). Isso exige um pequeno descritor por loja dentro de `ArmazemIndexedDB` (`envelope: boolean`); o acoplamento `chave`↔`item.id` é a única verruga — documentar no comentário da interface. (Alternativa mais explícita, a critério do planner: métodos próprios da fila no `Armazem`; custa mexer nos testes que fazem `{...armazemMemoria(), limpar}`, ver `sessaoOffline.test.ts:120`.)
- **`enfileirar`:** montar o item sem `id` (inclui `criadoEm`, `status:"pendente"`) e `return armazem().adicionar<ItemFila>(LOJA_FILA, itemSemId)`. Remover `proximoId`. Tipo auxiliar: `Omit<ItemFila, "id">`.
- **Migração `migrarFila` (v1 e v2 → v3):**
  - Loja inexistente → `createObjectStore("fila", { keyPath: "id", autoIncrement: true })`.
  - Loja existente com `keyPath === "id" && autoIncrement` → nada a fazer. **Atenção:** a loja v1 também tem `keyPath === "id"`, mas **sem** `autoIncrement` — o teste precisa ser `autoIncrement`, não só keyPath, senão a v1 não migra.
  - Caso contrário: `getAll()` → ler `r.valor` de cada registro (v2 `{chave,valor}`; v1 legado `{id,chave,valor}` também tem `valor`) → `deleteObjectStore` → `createObjectStore(autoIncrement)` → itens com `Number.isInteger(valor.id) && valor.id > 0` ordenados por `id` e `put(valor)` (put com chave explícita avança o gerador para `max+1`, comprovado no spike) → itens legíveis **sem** id válido entram por `add` sem `id` (nunca descartar um `valor` legível: um `put` com `id` inválido lançaria `DataError`, abortaria o upgrade e travaria o banco inteiro). Registros sem `valor` utilizável (como o `{id:6, lixo:true}` do teste atual) continuam sendo descartados.
  - `cache` não é tocado. O `onblocked`/`onversionchange` existentes ficam como estão.
- **Memória (`armazemMemoria`):** adicionar contador por loja (`seq`) incrementado **sincronamente** dentro de `adicionar` (sem `await` entre ler o contador e gravar → atômico no event loop); `gravar` com `id` numérico explícito faz `seq = max(seq, id)`; `apagar/limpar` **não** reduzem o contador (igual ao IndexedDB: `clear()` não reinicia o gerador). Chaves das lojas continuam `string` no `Map`; a `fila` guarda o `ItemFila` cru por `String(id)`.
- **Ids não reaproveitados:** com `autoIncrement` um id removido nunca volta (antes, `max+1` reaproveitava o id do último removido). Efeito positivo: o id otimista `-id` no cache (`otimista.ts:114`, `api.ts` `{ id: -item.id }`) nunca colide com um item antigo. O teste existente `…enfileirar(...).id).toBe(4)` (a=1,b=2 removido,c=3 → 4) segue verdadeiro.

### Pattern 2: 429 retentável + `Retry-After` (BUG-02 parte lógica)

**Onde o header chega:** `executarDaFila` (`api.ts` ~L362-378) já tem o `Response` (`res`) vindo de `buscar(...)`; hoje só devolve `{status, detail}`. Adicionar `retryAfter: res.headers.get("Retry-After")` ao objeto do ramo `!res.ok`. `RespostaFila` ganha `retryAfter?: string | null` (string crua: o parse fica em `sincronizador.ts`, testável sem fetch). O `Executor` é injetado nos testes (`offline.test.ts`), então basta o fake devolver `{status:429, retryAfter:"30"}`.

**Ramo novo em `drenarFila`** (antes do `>= 400 && < 500` genérico, que hoje transformaria 429 em `permanente`, escondendo-o do replay — e, sem o BUG-02 da UI, para sempre):
```ts
} else if (resposta.status === 429) {
  await marcarErro(item.id, resposta.detail ?? "HTTP 429");
  erros += 1;
  retryAfterMs = esperaDoRetryAfter(resposta.retryAfter);
  break; // servidor limitando: insistir só queima os próximos itens; mantém a ordem
}
```
- `break` (não `return`) para cair no rabo comum: `definirOffline(false)` (o servidor respondeu, não estamos offline), `limparCache()` + evento `fincontrol:atualizar` se `aplicados > 0` (itens anteriores no mesmo drain foram aplicados) e `atualizarContadores()`. O `return` final inclui `retryAfterMs`.
- **Não** usar `parouPorRede: true` nem `definirOffline(true)`: o CONTEXT diz "parar o drain como falha de rede" no sentido de *interromper o laço*; sinalizar rede faria a barra dizer "Sem conexão" e o `AvisoSair` dizer "Sem conexão com o servidor" (`AvisoSair.tsx` `motivoDaFalha`) — falso. Com `erros`>0 e item `erro` (contado em `pendentes`), `motivoDaFalha` cai em "…alteração continua na fila (o servidor devolveu erro)", correto.
- `Resultado` ganha `retryAfterMs?: number` (opcional ⇒ `Resultado` literal em `AvisoSair.test.tsx:23` e demais continuam válidos).
- **Parse** (função pura exportada, ex.: `esperaDoRetryAfter(valor: string | null | undefined, agora = Date.now()): number`): `null`/vazio/inválido → `60_000`; só dígitos → `segundos * 1000`; senão `Date.parse(valor)` (HTTP-date) → `data - agora`; depois `clamp` entre piso `1_000` ms (evita laço quente com `Retry-After: 0`/data passada) e teto `300_000` ms (5 min; evita `setTimeout` gigante e overflow do limite de 2^31-1 ms). Piso e teto são `[ASSUMED]` (CONTEXT fixa só "teto" e "60s quando ausente").
- **401 antes do 429:** o fluxo atual renova a sessão e re-executa o item; o `resposta` resultante cai nos ramos seguintes, então um 429 após renovação é tratado pelo mesmo ramo (sem código extra).

**Reagendamento em `api.sincronizar()`** (dono de `sincronizacaoEmVoo`, e chamado por `online`, `visibilitychange`, boot, `voltarOnline` e pelo botão do `AvisoSair`):
```ts
let naoAntesDe = 0;
let reagendamento: ReturnType<typeof setTimeout> | null = null;

export function sincronizar(): Promise<Resultado> {
  const restante = naoAntesDe - Date.now();
  if (restante > 0) return Promise.resolve({ aplicados:0, conflitos:0, erros:0, parouPorRede:false, precisaLogin:false, retryAfterMs: restante });
  if (!sincronizacaoEmVoo) {
    sincronizacaoEmVoo = drenarFila(executarDaFila, async () => Boolean(await renovar()))
      .then((r) => { agendar(r.retryAfterMs); return r; })
      .finally(() => { sincronizacaoEmVoo = null; });
  }
  return sincronizacaoEmVoo;
}
function agendar(ms?: number) {
  if (reagendamento) { clearTimeout(reagendamento); reagendamento = null; }
  if (!ms) { naoAntesDe = 0; return; }
  naoAntesDe = Date.now() + ms;
  reagendamento = setTimeout(() => { reagendamento = null; void sincronizar(); }, ms);
}
```
- O guarda `naoAntesDe` é o que faz `online`/foreground/botão **respeitarem** o `Retry-After` (sem ele, qualquer desses gatilhos reenviaria na hora e bateria no 429 de novo). Sem o timer, a fila só tentaria de novo no próximo evento externo — o CONTEXT pede o reagendamento. É decisão do planner manter o guarda; recomendado (a resposta sintética mantém o contrato `Promise<Resultado>` de `AvisoSair`).
- Os testes de `api.test.ts` que usam `sincronizar()` com fila vazia/sem 429 não são afetados (`retryAfterMs` undefined ⇒ `agendar` zera `naoAntesDe`).

### Pattern 3: `OfflineBar` — itens `permanente` (BUG-02 parte UI)

Contrato completo (copy, foco, a11y, estados) está no **03-UI-SPEC.md aprovado** — não replicar aqui; o planner deve citá-lo. Pontos de integração técnica verificados no código:

- `EstadoOffline` (`estadoOffline.ts`): adicionar `recusadas: number`; valor inicial `0` no literal `let estado = { offline:false, pendentes:0, conflitos:0, cacheEm:null }`; em `atualizarContadores`: `recusadas: itens.filter((i) => i.status === "permanente").length`. Hoje `pendentes` = `pendente|erro` e `conflitos` = `conflito`; `permanente` não é contado em nenhum.
- Condição de retorno nulo em `OfflineBar.tsx`: acrescentar `&& estado.recusadas === 0`.
- Efeito de carga: hoje `useEffect(..., [estado.conflitos])` chama `listarConflitos()`. UI-SPEC pede recarregar a lista de `permanente` quando o **objeto** `estado` muda (trocado inteiro a cada mudança), com flag de cancelamento. Recomendado: um único efeito `[estado]` que lê `listarFila()` uma vez e separa conflitos/recusadas, para não duplicar leituras do IndexedDB.
- Descarte = `removerItem(id)` (já exportado de `fila.ts`; `descartarConflito` é só um alias) → `atualizarContadores()` → `window.dispatchEvent(new Event("fincontrol:atualizar"))` → `useToast()` (`"ok"` / `"erro"`). `AvisoSair` já conta `recusadas` por conta própria (`contarFila`), então não muda.
- `OfflineBar` importa `sincronizar` de `../api` (já importado hoje). O teste deve fazer `vi.mock("../api", () => ({ sincronizar: vi.fn() }))`, igual ao `AvisoSair.test.tsx:12`, e `isBackendLocal` de `../plataforma` é real e seguro em jsdom (usado só no texto offline).
- `estadoOffline` é singleton de módulo: o teste reinicia com `definirOffline(false)` + `_definirArmazemParaTeste(armazemMemoria())` + `await atualizarContadores()` no `beforeEach` (padrão de `AvisoSair.test.tsx:35-41`).
- CSS: copiar do UI-SPEC para dentro de `@layer components`, logo após `.offline-conflitos li > span` (`app.css:1158`, antes do `} /* fim @layer components */`). Os blocos `.offline-conflitos`/`.btn`/`.btn-perigo` já existem (`app.css` L336-355 e L1148-1158).

### Pattern 4: Visão geral zerada (BUG-03)

Pontos de edição em `Dashboard.tsx` (lidos): eyebrow L242 `atual.saldo_cents >= 0 ? "Economia mensal" : "Faltando no mês"`; cor do `.hero-valor` L244 `style={{ color: atual.saldo_cents >= 0 ? "var(--positive)" : "var(--negative)" }}`; chip `varSaldo` L247-251 (não mexer: `variacao(a, ant)` devolve `null` se `ant === 0`); parágrafo `.leitura` L254-258; `<FioDoMes …/>` L259.

```tsx
const zerado = atual.entradas_cents === 0 && atual.fixas_cents === 0 && atual.variaveis_cents === 0;
// eyebrow: zerado ? "Saldo do mês" : (saldo>=0 ? "Economia mensal" : "Faltando no mês")
// cor:     zerado ? "var(--content)" : (saldo>=0 ? "var(--positive)" : "var(--negative)")
// .leitura: zerado ? "Nenhuma entrada nem gasto registrado neste mês. Quando houver lançamentos, o resumo aparece aqui." : <JSX atual>
// {!zerado && <FioDoMes … />}
```
- **Não** extrair para um componente novo nem mudar o ramo não-zerado (restrição: "sem mudança de comportamento para valores não zerados").
- O mês `entradas=despesas>0` (saldo 0) mantém `Economia mensal`/`fecha o mês com economia` (UI-SPEC "partial"): a condição é sobre os **três** valores, não sobre `saldo_cents === 0`.
- Cuidado: o `Fio` ocultado também some com o `aria-label` `economia R$ 0,00`; o resto da tela (`TrilhoItem`, gráficos) continua renderizando R$ 0,00 normalmente (o teste `mês zerado` já protege contra `NaN|undefined|Infinity`).

### Anti-Patterns to Avoid
- **Manter `proximoId`/`max+1` "como fallback":** reintroduz a corrida. Remover por completo (clean cutover).
- **`Math.random`/relógio como id:** fora do escopo e quebra `id: number` sequencial usado para ordenar o replay (`listarFila` ordena por `id`).
- **Tratar 429 como `permanente`:** esconderia a escrita; era o comportamento atual (cai em `>= 400 && < 500`).
- **`window.confirm` para descartar:** UI-SPEC proíbe (inconsistente em Capacitor/Tauri, não testável).
- **Reagendar com `setInterval`:** acumula timers; usar um único `setTimeout` com `clearTimeout` ao reagendar.
- **Descartar o `valor` de um registro v2 porque o `id` parece estranho:** perde escrita do dono. Entra por `add`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Id único entre abas | Contador em `localStorage`, lock com `navigator.locks`, UUID | `autoIncrement` do IndexedDB | O gerador é serializado pelas transações `readwrite` da própria loja; nenhum lock adicional necessário. |
| IndexedDB nos testes | Mock manual de `indexedDB` | `fake-indexeddb` (já no repo) | Implementa a especificação, inclusive `DataError`/`autoIncrement`/`versionchange`. |
| Parse de `Retry-After` | Regex própria para datas | `Number()` para segundos + `Date.parse()` para HTTP-date | `Date.parse` aceita IMF-fixdate (a forma que servidores emitem). [CITED: developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Retry-After] |
| Confirmação de descarte | `window.confirm` / `Modal` | Confirmação inline de 2 etapas (UI-SPEC) | Decisão do contrato visual. |
| Toast | Novo componente | `useToast()` | Já existe, `aria-live="polite"`. |

**Key insight:** a atomicidade que o BUG-01 exige já é garantia do IndexedDB; o erro era fazer "ler para decidir, depois escrever" em duas transações. Qualquer solução que continue decidindo o id fora da transação de escrita é errada.

## Runtime State Inventory

Esta fase altera esquema persistido (IndexedDB v2→v3), portanto o inventário se aplica à parte de BUG-01:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | IndexedDB `fincontrol-offline` (loja `fila`): em campo, registros `{chave, valor: ItemFila}` v2; ocasionalmente v1 (`{id, chave, valor}`, praticamente nunca existiu porque todo `put` falhava). Loja `cache` `{chave, valor}` não muda. | **Data migration** em `onupgradeneeded` (v3), preservando `valor` e a ordem por `id`; teste dedicado. Não é só code edit. |
| Live service config | None — verificado: nenhum serviço externo guarda esse esquema; backend não participa da fila. | None |
| OS-registered state | None — verificado: nenhuma tarefa/plist/unit referencia o banco. | None |
| Secrets/env vars | None — verificado: nenhuma chave/env cita a fila. | None |
| Build artifacts / installed packages | Service worker antigo (`sw.ts`, `registerType: "autoUpdate"`) pode manter o bundle v2 em abas abertas até recarregar. Abas v2 respondem a `versionchange` fechando a conexão (`db.onversionchange = () => db.close()`), então o upgrade v3 **não** bloqueia; mas a aba v2 que tentar reabrir com versão 2 receberá `VersionError` até recarregar. | Documentar como aceito: o erro aparece (não é silencioso) e some ao recarregar. Abas v1 (sem handler) bloqueiam o upgrade → `onblocked` rejeita com mensagem clara (comportamento atual, teste existente). |

**A pergunta canônica:** depois que todo arquivo for atualizado, o que ainda tem o formato antigo? → só os dados já gravados no IndexedDB dos aparelhos, e a migração cobre exatamente isso. Um id colidido **antes** da correção já foi sobrescrito em silêncio (`chave = String(id)`); isso é irrecuperável e não é objeto da migração.

## Common Pitfalls

### Pitfall 1: Migração que aborta o upgrade
**What goes wrong:** um `put` com `id` não numérico/≤0, ou chave duplicada, lança `DataError`/`ConstraintError` dentro do `onupgradeneeded` → a transação `versionchange` aborta → `abrir()` rejeita em toda chamada → fila e cache inacessíveis (nada perdido, mas nada funciona).
**Why it happens:** assumir que todo `valor.id` é válido porque o código atual o gera.
**How to avoid:** validar `Number.isInteger(id) && id > 0` antes do `put`; os demais entram por `add`; registros sem `valor` objeto são os únicos descartados (idêntico ao filtro atual `typeof r?.chave === "string" && r.valor !== undefined`). Teste com item de id inválido.
**Warning signs:** testes de migração que só usam ids 1..n.

### Pitfall 2: Detectar "já migrada" só pelo keyPath
**What goes wrong:** a loja v1 tem `keyPath === "id"` e a checagem `velha.keyPath === "id"` pularia a migração, deixando uma loja sem `autoIncrement` em que `add` sem `id` falha com `DataError`.
**How to avoid:** `velha.keyPath === "id" && velha.autoIncrement`. O teste v1→v3 existente (`abrirV1`) cobre isso (enfileirar após abrir v1 deve devolver id).

### Pitfall 3: Testes existentes que fixam o formato antigo
`banco.idb.test.ts` roda `describe.each([LOJA_CACHE, LOJA_FILA])` com `gravar(loja,"x",{n:1})`/`ler(loja,"x")` e "não mistura as lojas" com `gravar(loja,"k",…)` — ambos inválidos para a `fila` v3 (valor sem `id`, chave arbitrária). Restringir o `describe.each` a `LOJA_CACHE` e cobrir a `fila` por `enfileirar/listarFila/removerItem` (já coberto por "fila de escritas sobre IndexedDB"). Ver §Validation Architecture.

### Pitfall 4: `Retry-After` ilegível por CORS
**What goes wrong:** `res.headers.get("Retry-After")` devolve `null` em requisições cross-origin se o servidor não enviar `Access-Control-Expose-Headers: Retry-After`.
**Evidence:** os `CORSMiddleware` do backend são criados só com `allow_origins`, `allow_credentials`, `allow_methods`, `allow_headers` (`backend/app/main.py:280-281`) — sem `expose_headers`; `grep` por `expose_headers` no backend não retorna nada. O 429 emite `Retry-After` (`main.py:124-139`).
**Impacto:** web same-origin (proxy `/api`) lê o header; apps nativos (Capacitor, origem `https://localhost`) e modo local (WebView → `127.0.0.1:porta`) caem no **padrão de 60 s** — que coincide com a janela dos limites `/minute` (`main.py` docstring). Backend está fora do escopo; registrar como Open Question/backlog (uma linha `expose_headers=["Retry-After"]` nas duas instâncias).
**How to avoid:** não escrever teste que presuma o header lido no modo nativo; o teste unitário injeta `retryAfter` pelo executor.

### Pitfall 5: Timers pendurados nos testes
`setTimeout` de reagendamento sobrevive ao teste. Testes de `sincronizar()` com 429 devem usar `vi.useFakeTimers()` e terminar com `vi.useRealTimers()`; como `naoAntesDe` é estado de módulo, expor um `_reiniciarSincronizacaoParaTeste()` (padrão `_definirArmazemParaTeste`/`_definirBackendParaTeste` do repo) ou `vi.resetModules()` para não vazar entre testes de `api.test.ts`.

### Pitfall 6: Foco e `Esc` na confirmação inline
Foco deve ir a `Cancelar` ao abrir, voltar ao `Descartar` ao cancelar, ao primeiro `Descartar` restante no sucesso e a `Cancelar` na falha (UI-SPEC "Accessibility Contract"). Quando o último item sai a barra inteira desmonta — não tentar focar. Em jsdom, verificar `document.activeElement`.

### Pitfall 7: `atualizarItem` (leitura-depois-escrita) fora do escopo
`fila.atualizarItem` lista tudo e regrava; se outra aba removeu o item entre as duas operações, o `put` o ressuscitaria. Não é o BUG-01 (id) e não foi pedido; manter, mas com v3 trocar `gravar(LOJA_FILA, String(id), {...item,...patch})` pelo `put` do item (mesma chamada, formato novo). Registrar como risco residual.

### Pitfall 8: Dois ramos idênticos no sincronizador
`drenarFila` tem `else if (400 || 422 || 4xx)` e um `else` final com o mesmo corpo (`marcarPermanente`). Ao inserir o ramo 429, aproveitar para colapsar em um só `else` (código morto da própria linha tocada).

## Code Examples

### Migração v3 (esqueleto validado pelos spikes)
```ts
// Source: spikes desta pesquisa (fake-indexeddb 6.2.8) + padrão existente de banco.ts migrarFila
function migrarFila(db: IDBDatabase, tx: IDBTransaction): void {
  const config = { keyPath: "id", autoIncrement: true } as const;
  if (!db.objectStoreNames.contains(LOJA_FILA)) { db.createObjectStore(LOJA_FILA, config); return; }
  const velha = tx.objectStore(LOJA_FILA);
  if (velha.keyPath === "id" && velha.autoIncrement) return;
  const todos = velha.getAll();
  todos.onsuccess = () => {
    db.deleteObjectStore(LOJA_FILA);
    const nova = db.createObjectStore(LOJA_FILA, config);
    const itens = (todos.result as { valor?: unknown }[])
      .map((r) => r?.valor)
      .filter((v): v is Record<string, unknown> => typeof v === "object" && v !== null);
    const idValido = (v: Record<string, unknown>) => Number.isInteger(v.id) && (v.id as number) > 0;
    for (const v of itens.filter(idValido).sort((a, b) => (a.id as number) - (b.id as number))) nova.put(v);
    for (const v of itens.filter((v) => !idValido(v))) { const { id: _descartado, ...resto } = v; nova.add(resto); }
  };
}
```

### Teste de concorrência (memória e IDB fake)
```ts
// Falha antes da correção (ids 1,1 e uma única escrita na fila — spike).
it("duas enfileirar concorrentes nunca devolvem o mesmo id nem perdem escrita", async () => {
  const itens = await Promise.all(
    Array.from({ length: 10 }, (_, i) => enfileirar({ method: "POST", path: `/variaveis/${i}`, body: "{}" })),
  );
  expect(new Set(itens.map((i) => i.id)).size).toBe(10);
  expect((await listarFila()).map((i) => i.path).sort()).toEqual(itens.map((i) => i.path).sort());
});
```
Em `banco.idb.test.ts` o mesmo teste roda sobre o IDB fake; para simular "duas abas" de forma mais fiel, abrir uma conexão extra direta (`indexedDB.open("fincontrol-offline", 3)`) e fazer `add` concorrente com `enfileirar` (padrão do Spike 2).

### Parse de `Retry-After` (testes em `offline.test.ts`)
```ts
expect(esperaDoRetryAfter("30", 0)).toBe(30_000);
expect(esperaDoRetryAfter(new Date(45_000).toUTCString(), 0)).toBe(45_000);
expect(esperaDoRetryAfter(null, 0)).toBe(60_000);
expect(esperaDoRetryAfter("abc", 0)).toBe(60_000);
expect(esperaDoRetryAfter("0", 0)).toBe(1_000);        // piso
expect(esperaDoRetryAfter("86400", 0)).toBe(300_000);  // teto
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `proximoId()` = `max(listar())+1` | `add()` em loja `autoIncrement` | esta fase (v3) | Id atômico entre abas; ids nunca reaproveitados. |
| Envelope `{chave, valor}` na `fila` | `ItemFila` cru com `id` inline | esta fila v3 | `Armazem` precisa distinguir lojas com/sem envelope. |
| 429 → `permanente` (4xx genérico) | 429 → `erro` + reagendar | esta fase | Item volta a ser elegível (`aProcessar`) e conta como "pendente". |

**Deprecated/outdated:** `proximoId`; o comentário de `banco.ts` ("v2 recria `fila` com keyPath chave") deve ser atualizado para o histórico v1→v2→v3.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Teto de 300 000 ms (5 min) e piso de 1 000 ms para o `Retry-After` | Pattern 2 | CONTEXT fixa só "teto" e "60 s quando ausente", sem valor do teto; um teto maior/menor é uma troca trivial (constante). |
| A2 | 429 interrompe o drain inteiro (itens seguintes não são tentados) | Pattern 2 | Se o usuário preferir seguir para os próximos, mais 429 em sequência; CONTEXT diz "parar o drain", coerente. |
| A3 | `sincronizar()` deve recusar disparos antes de `naoAntesDe` (resposta sintética) | Pattern 2 | Sem o guarda, `online`/foreground/botão reenviam antes do `Retry-After` — viola o critério 3. Escolha do planner. |
| A4 | O padrão de 60 s é o caminho efetivo em apps nativos/modo local por falta de `expose_headers` | Pitfall 4 | Se o CORS for exposto depois, o header passa a valer sem mudança no cliente. Não verificado em runtime nativo (só pela leitura do middleware). |
| A5 | Aba v2 aberta receberá `VersionError` ao reabrir com versão 2 depois do upgrade v3 | Runtime State Inventory | Comportamento da especificação do IndexedDB (`open` com versão menor que a existente rejeita); não reproduzido em spike. Impacto: erro visível até recarregar. |

## Open Questions (RESOLVED)

1. **`Access-Control-Expose-Headers: Retry-After` no backend** (RESOLVED)
   - What we know: o header é emitido, o CORS não o expõe cross-origin (`main.py:280-281`).
   - What's unclear: se vale uma fase/backlog de backend; a Fase 3 é só-cliente.
   - Recommendation: manter o padrão de 60 s e registrar item de backlog.
   - **Decisão (plano 03-02):** fora de escopo e deferido. O cliente lê o header quando visível (web same-origin) e usa o padrão de 60 s no nativo/modo local; backend inalterado, `expose_headers=["Retry-After"]` fica como item de backlog documentado no objetivo do 03-02. Nenhum teste presume a leitura do header em modo nativo.

2. **Estilo do `Armazem` para a `fila` (descritor por loja vs. métodos próprios)** (RESOLVED)
   - What we know: ambos funcionam; o descritor mexe menos nos testes.
   - Recommendation: descritor `envelope` por loja dentro de `ArmazemIndexedDB`, `adicionar` na interface; planner pode optar pelo outro desde que `armazemMemoria` e o IDB real tenham a mesma semântica de gerador.
   - **Decisão (plano 03-01):** descritor por loja dentro de `ArmazemIndexedDB` (a `fila` guarda o `ItemFila` cru, o `cache` mantém o envelope) e `Armazem.adicionar` na interface; `armazemMemoria` com contador atômico, sem `await` entre ler o contador e gravar.

3. **Mensagem do `AvisoSair` durante o intervalo do 429** (RESOLVED)
   - O texto "o servidor devolveu erro" é aceitável; mencionar a espera é opcional e foi deixado fora (UI-SPEC não o inclui).
   - **Decisão (plano 03-02):** `AvisoSair` fica inalterado; o 429 não sinaliza rede, então `motivoDaFalha` cai em "o servidor devolveu erro", que é verdadeiro.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Node + npx | vitest, tsc, eslint | ✓ | rodou `npx vitest run` (vitest 4.1.11) | — |
| fake-indexeddb | teste IDB | ✓ | 6.2.8 | — |
| jsdom | testes de componente | ✓ | ^30.0.1 | — |
| Python/backend | — | n/a | fase só-cliente | — |

**Missing dependencies with no fallback:** none
**Missing dependencies with fallback:** none

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | vitest 4.1.11 (+ jsdom por arquivo, @testing-library/react 16, user-event 14, fake-indexeddb 6.2.8) |
| Config file | none (sem bloco `test:` em `vite.config.ts`; ambiente padrão = node; DOM via `// @vitest-environment jsdom`) |
| Quick run command | `cd frontend && npx vitest run src/offline src/components/OfflineBar.test.tsx src/pages/Dashboard.test.tsx src/api.test.ts src/components/AvisoSair.test.tsx src/sessaoOffline.test.ts` (baseline medido: 99 testes verdes em ~1,2 s antes das mudanças) |
| Full suite command | `cd frontend && npm test && npm run lint && npx tsc --noEmit` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| BUG-01 | `Promise.all` de N `enfileirar` ⇒ N ids distintos e N itens em `listarFila` (memória) | unit | `npx vitest run src/offline/offline.test.ts -t "concorrentes"` | ✅ arquivo; teste novo — **escrever vermelho primeiro** (spike: ids 1,1) |
| BUG-01 | idem sobre IndexedDB fake + `add` concorrente por 2ª conexão ("duas abas") | integration | `npx vitest run src/offline/banco.idb.test.ts -t "concorrentes"` | ✅ arquivo; teste novo |
| BUG-01 | Migração v2→v3: preserva itens, ordem por `id`, ids não sequenciais, gerador = `max+1`, item de id inválido entra por `add`, registro sem `valor` descartado | integration | `npx vitest run src/offline/banco.idb.test.ts -t "migração"` | ✅ arquivo; testes novos (helper `abrirV2` análogo a `abrirV1`) |
| BUG-01 | v1→v3 (testes existentes "v1 → v2" continuam passando, renomear título) | integration | idem | ✅ ajustar títulos |
| BUG-01 | `armazemMemoria` não reaproveita id após `apagar`/`limpar` | unit | `npx vitest run src/offline/offline.test.ts` | ❌ Wave 0 (novo) |
| BUG-02 (429) | 429 ⇒ item `erro`, `aProcessar` o inclui, drain para (itens seguintes intocados), `Resultado.retryAfterMs`, `parouPorRede:false`, `erros:1` | unit | `npx vitest run src/offline/offline.test.ts -t "429"` | ✅ arquivo; testes novos |
| BUG-02 (429) | `esperaDoRetryAfter`: segundos, HTTP-date, ausente/inválido ⇒ 60 s, piso 1 s, teto 5 min | unit | idem | ❌ Wave 0 (novo) |
| BUG-02 (429) | `sincronizar()` com fake timers: fetch 429+`Retry-After: 30` ⇒ nenhum fetch aos 29 s, novo drain aos 30 s; chamada manual antes disso não bate no servidor | unit | `npx vitest run src/api.test.ts -t "Retry-After"` | ✅ arquivo; testes novos |
| BUG-02 (429) | `executarDaFila` lê o header `Retry-After` do `Response` | unit | idem | ✅ novo (via `sincronizar()` com `fetch` mockado) |
| BUG-02 (UI) | `estadoOffline().recusadas` conta `permanente`; barra aparece só com recusadas; título n=1/n>1; item mostra método+caminho+`Servidor: …` (+ "sem detalhe", sem `undefined`, truncagem 280 com `title`) | component | `npx vitest run src/components/OfflineBar.test.tsx` | ❌ Wave 0 (arquivo novo) |
| BUG-02 (UI) | Descartar: confirmação 2 etapas, foco (`Cancelar`/`Descartar`), cancelar não remove, sucesso remove + evento `fincontrol:atualizar` + toast, falha mantém item e habilita botões | component | idem | ❌ Wave 0 |
| BUG-03 | Todos zero ⇒ eyebrow `Saldo do mês`, `.leitura` exata, sem `economia|vermelho`, sem `.fio`, cor neutra | component | `npx vitest run src/pages/Dashboard.test.tsx -t "zerado"` | ✅ arquivo; **alterar** teste `mês zerado…` (remover o comentário "fixá-lo viraria re-pin") e adicionar casos |
| BUG-03 | Casos parciais inalterados: entradas>0 e despesa 0 ⇒ `Economia mensal`/`fecha o mês com economia`; entradas 0 e variáveis>0 ⇒ `Faltando no mês`/`fecha no vermelho`; entradas=despesas>0 ⇒ `Economia mensal` | component | idem | ✅ novos |
| BUG-03 | Mês anterior com saldo≠0 e atual zerado ⇒ chip de variação presente e eyebrow `Saldo do mês` | component | idem | ✅ novo |

### Existing tests that must change
- `src/offline/banco.idb.test.ts`: (1) `describe.each([LOJA_CACHE, LOJA_FILA])` → só `LOJA_CACHE` (a `fila` v3 não aceita valor sem `id` nem chave arbitrária); (2) "não mistura as lojas" idem (ou reescrever com `enfileirar` + `gravar(LOJA_CACHE,…)`); (3) `describe("migração do banco v1 → v2")` → renomear para v1/v2 → v3 e revisar o comentário do teste "v1 recusava a fila (comprova o bug) e a v2 passa a aceitar" (a asserção do `DataError` na v1 continua válida, só o texto muda); (4) o teste "preserva registros legíveis da fila v1…" continua válido (item id 5 ⇒ próximo 6; `{id:6, lixo:true}` descartado); (5) "rejeita com mensagem clara quando outra aba segura o banco antigo" continua válido (abre v1, app pede v3).
- `src/offline/offline.test.ts`: nenhuma asserção atual quebra (numeração `[1,2]`; 422 ⇒ `permanente` continua) — apenas **adicionar** testes. O `describe("fila de escritas")` fica como está.
- `src/pages/Dashboard.test.tsx`: o teste `mês zerado renderiza sem NaN, undefined nem Infinity` (L129) tem o comentário L138-139 que declara "fixá-lo viraria re-pin" — **remover o comentário e fixar** o novo texto (BUG-03 está sendo resolvido; fixar passa a ser correto). Os demais (`saldo positivo`, `saldo negativo`) pinam o ramo não-zerado e não mudam.
- `src/api.test.ts`, `src/components/AvisoSair.test.tsx`, `src/sessaoOffline.test.ts`: não esperam quebra (usam `armazemMemoria()`; `Resultado` com campo opcional novo). Rodar para confirmar.
- `OfflineBar.test.tsx`: não existe hoje — criar.

### Sampling Rate
- **Per task commit:** o arquivo de teste tocado (`npx vitest run <arquivo>`; cada um < 2 s).
- **Per wave merge:** quick run command acima (~1-2 s).
- **Phase gate:** `npm test && npm run lint && npx tsc --noEmit` verdes antes de `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `src/components/OfflineBar.test.tsx` — cobre BUG-02 (UI): arquivo novo, jsdom, `vi.mock("../api")`, `armazemMemoria`, reset de `estadoOffline`.
- [ ] Teste de concorrência **vermelho primeiro** (memória e IDB) antes de tocar `banco.ts`/`fila.ts` — prova a falha anterior à correção (critério do CONTEXT).
- [ ] Helper `abrirV2()` em `banco.idb.test.ts` (cria `cache` e `fila` com keyPath `chave`) para os testes v2→v3.
- [ ] Hook de teste para o estado de módulo de `api.sincronizar()` (`naoAntesDe`/timer) — ver Pitfall 5.
- Framework install: nenhum.

## Security Domain

### Applicable ASVS Categories (nível 1; `security_enforcement` habilitado)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (fluxo 401/renovar existente, inalterado) | — |
| V3 Session Management | no | — |
| V4 Access Control | no | — |
| V5 Input Validation | yes | `Retry-After` e `detail` vêm do servidor (entrada não confiável): parse defensivo com clamp (evita `NaN`/`setTimeout` fora de faixa); `item.erro` renderizado só como **texto** React (sem `dangerouslySetInnerHTML`), truncado em 280 caracteres. |
| V6 Cryptography | no | — |
| V8 Data Protection | yes | Nunca perder escrita do dono em silêncio: migração preserva `valor` legível; descarte exige confirmação explícita; falha de descarte mantém o item. |

### Known Threat Patterns for este stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Resposta do servidor com `Retry-After` gigante/inválido | Denial of Service (cliente nunca sincroniza) | Clamp entre 1 s e 5 min; inválido ⇒ 60 s. |
| `detail` do servidor com HTML/script exibido na barra | Tampering / XSS | Renderização como texto React; truncagem; sem HTML injetado. |
| Migração que corrompe/derruba a fila | Tampering / DoS | Validar ids; nunca descartar `valor` legível; upgrade falho aborta sem apagar (a v2 permanece). |
| Descarte acidental de escrita | Repudiation / perda de dados | Confirmação inline em duas etapas, foco inicial em `Cancelar`. |

## Sources

### Primary (HIGH confidence)
- Código lido nesta sessão: `frontend/src/offline/{banco,fila,estadoOffline,sincronizador,cache,otimista}.ts`, `banco.idb.test.ts`, `offline.test.ts`; `frontend/src/api.ts` (L1-95, 285-400); `components/OfflineBar.tsx`, `AvisoSair.tsx`, `Toast.tsx`, `Fio.tsx`; `pages/Dashboard.tsx` (L62-110, 215-262), `Dashboard.test.tsx`; `main.tsx`; `app.css` L1148-1158; `backend/app/main.py` (L120-140, 270-290); `frontend/package.json`.
- Spikes executados nesta sessão com `fake-indexeddb` 6.2.8 / vitest 4.1.11 (resultados reproduzidos no corpo; arquivo temporário removido).
- `.planning/phases/03-*/03-CONTEXT.md`, `03-UI-SPEC.md`, `.planning/REQUIREMENTS.md`, `.planning/codebase/{TESTING,CONVENTIONS}.md`.

### Secondary (MEDIUM confidence)
- MDN: `IDBObjectStore.add`, header `Retry-After` (formato segundos ou HTTP-date) — documentação oficial citada de memória do domínio; semântica conferida indiretamente pelos spikes (`add` retorna a chave gerada; `put` com chave explícita avança o gerador).

### Tertiary (LOW confidence)
- Comportamento de aba v2 reabrindo o banco após upgrade v3 (A5) — pela especificação, não reproduzido.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — nenhuma dependência nova; versões lidas do disco.
- Architecture: HIGH — migração e concorrência reproduzidas em spike; pontos de edição lidos linha a linha.
- Pitfalls: HIGH para 1-3, 5-8 (derivados de código/testes lidos); MEDIUM para 4 (CORS lido no middleware, não testado em runtime nativo).

**Research date:** 2026-12-19
**Valid until:** 2027-01-18 (stack estável; revalidar se `banco.ts`/`sincronizador.ts` mudarem antes da execução)
