/** Armazém chave/valor do offline.
 *
 * Duas lojas: `cache` (última resposta boa de cada GET) e `fila` (escritas que
 * ainda não chegaram ao servidor). Em runtime é IndexedDB; nos testes injeta-se
 * um armazém em memória — o vitest roda em node, sem IndexedDB.
 *
 * Nada aqui decide política: cache e fila só leem/gravam. Quem decide o que
 * fazer com um 409, por exemplo, é o sincronizador. */

export interface Armazem {
  ler<T>(loja: string, chave: string): Promise<T | undefined>;
  gravar<T>(loja: string, chave: string, valor: T): Promise<void>;
  listar<T>(loja: string): Promise<T[]>;
  apagar(loja: string, chave: string): Promise<void>;
  limpar(loja: string): Promise<void>;
  /** Só vale para lojas autoIncrement (a `fila`): a PRÓPRIA loja gera o id
   *  dentro da transação de escrita, então duas abas nunca recebem o mesmo.
   *  Devolve o valor já com o `id` gerado. */
  adicionar<T extends { id: number }>(loja: string, valor: Omit<T, "id">): Promise<T>;
}

// Acoplamento a ter em mente: na `fila` o registro é o próprio item (sem
// envelope), então a `chave` string de ler/gravar/apagar é `String(item.id)`.

export const LOJA_CACHE = "cache";
export const LOJA_FILA = "fila";

const BANCO = "fincontrol-offline";
/** Histórico do esquema:
 *  - v1: `fila` com keyPath "id" sem autoIncrement, mas `gravar` guardava
 *    `{ chave, valor }` (sem `id`): todo `put` falhava com DataError.
 *  - v2: `fila` recriada com keyPath "chave" (envelope), igual ao `cache`. O id
 *    era calculado lendo a fila e gravando depois: duas abas geravam o mesmo id e
 *    a segunda escrita sobrescrevia a primeira em silêncio (BUG-01).
 *  - v3: `fila` com keyPath "id" + autoIncrement e o item cru (sem envelope); o
 *    id nasce na própria transação de escrita. O `cache` segue `{ keyPath: "chave" }`. */
const VERSAO = 3;
const KEY_PATH = "chave";

const idValido = (id: unknown): id is number => typeof id === "number" && Number.isInteger(id) && id > 0;

/** Leva a `fila` v1/v2 para a v3 sem perder nenhum valor legível: itens com id
 *  válido e único entram por `put` em ordem de id (o gerador passa a max+1); os
 *  demais (id inválido ou repetido) entram por `add`, ganhando id novo. Só o
 *  registro sem `valor` objeto é descartado. Um `put` com id inválido abortaria o
 *  upgrade e travaria o banco inteiro, por isso nunca é tentado. O `cache` não é
 *  tocado. */
function migrarFila(db: IDBDatabase, tx: IDBTransaction): void {
  if (!db.objectStoreNames.contains(LOJA_FILA)) {
    db.createObjectStore(LOJA_FILA, { keyPath: "id", autoIncrement: true });
    return;
  }
  const velha = tx.objectStore(LOJA_FILA);
  if (velha.keyPath === "id" && velha.autoIncrement) return;
  const todos = velha.getAll();
  todos.onsuccess = () => {
    db.deleteObjectStore(LOJA_FILA);
    const nova = db.createObjectStore(LOJA_FILA, { keyPath: "id", autoIncrement: true });
    const valores: Record<string, unknown>[] = [];
    for (const r of todos.result as { valor?: unknown }[]) {
      const v = r?.valor;
      if (typeof v === "object" && v !== null && !Array.isArray(v)) valores.push(v as Record<string, unknown>);
    }
    const usados = new Set<number>();
    const comId: Record<string, unknown>[] = [];
    const semId: Record<string, unknown>[] = [];
    for (const v of valores) {
      if (idValido(v.id) && !usados.has(v.id)) {
        usados.add(v.id);
        comId.push(v);
      } else {
        semId.push(v);
      }
    }
    comId.sort((a, b) => (a.id as number) - (b.id as number));
    for (const v of comId) nova.put(v);
    for (const v of semId) {
      const copia = { ...v };
      delete copia.id;
      nova.add(copia);
    }
  };
}

class ArmazemIndexedDB implements Armazem {
  private abrir(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(BANCO, VERSAO);
      let bloqueado = false;
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(LOJA_CACHE)) db.createObjectStore(LOJA_CACHE, { keyPath: KEY_PATH });
        migrarFila(db, req.transaction!);
      };
      // Outra aba ainda segura o banco antigo aberto: sem rejeitar aqui a
      // promessa ficaria pendurada até ela fechar.
      req.onblocked = () => {
        bloqueado = true;
        reject(new Error("Banco offline bloqueado por outra aba; feche as outras abas do app e tente de novo."));
      };
      req.onsuccess = () => {
        const db = req.result;
        // Conexão já rejeitada por onblocked: não a deixa aberta bloqueando outros.
        if (bloqueado) { db.close(); return; }
        // Aba nova quer atualizar o esquema: libera, não bloqueia.
        db.onversionchange = () => db.close();
        resolve(db);
      };
      req.onerror = () => reject(req.error);
    });
  }

  private async com<T>(loja: string, modo: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest): Promise<T> {
    const db = await this.abrir();
    return new Promise<T>((resolve, reject) => {
      try {
        const tx = db.transaction(loja, modo);
        const req = fn(tx.objectStore(loja));
        // Só resolve no commit: o dado já está durável quando a promessa volta.
        tx.oncomplete = () => { db.close(); resolve(req.result as T); };
        tx.onerror = () => { db.close(); reject(tx.error ?? req.error); };
        tx.onabort = () => { db.close(); reject(tx.error ?? req.error ?? new Error("Transação IndexedDB abortada")); };
      } catch (e) {
        db.close();
        reject(e);
      }
    });
  }

  /** A `fila` guarda o item cru (chave numérica = id); o `cache` usa o envelope
   *  `{ chave, valor }`. */
  private chaveDe(loja: string, chave: string): IDBValidKey {
    return loja === LOJA_FILA ? Number(chave) : chave;
  }

  async ler<T>(loja: string, chave: string): Promise<T | undefined> {
    const r = await this.com<unknown>(loja, "readonly", (s) => s.get(this.chaveDe(loja, chave)));
    if (loja === LOJA_FILA) return r as T | undefined;
    return (r as { valor: T } | undefined)?.valor;
  }

  gravar<T>(loja: string, chave: string, valor: T): Promise<void> {
    // Na fila o item já carrega o `id` (keyPath): `chave` é só `String(id)`.
    return this.com<void>(loja, "readwrite", (s) => s.put(loja === LOJA_FILA ? valor : { chave, valor }));
  }

  async listar<T>(loja: string): Promise<T[]> {
    const r = await this.com<unknown[]>(loja, "readonly", (s) => s.getAll());
    if (loja === LOJA_FILA) return r as T[];
    return (r as { valor: T }[]).map((x) => x.valor);
  }

  apagar(loja: string, chave: string): Promise<void> {
    return this.com<void>(loja, "readwrite", (s) => s.delete(this.chaveDe(loja, chave)));
  }

  async adicionar<T extends { id: number }>(loja: string, valor: Omit<T, "id">): Promise<T> {
    // O id vem do autoIncrement da loja, gerado dentro desta transação readwrite.
    const id = await this.com<number>(loja, "readwrite", (s) => s.add(valor));
    return { ...valor, id } as unknown as T;
  }

  limpar(loja: string): Promise<void> {
    return this.com<void>(loja, "readwrite", (s) => s.clear());
  }
}

let atual: Armazem | null = null;

/** O armazém da plataforma (IndexedDB), criado na primeira chamada. */
export function armazem(): Armazem {
  if (!atual) atual = new ArmazemIndexedDB();
  return atual;
}

/** Só para testes: injeta um armazém em memória / limpa o memoizado. */
export function _definirArmazemParaTeste(a: Armazem | null): void {
  atual = a;
}

/** Armazém em memória — usado nos testes e como degradação onde não há IndexedDB. */
export function armazemMemoria(): Armazem {
  const lojas = new Map<string, Map<string, unknown>>();
  // Gerador de ids por loja, como o autoIncrement: só avança (apagar e limpar
  // não o fazem recuar).
  const contadores = new Map<string, number>();
  const loja = (n: string) => {
    if (!lojas.has(n)) lojas.set(n, new Map());
    return lojas.get(n)!;
  };
  return {
    ler: async (l, c) => loja(l).get(c) as never,
    gravar: async (l, c, v) => {
      const id = (v as { id?: unknown } | null)?.id;
      if (idValido(id)) contadores.set(l, Math.max(contadores.get(l) ?? 0, id));
      loja(l).set(c, v);
    },
    listar: async (l) => [...loja(l).values()] as never,
    apagar: async (l, c) => { loja(l).delete(c); },
    limpar: async (l) => { loja(l).clear(); },
    // Atômico no event loop: sem `await` entre ler o contador e gravar.
    adicionar: async (l, v) => {
      const id = (contadores.get(l) ?? 0) + 1;
      contadores.set(l, id);
      const item = { ...v, id };
      loja(l).set(String(id), item);
      return item as never;
    },
  };
}
