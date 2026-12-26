import { beforeEach, describe, expect, it, vi } from "vitest";
import { _definirArmazemParaTeste, armazemMemoria } from "./banco";
import { guardarGet, lerGet, limparCache } from "./cache";
import {
  aProcessar, conflitos, enfileirar, limparFila, listarFila, marcarConflito, pendentes, reativarSemIfMatch,
  removerItem,
} from "./fila";
import { estadoOffline } from "./estadoOffline";
import { drenarFila, esperaDoRetryAfter, type RespostaFila } from "./sincronizador";
import { aplicarEmSnapshot, aplicarOtimista, localizarRecurso } from "./otimista";

beforeEach(() => {
  _definirArmazemParaTeste(armazemMemoria());
});

describe("fila de escritas", () => {
  it("numera em ordem de criação e separa pendentes de conflitos", async () => {
    const a = await enfileirar({ method: "PATCH", path: "/variaveis/1", body: "{}", ifMatch: "1" });
    const b = await enfileirar({ method: "DELETE", path: "/metas/2", ifMatch: "3" });
    expect([a.id, b.id]).toEqual([1, 2]);
    expect((await pendentes()).map((i) => i.id)).toEqual([1, 2]);

    await marcarConflito(a.id, "editado em outro aparelho");
    expect((await pendentes()).map((i) => i.id)).toEqual([2]);
    expect((await conflitos())[0]).toMatchObject({ id: 1, status: "conflito", erro: "editado em outro aparelho" });
  });

  it("manter minha edição reaplica sem If-Match como pendente", async () => {
    const item = await enfileirar({ method: "PATCH", path: "/variaveis/1", ifMatch: "7" });
    await marcarConflito(item.id, "409");
    await reativarSemIfMatch(item.id);

    const [depois] = await listarFila();
    expect(depois.status).toBe("pendente");
    expect(depois.ifMatch).toBeNull();
  });
});

describe("fila: id atômico (BUG-01)", () => {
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

  it("limparFila não reinicia o gerador de ids", async () => {
    await enfileirar({ method: "PATCH", path: "/variaveis/1" });
    await enfileirar({ method: "PATCH", path: "/variaveis/2" });
    await limparFila();
    const c = await enfileirar({ method: "PATCH", path: "/variaveis/3" });
    expect(c.id).toBeGreaterThan(2);
  });
});

describe("cache de GET", () => {
  it("guarda e devolve o corpo com o instante", async () => {
    await guardarGet("/variaveis", { itens: [1, 2] }, new Date("2026-09-12T10:00:00Z"));
    const r = await lerGet<{ itens: number[] }>("/variaveis");
    expect(r?.dados).toEqual({ itens: [1, 2] });
    expect(r?.em).toBe("2026-09-12T10:00:00.000Z");
  });

  it("limparCache apaga tudo", async () => {
    await guardarGet("/x", 1);
    await limparCache();
    expect(await lerGet("/x")).toBeNull();
  });
});

describe("replay da fila", () => {
  it("sucesso remove o item e invalida o cache", async () => {
    await guardarGet("/variaveis", { velho: true });
    await enfileirar({ method: "PATCH", path: "/variaveis/1", ifMatch: "1" });

    const executor = vi.fn(async (): Promise<RespostaFila> => ({ status: 200 }));
    const r = await drenarFila(executor);

    expect(r).toMatchObject({ aplicados: 1, conflitos: 0, parouPorRede: false });
    expect(await listarFila()).toHaveLength(0);
    expect(await lerGet("/variaveis")).toBeNull();
  });

  it("404 em DELETE descarta o item — o recurso já não existe", async () => {
    await enfileirar({ method: "DELETE", path: "/variaveis/9", ifMatch: "1" });
    await enfileirar({ method: "PATCH", path: "/variaveis/2", ifMatch: "1" });

    const executor = vi.fn(async (item) =>
      item.method === "DELETE" ? { status: 404, detail: "não encontrado" } : { status: 200 });

    const r = await drenarFila(executor);
    expect(r).toMatchObject({ aplicados: 2, conflitos: 0, erros: 0 });
    expect(await listarFila()).toHaveLength(0);
  });

  it("422 vira erro permanente e NÃO é tratado como conflito", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const executor = vi.fn(async (): Promise<RespostaFila> => ({ status: 422, detail: "inválido" }));
    const r = await drenarFila(executor);
    expect(r).toMatchObject({ aplicados: 0, conflitos: 0, erros: 1 });
    expect(await conflitos()).toHaveLength(0);
    const fila = await listarFila();
    expect(fila).toHaveLength(1);
    expect(fila[0].status).toBe("permanente");
    expect(await aProcessar()).toHaveLength(0);
  });

  it("409 vira conflito e NÃO derruba os próximos itens", async () => {
    await enfileirar({ method: "PATCH", path: "/variaveis/1", ifMatch: "1" });
    await enfileirar({ method: "PATCH", path: "/variaveis/2", ifMatch: "1" });

    const executor = vi.fn(async (item) =>
      item.path.endsWith("/1") ? { status: 409, detail: "conflito" } : { status: 200 });

    const r = await drenarFila(executor);
    expect(r).toMatchObject({ aplicados: 1, conflitos: 1 });
    expect(await conflitos()).toHaveLength(1);
    expect(await pendentes()).toHaveLength(0);
  });

  it("falha de rede para o replay inteiro, sem marcar conflito", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const executor = vi.fn(async () => { throw new TypeError("Failed to fetch"); });
    const r = await drenarFila(executor);

    expect(r.parouPorRede).toBe(true);
    expect(await pendentes()).toHaveLength(1);
    expect(await conflitos()).toHaveLength(0);
  });

  it("5xx vira erro retentável — e não some da próxima rodada", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const caiu = vi.fn(async (): Promise<RespostaFila> => ({ status: 503, detail: "indisponível" }));
    const r1 = await drenarFila(caiu);
    expect(r1.erros).toBe(1);
    expect(await conflitos()).toHaveLength(0);
    expect(await aProcessar()).toHaveLength(1); // continua elegível ao retry

    const voltou = vi.fn(async (): Promise<RespostaFila> => ({ status: 200 }));
    const r2 = await drenarFila(voltou);
    expect(r2.aplicados).toBe(1);
    expect(await listarFila()).toHaveLength(0);
  });

  it("401 renova a sessão UMA vez e repete o item", async () => {
    await enfileirar({ method: "DELETE", path: "/metas/9", ifMatch: "2" });
    let chamadas = 0;
    const executor = vi.fn(async (): Promise<RespostaFila> => {
      chamadas += 1;
      return chamadas === 1 ? { status: 401 } : { status: 200 };
    });
    const renovar = vi.fn(async () => true);

    const r = await drenarFila(executor, renovar);
    expect(renovar).toHaveBeenCalledTimes(1);
    expect(r.aplicados).toBe(1);
    expect(await listarFila()).toHaveLength(0);
  });

  it("401 sem renovação para e sinaliza login, mantendo a fila intacta", async () => {
    await enfileirar({ method: "DELETE", path: "/metas/9", ifMatch: "2" });
    const executor = vi.fn(async (): Promise<RespostaFila> => ({ status: 401 }));
    const r = await drenarFila(executor, async () => false);

    expect(r.precisaLogin).toBe(true);
    expect(await pendentes()).toHaveLength(1);
  });
});

describe("replay: 429 e Retry-After (BUG-02)", () => {
  const limitado = (retryAfter?: string | null) =>
    vi.fn(async (): Promise<RespostaFila> => ({ status: 429, retryAfter }));

  it("429 vira erro retentável, para o drain e devolve a espera", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const r = await drenarFila(limitado("30"));

    expect(r).toEqual({
      aplicados: 0, conflitos: 0, erros: 1, parouPorRede: false, precisaLogin: false, retryAfterMs: 30_000,
    });
    const [item] = await listarFila();
    expect(item.status).toBe("erro");
    expect(await aProcessar()).toHaveLength(1);
  });

  it("429 no primeiro de três itens: os outros dois nem são enviados", async () => {
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    await enfileirar({ method: "POST", path: "/variaveis/2", body: "{}" });
    await enfileirar({ method: "POST", path: "/variaveis/3", body: "{}" });
    const executor = limitado("5");

    await drenarFila(executor);

    expect(executor).toHaveBeenCalledTimes(1);
    expect((await listarFila()).map((i) => i.status)).toEqual(["erro", "pendente", "pendente"]);
  });

  it("429 depois de um item aplicado: o aplicado sai, o cache é limpo e a espera é informada", async () => {
    await guardarGet("/variaveis", { velho: true });
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    await enfileirar({ method: "POST", path: "/variaveis/2", body: "{}" });
    const executor = vi.fn(async (item): Promise<RespostaFila> =>
      item.path.endsWith("/1") ? { status: 200 } : { status: 429, retryAfter: "12" });

    const r = await drenarFila(executor);

    expect(r).toMatchObject({ aplicados: 1, erros: 1, retryAfterMs: 12_000 });
    const fila = await listarFila();
    expect(fila).toHaveLength(1);
    expect(fila[0]).toMatchObject({ path: "/variaveis/2", status: "erro" });
    expect(await lerGet("/variaveis")).toBeNull();
  });

  it("429 sem Retry-After espera o padrão de 60 s", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const r = await drenarFila(limitado(undefined));
    expect(r.retryAfterMs).toBe(60_000);
  });

  it("429 não é falha de rede: o aparelho segue online", async () => {
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
    const r = await drenarFila(limitado("30"));
    expect(r.parouPorRede).toBe(false);
    expect(estadoOffline().offline).toBe(false);
  });

  it.each([
    ["segundos inteiros", "30", 0, 30_000],
    ["data HTTP", new Date(45_000).toUTCString(), 0, 45_000],
    ["ausente (null)", null, 0, 60_000],
    ["inválido", "abc", 0, 60_000],
    ["vazio", "", 0, 60_000],
    ["zero sobe ao piso de 1 s", "0", 0, 1_000],
    ["gigante cai no teto de 5 min", "86400", 0, 300_000],
    ["data HTTP já passada vai ao piso", new Date(0).toUTCString(), 10_000, 1_000],
  ])("esperaDoRetryAfter: %s", (_nome, valor, agora, esperado) => {
    expect(esperaDoRetryAfter(valor, agora)).toBe(esperado);
  });
});

describe("update otimista", () => {
  const item = (method: string, path: string) =>
    ({ id: 7, method, path, body: null, ifMatch: null, criadoEm: "", status: "pendente" } as const);

  it("localiza o recurso, o id e o caso de grupo (parcelado)", () => {
    expect(localizarRecurso("/variaveis/12")).toMatchObject({ id: 12, ehGrupo: false });
    expect(localizarRecurso("/variaveis/parcelado/3")).toMatchObject({ ehGrupo: true });
    expect(localizarRecurso("/contas-bancarias/5")).toBeNull(); // forma desconhecida: não adivinha
    expect(localizarRecurso("/categorias")).toMatchObject({ id: null });
  });

  it("PATCH funde os campos na linha do snapshot", () => {
    const dados = { itens: [{ id: 1, descricao: "A", categoria_id: null }, { id: 2, descricao: "B" }] };
    const alvo = localizarRecurso("/variaveis/1")!;
    const novo = aplicarEmSnapshot(dados, item("PATCH", "/variaveis/1"), alvo, { categoria_id: 9 }, "/variaveis") as typeof dados;
    expect(novo.itens[0]).toMatchObject({ id: 1, descricao: "A", categoria_id: 9 });
    expect(novo.itens[1]).toEqual(dados.itens[1]);
  });

  it("DELETE remove a linha do snapshot", () => {
    const dados = { itens: [{ id: 1 }, { id: 2 }] };
    const alvo = localizarRecurso("/variaveis/1")!;
    const novo = aplicarEmSnapshot(dados, item("DELETE", "/variaveis/1"), alvo, null, "/variaveis") as typeof dados;
    expect(novo.itens).toEqual([{ id: 2 }]);
  });

  it("POST apara uma linha temporária (id negativo) só no mês certo", () => {
    const dados = { itens: [{ id: 1 }] };
    const alvo = localizarRecurso("/variaveis")!;
    const corpo = { descricao: "Nova", data: "2026-03-10" };

    const dentro = aplicarEmSnapshot(dados, item("POST", "/variaveis"), alvo, corpo, "/variaveis?de=2026-03-01&ate=2026-03-31") as typeof dados;
    expect(dentro.itens[0]).toMatchObject({ descricao: "Nova", __pendente: true });
    expect(dentro.itens[0].id).toBeLessThan(0);

    const fora = aplicarEmSnapshot(dados, item("POST", "/variaveis"), alvo, corpo, "/variaveis?de=2026-04-01&ate=2026-04-30");
    expect(fora).toBe(dados); // não aparece no mês errado
  });

  it("operação de grupo (parcelado) não altera o snapshot", () => {
    const dados = { itens: [{ id: 1 }] };
    const alvo = localizarRecurso("/variaveis/parcelado/3")!;
    const novo = aplicarEmSnapshot(dados, item("PATCH", "/variaveis/parcelado/3"), alvo, { categoria_id: 4 }, "/variaveis");
    expect(novo).toBe(dados);
  });

  it("aplicarOtimista grava o snapshot alterado no cache", async () => {
    await guardarGet("/variaveis?de=2026-03-01&ate=2026-03-31", { itens: [{ id: 1, descricao: "A" }] });
    const item = await enfileirar({ method: "PATCH", path: "/variaveis/1", body: JSON.stringify({ descricao: "Editada" }), ifMatch: "1" });

    await aplicarOtimista(item);

    const r = await lerGet<{ itens: { descricao: string }[] }>("/variaveis?de=2026-03-01&ate=2026-03-31");
    expect(r?.dados.itens[0].descricao).toBe("Editada");
  });

  it("lembretes: localiza o recurso e o POST entra no snapshot com id negativo", async () => {
    expect(localizarRecurso("/lembretes/3")).toMatchObject({ id: 3, ehGrupo: false });
    await guardarGet("/lembretes", [{ id: 1, titulo: "A" }]);
    const item = await enfileirar({ method: "POST", path: "/lembretes", body: JSON.stringify({ titulo: "Nova" }) });

    await aplicarOtimista(item);

    const r = await lerGet<{ id: number; titulo: string }[]>("/lembretes");
    expect(r?.dados[0]).toMatchObject({ id: -item.id, titulo: "Nova" });
    expect(r?.dados).toHaveLength(2);
  });
});
