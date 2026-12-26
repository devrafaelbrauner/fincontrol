import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { concluirLembrete, estaPendente, separarHoje, type Lembrete } from "./lembretes";
import { _definirArmazemParaTeste, armazemMemoria } from "./offline/banco";
import { guardarGet, lerGet } from "./offline/cache";
import { listarFila } from "./offline/fila";

const L = (p: Partial<Lembrete>): Lembrete => ({ id: 1, titulo: "x", ...p });

describe("lembretes", () => {
  it("separa e ordena os lembretes do dia", () => {
    const r = separarHoje([
      L({ id: 1, data: "2026-01-05", hora: "14:00" }), L({ id: 2, data: "2026-01-05", hora: "09:00" }),
      L({ id: 3, data: "2026-01-05" }), L({ id: 4, data: "2026-01-03" }), L({ id: 5, data: "2026-01-06" }),
      L({ id: 6 }), L({ id: 7, data: "2026-01-05", concluido: true }),
    ], "2026-01-05");
    expect(r.comHora.map((l) => l.id)).toEqual([2, 1]);
    expect(r.semHora.map((l) => l.id)).toEqual([3]);
    expect(r.atrasados.map((l) => l.id)).toEqual([4]);
  });

  it("id negativo é lembrete ainda não salvo", () => {
    expect(estaPendente(L({ id: -2 }))).toBe(true);
    expect(estaPendente(L({ id: 2 }))).toBe(false);
  });
});

describe("lembretes sem internet", () => {
  beforeEach(() => {
    _definirArmazemParaTeste(armazemMemoria());
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("concluir entra na fila com a versão lida e marca o snapshot", async () => {
    await guardarGet("/lembretes", [L({ id: 1, versao: 3 })]);

    await concluirLembrete(L({ id: 1, versao: 3 }), true);

    expect(await listarFila()).toMatchObject([
      { method: "PATCH", path: "/lembretes/1", body: '{"concluido":true}', ifMatch: "3" },
    ]);
    expect((await lerGet<Lembrete[]>("/lembretes"))?.dados[0].concluido).toBe(true);
  });

  it("criar entra na fila e devolve o id temporário", async () => {
    const r = await api<{ id: number }>("/lembretes", { method: "POST", body: '{"titulo":"x"}' });

    expect(r.id).toBeLessThan(0);
    expect(await listarFila()).toHaveLength(1);
  });
});
