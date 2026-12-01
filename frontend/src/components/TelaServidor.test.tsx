// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { chavesCache, guardarGet } from "../offline/cache";
import { enfileirar, listarFila } from "../offline/fila";
import { definirServidor } from "../servidor";
import TelaServidor from "./TelaServidor";

vi.mock("../servidor", () => ({ definirServidor: vi.fn(async () => {}) }));

let local: { href: string; reload: () => void };

beforeEach(() => {
  _definirArmazemParaTeste(armazemMemoria());
  local = { href: "/", reload: vi.fn() };
  vi.stubGlobal("location", local);
  // Node recente expõe um `localStorage` global sem arquivo (inutilizável) por cima do jsdom.
  const mapa = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => mapa.get(k) ?? null,
    setItem: (k: string, v: string) => { mapa.set(k, v); },
    removeItem: (k: string) => { mapa.delete(k); },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.mocked(definirServidor).mockClear();
  _definirArmazemParaTeste(null);
});

describe("TelaServidor", () => {
  it("trocar de servidor apaga o cache e a fila do servidor anterior", async () => {
    await guardarGet("/dashboard", { saldo: 123 });
    await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });

    render(<TelaServidor />);
    fireEvent.change(screen.getByLabelText("URL do servidor"), { target: { value: "https://novo.exemplo.com/" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }));

    await waitFor(() => expect(local.reload).toHaveBeenCalled());
    expect(definirServidor).toHaveBeenCalledWith("https://novo.exemplo.com");
    expect(await chavesCache()).toEqual([]);
    expect(await listarFila()).toEqual([]);
  });
});
