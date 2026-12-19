// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import Entradas from "./Entradas";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl/paraCents/ehConflito/hojeISO seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Linha = {
  id: number; versao: number; descricao: string; valor_cents: number; data: string;
  recorrente: number; conta_id: number | null; conta_nome: string | null;
};
type Conta = { id: number; banco: string; nome: string; tipo: string; ativa: boolean };
type Init = { method?: string; body?: string; headers?: Record<string, string> };

const LISTA = "/entradas?de=2026-08-01&ate=2026-08-31";
const salario = (extra: Partial<Linha> = {}): Linha => ({
  id: 1, versao: 3, descricao: "Salário", valor_cents: 500000, data: "2026-08-03",
  recorrente: 0, conta_id: null, conta_nome: null, ...extra,
});

// Estado mutável do "servidor": o GET seguinte à escrita reflete a escrita.
let entradas: Linha[];
let contas: Conta[];
let falhaEscrita: Error | null;

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  if (metodo === "GET" && path === LISTA) {
    return Promise.resolve({ itens: entradas.map((e) => ({ ...e })), total_cents: entradas.reduce((s, e) => s + e.valor_cents, 0) });
  }
  if (metodo === "GET" && path === "/contas-bancarias") return Promise.resolve({ itens: contas });
  const alvo = /^\/entradas\/(\d+)$/.exec(path);
  if (alvo && (metodo === "DELETE" || metodo === "PATCH")) {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    const id = Number(alvo[1]);
    if (metodo === "DELETE") entradas = entradas.filter((e) => e.id !== id);
    else {
      const { conta_id } = JSON.parse(init.body ?? "{}") as { conta_id: number | null };
      entradas = entradas.map((e) => (e.id === id ? { ...e, conta_id, versao: e.versao + 1 } : e));
    }
    return Promise.resolve({});
  }
  throw new Error("rota inesperada " + metodo + " " + path);
}

function abrir() {
  return render(
    <EstadoProvider>
      <ToastProvider>
        <Entradas />
      </ToastProvider>
    </EstadoProvider>,
  );
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  entradas = [salario()];
  contas = [];
  falhaEscrita = null;
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  m.api.mockReset();
});

describe("Entradas", () => {
  it("lista as entradas do mês com o total", async () => {
    abrir();

    expect(await screen.findByText("Salário")).toBeTruthy();
    // brl usa NBSP; o total do mês é partido em dois nós por ValorHero (centavos à parte).
    expect(screen.getByText(/R\$\s*5\.000,00/, { selector: "td" })).toBeTruthy();
    expect(document.querySelector(".hero-valor")?.textContent).toMatch(/^R\$\s*5\.000,00$/);
    expect(m.api).toHaveBeenCalledWith(LISTA);
  });

  it("excluir confirmado manda DELETE com If-Match e a linha some", async () => {
    const confirmar = vi.fn(() => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Excluir" }));

    expect(await screen.findByText("Nenhuma entrada lançada ainda.")).toBeTruthy();
    expect(confirmar).toHaveBeenCalledOnce();
    expect(m.api).toHaveBeenCalledWith("/entradas/1", { method: "DELETE", headers: { "If-Match": "3" } });
    expect(await screen.findByText("Entrada excluída.")).toBeTruthy();
  });
});
