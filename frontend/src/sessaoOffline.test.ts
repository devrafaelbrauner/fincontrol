// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, logout } from "./api";
import { _definirArmazemParaTeste, armazemMemoria, type Armazem } from "./offline/banco";
import { chavesCache, guardarGet } from "./offline/cache";
import { enfileirar, listarFila, marcarConflito } from "./offline/fila";
import { getToken, guardarToken, limparSessao } from "./sessao";

/** O cache de GETs e a fila de escritas moram no IndexedDB, que sobrevive ao
 *  fim da sessão. Quem entra depois (outra conta, outro servidor) não pode ver
 *  os dados de quem saiu nem reenviar as edições pendentes dele. */

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

async function semearOffline() {
  await guardarGet("/dashboard", { saldo: 123 });
  await enfileirar({ method: "POST", path: "/variaveis", body: JSON.stringify({ nome: "Mercado" }) });
  const conflito = await enfileirar({ method: "PATCH", path: "/variaveis/7", body: "{}", ifMatch: "1" });
  await marcarConflito(conflito.id, "versão antiga");
}

let local: { href: string };

beforeEach(async () => {
  _definirArmazemParaTeste(armazemMemoria());
  local = { href: "/painel" };
  vi.stubGlobal("location", local);
  // Node recente expõe um `localStorage` global sem arquivo (inutilizável) por cima do jsdom.
  const mapa = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => mapa.get(k) ?? null,
    setItem: (k: string, v: string) => { mapa.set(k, v); },
    removeItem: (k: string) => { mapa.delete(k); },
  });
  await guardarToken("access-velho");
});

afterEach(async () => {
  vi.useRealTimers();
  await guardarToken(null);
  vi.unstubAllGlobals();
  _definirArmazemParaTeste(null);
});

describe("fim de sessão apaga os dados offline", () => {
  it.each([
    ["logout normal", false, "/api/auth/logout"],
    ["logout de todas as sessões", true, "/api/auth/logout?todos=1"],
  ])("%s apaga cache e fila (inclusive conflitos) e vai ao login", async (_nome, todos, url) => {
    await semearOffline();
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await logout(todos);

    expect(fetchMock.mock.calls[0][0]).toBe(url);
    expect(await chavesCache()).toEqual([]);
    expect(await listarFila()).toEqual([]);
    expect(getToken()).toBeNull();
    expect(local.href).toBe("/login");
  });

  it("logout apaga os dados mesmo com o servidor fora do ar", async () => {
    await semearOffline();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await logout();

    expect(await chavesCache()).toEqual([]);
    expect(await listarFila()).toEqual([]);
  });

  it("sessão vencida (refresh recusado) leva ao login, apaga token e cache e PRESERVA a fila", async () => {
    await semearOffline();
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url === "/api/auth/refresh" ? json({ detail: "Sessão expirada" }, 401) : json({ detail: "Não autenticado" }, 401)));

    await expect(api("/dashboard")).rejects.toThrow("Não autenticado");

    expect(local.href).toBe("/login");
    expect(getToken()).toBeNull();
    expect(await chavesCache()).toEqual([]);
    // Não foi o dono quem encerrou a sessão: as edições offline (inclusive o
    // conflito) esperam o novo login para serem reenviadas.
    expect(await listarFila()).toHaveLength(2);
  });

  it("refresh bem-sucedido NÃO apaga a fila: a sessão continua", async () => {
    await semearOffline();
    let dashboard = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/auth/refresh") return json({ token: "access-novo" });
      return dashboard++ === 0 ? json({ detail: "expirado" }, 401) : json({ saldo: 456 });
    }));

    expect(await api("/dashboard")).toEqual({ saldo: 456 });

    expect(getToken()).toBe("access-novo");
    expect(local.href).toBe("/painel");
    expect(await listarFila()).toHaveLength(2);
    expect(await chavesCache()).toEqual(["/dashboard"]);
  });
});

describe("limparSessao com a biometria cancelada (preservarFila)", () => {
  it("apaga tokens e cache, mas mantém as escritas offline do dono", async () => {
    await semearOffline();

    await limparSessao({ preservarFila: true });

    expect(getToken()).toBeNull();
    expect(await chavesCache()).toEqual([]);
    expect(await listarFila()).toHaveLength(2);
  });
});

describe("IndexedDB travado não prende o logout", () => {
  /** Abertura bloqueada: `limpar` nunca resolve nem rejeita. */
  const armazemTravado = (): Armazem => ({ ...armazemMemoria(), limpar: () => new Promise<void>(() => {}) });

  it("o redirecionamento ao login acontece e o aviso sai no console", async () => {
    _definirArmazemParaTeste(armazemTravado());
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ ok: true })));
    const aviso = vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.useFakeTimers();

    const saida = logout();
    await vi.advanceTimersByTimeAsync(1999);
    expect(local.href).toBe("/painel");
    await vi.advanceTimersByTimeAsync(1);
    await saida;

    expect(local.href).toBe("/login");
    expect(getToken()).toBeNull();
    expect(aviso).toHaveBeenCalled();
    aviso.mockRestore();
  });
});
