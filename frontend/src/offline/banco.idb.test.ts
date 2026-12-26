// IndexedDB de verdade (fake-indexeddb implementa a especificação, inclusive o
// DataError de put sem keyPath). Os demais testes do offline usam o armazém em
// memória, que não pega erro de esquema — este arquivo sim.
import "fake-indexeddb/auto";
import { IDBFactory } from "fake-indexeddb";
import { beforeEach, describe, expect, it } from "vitest";
import { _definirArmazemParaTeste, armazem, LOJA_CACHE, LOJA_FILA } from "./banco";
import { guardarGet, lerGet, limparCache } from "./cache";
import {
  conflitos, enfileirar, limparFila, listarFila, marcarConflito, marcarErro, pendentes,
  reativarSemIfMatch, removerItem,
} from "./fila";

beforeEach(() => {
  // Banco novo a cada teste, sem herdar nada do anterior.
  globalThis.indexedDB = new IDBFactory();
  _definirArmazemParaTeste(null);
});

describe("armazém IndexedDB — loja cache", () => {
  const loja = LOJA_CACHE;
  it("grava, lê, lista, apaga e limpa", async () => {
    const a = armazem();
    expect(await a.ler(loja, "x")).toBeUndefined();

    await a.gravar(loja, "x", { n: 1 });
    await a.gravar(loja, "y", { n: 2 });
    expect(await a.ler(loja, "x")).toEqual({ n: 1 });
    expect((await a.listar<{ n: number }>(loja)).map((v) => v.n).sort()).toEqual([1, 2]);

    await a.gravar(loja, "x", { n: 10 }); // sobrescreve a mesma chave
    expect(await a.ler(loja, "x")).toEqual({ n: 10 });
    expect(await a.listar(loja)).toHaveLength(2);

    await a.apagar(loja, "x");
    expect(await a.ler(loja, "x")).toBeUndefined();
    expect(await a.listar(loja)).toHaveLength(1);

    await a.limpar(loja);
    expect(await a.listar(loja)).toEqual([]);
  });

  it("não mistura as lojas", async () => {
    await armazem().gravar(LOJA_CACHE, "k", { v: 1 });
    const item = await enfileirar({ method: "PATCH", path: "/metas/1" });
    expect(await armazem().ler(LOJA_FILA, "999")).toBeUndefined();
    expect(await armazem().listar(LOJA_FILA)).toEqual([item]);
    expect(await armazem().ler(LOJA_CACHE, "k")).toEqual({ v: 1 });
  });
});

describe("cache sobre IndexedDB", () => {
  it("guarda e devolve a última resposta de um GET; limparCache esvazia", async () => {
    await guardarGet("/variaveis?mes=1", [{ id: 1 }]);
    expect((await lerGet<{ id: number }[]>("/variaveis?mes=1"))?.dados).toEqual([{ id: 1 }]);
    await limparCache();
    expect(await lerGet("/variaveis?mes=1")).toBeNull();
  });
});

describe("fila de escritas sobre IndexedDB", () => {
  it("enfileira em ordem, atualiza status, remove e limpa", async () => {
    const a = await enfileirar({ method: "PATCH", path: "/variaveis/1", body: "{}", ifMatch: "1" });
    const b = await enfileirar({ method: "DELETE", path: "/metas/2", ifMatch: "3" });
    const c = await enfileirar({ method: "POST", path: "/variaveis", body: "{\"v\":1}" });
    expect([a.id, b.id, c.id]).toEqual([1, 2, 3]);
    expect((await listarFila()).map((i) => i.id)).toEqual([1, 2, 3]);
    expect((await pendentes()).map((i) => i.id)).toEqual([1, 2, 3]);

    await marcarConflito(a.id, "outro aparelho salvou antes");
    await marcarErro(b.id, "503");
    expect((await conflitos()).map((i) => i.id)).toEqual([1]);
    expect((await pendentes()).map((i) => i.id)).toEqual([3]);
    expect((await listarFila()).find((i) => i.id === 2)?.erro).toBe("503");

    await reativarSemIfMatch(a.id);
    const reativado = (await listarFila()).find((i) => i.id === 1)!;
    expect(reativado.status).toBe("pendente");
    expect(reativado.ifMatch).toBeNull();
    expect(reativado.method).toBe("PATCH"); // o resto do item sobrevive ao update

    await removerItem(b.id);
    expect((await listarFila()).map((i) => i.id)).toEqual([1, 3]);
    // o id seguinte nunca reaproveita o de quem ainda está na fila
    expect((await enfileirar({ method: "DELETE", path: "/metas/9" })).id).toBe(4);

    await limparFila();
    expect(await listarFila()).toEqual([]);
  });
});

// Cada operação de ArmazemIndexedDB abre a PRÓPRIA conexão: 10 chamadas
// concorrentes são 10 conexões independentes disputando o id, como várias abas.
describe("fila sobre IndexedDB: id atômico (BUG-01)", () => {
  it("enfileiras concorrentes nunca devolvem o mesmo id nem perdem escrita", async () => {
    const paths = Array.from({ length: 10 }, (_, i) => `/variaveis/${i}`);
    const itens = await Promise.all(paths.map((path) => enfileirar({ method: "PATCH", path })));
    expect(new Set(itens.map((i) => i.id)).size).toBe(10);
    const fila = await listarFila();
    expect(fila).toHaveLength(10);
    expect(fila.map((i) => i.path).sort()).toEqual([...paths].sort());
    const ids = fila.map((i) => i.id);
    expect(ids).toEqual([...ids].sort((a, b) => a - b));
  });

  it("id de item removido nunca é reaproveitado", async () => {
    const a = await enfileirar({ method: "PATCH", path: "/variaveis/1" });
    const b = await enfileirar({ method: "PATCH", path: "/variaveis/2" });
    await removerItem(Math.max(a.id, b.id));
    const c = await enfileirar({ method: "PATCH", path: "/variaveis/3" });
    expect(c.id).toBeGreaterThan(Math.max(a.id, b.id));
  });

  it("duas conexões (abas) gerando ids ao mesmo tempo (BUG-01)", async () => {
    await enfileirar({ method: "PATCH", path: "/variaveis/0" }); // cria o banco na v3
    const outraAba = await new Promise<IDBDatabase>((resolve, reject) => {
      const req = indexedDB.open("fincontrol-offline", 3);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    const addCru = (path: string) =>
      new Promise<number>((resolve, reject) => {
        const tx = outraAba.transaction("fila", "readwrite");
        const req = tx.objectStore("fila").add({
          method: "PATCH", path, body: null, ifMatch: null, criadoEm: "2026-01-01T00:00:00.000Z", status: "pendente",
        });
        tx.oncomplete = () => resolve(req.result as number);
        tx.onerror = tx.onabort = () => reject(tx.error);
      });
    try {
      const resultados = await Promise.all([
        addCru("/aba/1"), enfileirar({ method: "PATCH", path: "/app/1" }),
        addCru("/aba/2"), enfileirar({ method: "PATCH", path: "/app/2" }),
        addCru("/aba/3"), enfileirar({ method: "PATCH", path: "/app/3" }),
      ]);
      const ids = resultados.map((r) => (typeof r === "number" ? r : r.id));
      expect(new Set(ids).size).toBe(6);
      const fila = await listarFila();
      expect(fila).toHaveLength(7);
      expect(new Set(fila.map((i) => i.id)).size).toBe(7);
    } finally {
      outraAba.close();
    }
  });
});

/** Cria o banco exatamente como a v1 (a de produção até aqui) criava. */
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

function terminar(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = tx.onabort = () => reject(tx.error);
  });
}

/** Cria o banco exatamente como a v2 (envelope `{ chave, valor }` na fila) criava. */
function abrirV2(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("fincontrol-offline", 2);
    req.onupgradeneeded = () => {
      req.result.createObjectStore("cache", { keyPath: "chave" });
      req.result.createObjectStore("fila", { keyPath: "chave" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

const itemV2 = (id: unknown, path: string, extra: Record<string, unknown> = {}) => ({
  id, method: "PATCH", path, body: null, ifMatch: "1", criadoEm: "2026-01-01T00:00:00.000Z", status: "pendente", ...extra,
});

describe("migração do banco v2 → v3", () => {
  it("migração v2 preserva todos os itens, ordenados por id, e o próximo id é max+1", async () => {
    const v2 = await abrirV2();
    const tx = v2.transaction("fila", "readwrite");
    const itens = [
      itemV2(10, "/dez", { body: "{\"a\":1}", ifMatch: "4" }),
      itemV2(2, "/dois", { status: "conflito", erro: "outro aparelho salvou antes" }),
      itemV2(7, "/sete", { ifMatch: null }),
    ];
    for (const i of itens) tx.objectStore("fila").put({ chave: String(i.id), valor: i });
    await terminar(tx);
    v2.close();

    expect(await listarFila()).toEqual([itens[1], itens[2], itens[0]]);
    expect((await enfileirar({ method: "POST", path: "/novo" })).id).toBe(11);
  });

  it("migração v2: item com id inválido ou repetido entra por add e não é descartado", async () => {
    const v2 = await abrirV2();
    const tx = v2.transaction("fila", "readwrite");
    const fila = tx.objectStore("fila");
    fila.put({ chave: "a3", valor: itemV2(3, "/valido3") });
    fila.put({ chave: "b5", valor: itemV2(5, "/valido5") });
    fila.put({ chave: "c-sem-id", valor: { method: "PATCH", path: "/sem-id" } });
    fila.put({ chave: "d-zero", valor: itemV2(0, "/id-zero") });
    fila.put({ chave: "e-texto", valor: itemV2("x", "/id-texto") });
    fila.put({ chave: "z5", valor: itemV2(5, "/repetido5") });
    await terminar(tx);
    v2.close();

    const migrada = await listarFila();
    expect(migrada.map((i) => i.path).sort()).toEqual(
      ["/valido3", "/valido5", "/sem-id", "/id-zero", "/id-texto", "/repetido5"].sort(),
    );
    const porPath = new Map(migrada.map((i) => [i.path, i.id]));
    expect(porPath.get("/valido3")).toBe(3);
    expect(porPath.get("/valido5")).toBe(5);
    for (const p of ["/sem-id", "/id-zero", "/id-texto", "/repetido5"]) {
      expect(porPath.get(p)).toBeGreaterThan(5);
    }
    expect(new Set(migrada.map((i) => i.id)).size).toBe(6);
  });

  it("migração v2: descarta só registro sem valor objeto e mantém o cache", async () => {
    const v2 = await abrirV2();
    const cache = v2.transaction("cache", "readwrite");
    cache.objectStore("cache").put({ chave: "/metas", valor: { chave: "/metas", dados: [1], em: "2026-01-01T00:00:00.000Z" } });
    await terminar(cache);
    const tx = v2.transaction("fila", "readwrite");
    tx.objectStore("fila").put({ chave: "x" });
    tx.objectStore("fila").put({ chave: "y", valor: "texto" });
    tx.objectStore("fila").put({ chave: "4", valor: itemV2(4, "/unico") });
    await terminar(tx);
    v2.close();

    expect((await listarFila()).map((i) => i.path)).toEqual(["/unico"]);
    expect((await lerGet<number[]>("/metas"))?.dados).toEqual([1]);
  });

  it("migração v2: banco já na v3 reabre sem remigrar", async () => {
    const a = await enfileirar({ method: "PATCH", path: "/a" });
    const b = await enfileirar({ method: "PATCH", path: "/b" });
    _definirArmazemParaTeste(null); // nova abertura do banco
    expect(await listarFila()).toEqual([a, b]);
    expect((await enfileirar({ method: "PATCH", path: "/c" })).id).toBe(b.id + 1);
  });
});

describe("migração do banco v1 → v3", () => {
  it("v1 recusava a fila (comprova o bug) e a v3 passa a aceitar, sem perder o cache", async () => {
    const v1 = await abrirV1();
    // O put que o código antigo fazia na fila: registro sem o campo `id`.
    expect(() => v1.transaction("fila", "readwrite").objectStore("fila").put({ chave: "1", valor: { id: 1 } })).toThrow(
      expect.objectContaining({ name: "DataError" }),
    );
    const tx = v1.transaction("cache", "readwrite");
    tx.objectStore("cache").put({ chave: "/metas", valor: { chave: "/metas", dados: [1], em: "2026-01-01T00:00:00.000Z" } });
    await terminar(tx);
    v1.close();

    // Abre pela aplicação: dispara o upgrade para a v3.
    expect((await lerGet<number[]>("/metas"))?.dados).toEqual([1]);
    const item = await enfileirar({ method: "PATCH", path: "/metas/1", body: "{}", ifMatch: "1" });
    expect(item.id).toBe(1);
    expect((await listarFila()).map((i) => i.path)).toEqual(["/metas/1"]);
    expect((await lerGet<number[]>("/metas"))?.dados).toEqual([1]); // cache intacto
  });

  it("preserva registros legíveis da fila v1 e descarta os que não têm chave", async () => {
    const v1 = await abrirV1();
    const tx = v1.transaction("fila", "readwrite");
    const item = { id: 5, method: "DELETE", path: "/metas/5", body: null, ifMatch: "2", criadoEm: "2026-01-01T00:00:00.000Z", status: "pendente" };
    tx.objectStore("fila").put({ id: 5, chave: "5", valor: item });
    tx.objectStore("fila").put({ id: 6, lixo: true });
    await terminar(tx);
    v1.close();

    expect(await listarFila()).toEqual([item]);
    expect((await enfileirar({ method: "POST", path: "/variaveis", body: "{}" })).id).toBe(6);
  });

  it("rejeita com mensagem clara quando outra aba segura o banco antigo aberto", async () => {
    const v1 = await abrirV1(); // aberto e sem onversionchange: bloqueia o upgrade
    await expect(listarFila()).rejects.toThrow(/bloqueado por outra aba/);
    v1.close();
    // Soltou o banco: a próxima chamada migra e funciona.
    expect((await enfileirar({ method: "DELETE", path: "/metas/1" })).id).toBe(1);
  });
});
