// @vitest-environment jsdom
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import type { Lembrete } from "../lembretes";
import Hoje from "./Hoje";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// hojeISO e brl seguem os reais.
vi.mock("../api", async (original) => ({
  ...(await original<Record<string, unknown>>()), api: m.api, getToken: () => "token",
}));
// Só o teste do cabeçalho monta o App inteiro; o resto do chrome fica de fora.
vi.mock("../tema", () => ({ useTema: () => ["dark", () => {}] }));
vi.mock("../components/OfflineBar", () => ({ default: () => null }));
vi.mock("../components/BuscaGlobal", () => ({ default: () => null }));
vi.mock("../components/AddTransacaoModal", () => ({ default: () => null }));

type Vencimento = { tipo: string; nome: string; valor_cents: number | null; vencimento: string; status: string };

const L = (p: Partial<Lembrete> & { id: number; titulo: string }): Lembrete => ({
  nota: null, data: null, hora: null, repeticao: "nenhuma", concluido: false, versao: 1, ...p,
});
const V = (p: Partial<Vencimento> & { nome: string }): Vencimento => ({
  tipo: "fixa", valor_cents: 90000, vencimento: "2026-01-10", status: "pendente", ...p,
});

let lembretes: Lembrete[];
let itens: Vencimento[];
let falta: number;
let falhaLembretes: Error | null;
let falhaVencimentos: Error | null;

function rotear(path: string) {
  if (path === "/lembretes") {
    return falhaLembretes ? Promise.reject(falhaLembretes) : Promise.resolve(lembretes);
  }
  if (path === "/vencimentos?dias=7") {
    return falhaVencimentos
      ? Promise.reject(falhaVencimentos)
      : Promise.resolve({ itens, falta_pagar_mes_cents: falta });
  }
  throw new Error("rota inesperada " + path);
}

const embrulhar = (filho: React.ReactNode) => (
  <MemoryRouter>
    <EstadoProvider>
      <ToastProvider>{filho}</ToastProvider>
    </EstadoProvider>
  </MemoryRouter>
);
const abrir = () => render(embrulhar(<Hoje />));
const atualizar = () => act(async () => { window.dispatchEvent(new Event("fincontrol:atualizar")); });
const bloco = (nome: string) => screen.getByRole("region", { name: nome });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-01-05T12:00:00"));
  lembretes = [L({ id: 1, titulo: "Regar", data: "2026-01-05" })];
  itens = [V({ nome: "Condomínio" })];
  falta = 310000;
  falhaLembretes = null;
  falhaVencimentos = null;
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  m.api.mockReset();
});

describe("Hoje", () => {
  it("mostra os lembretes na ordem", async () => {
    lembretes = [
      L({ id: 1, titulo: "velho", data: "2026-01-02" }),
      L({ id: 2, titulo: "solto no dia", data: "2026-01-05" }),
      L({ id: 3, titulo: "tarde", data: "2026-01-05", hora: "14:00" }),
      L({ id: 4, titulo: "cedo", data: "2026-01-05", hora: "09:00" }),
      L({ id: 5, titulo: "futuro", data: "2026-01-06" }),
    ];
    abrir();
    await screen.findByText("cedo");

    const titulos = within(bloco("Lembretes")).getAllByRole("checkbox").map((c) => c.getAttribute("aria-label"));
    expect(titulos).toEqual(["Concluir cedo", "Concluir tarde", "Concluir solto no dia", "Concluir velho"]);
    expect(screen.getByText(/^atrasado · /)).toBeTruthy();
    expect(screen.queryByText("futuro")).toBeNull();
  });

  it("mostra vencimentos e o total", async () => {
    itens = [V({ nome: "Condomínio" }), V({ tipo: "compromisso", nome: "Dentista", vencimento: "2026-01-12" })];
    abrir();
    const condominio = await screen.findByRole("link", { name: /Condomínio/ });

    expect(condominio.textContent).toContain("10/01");
    expect(condominio.textContent?.replace(/\s/g, " ")).toContain("R$ 900,00");
    expect(condominio.getAttribute("href")).toBe("/fixas");
    expect(screen.getByRole("link", { name: /Dentista/ }).getAttribute("href")).toBe("/compromissos");
    expect(screen.getByText("Falta pagar no mês: R$ 3.100,00")).toBeTruthy();
  });

  it("vencimento passado aparece atrasado mesmo com status pendente do cache", async () => {
    itens = [
      V({ nome: "Ontem", vencimento: "2026-01-04" }),
      V({ nome: "Do dia", vencimento: "2026-01-05" }),
    ];
    abrir();

    const ontem = await screen.findByRole("link", { name: /Ontem/ });
    expect(ontem.textContent).toContain("atrasado · 04/01");
    expect(screen.getByRole("link", { name: /Do dia/ }).textContent).not.toContain("atrasado");
  });

  it("vencimento sem valor", async () => {
    itens = [V({ nome: "Obra", valor_cents: null })];
    falta = 0;
    abrir();
    await screen.findByText("Obra");

    expect(screen.getByText("valor a definir")).toBeTruthy();
    expect(bloco("Vencimentos").textContent?.replace(/\s/g, " ")).not.toContain("R$ 0,00");
    expect(screen.getByRole("link", { name: /Obra/ }).textContent).not.toContain("R$");
  });

  it("falha nos vencimentos não some com os lembretes", async () => {
    falhaVencimentos = new Error("boom");
    const u = userEvent.setup();
    abrir();
    await screen.findByText("Não foi possível carregar os vencimentos.");

    expect(screen.getByText("Regar")).toBeTruthy();
    falhaVencimentos = null;
    await u.click(within(bloco("Vencimentos")).getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Condomínio")).toBeTruthy();
    expect(screen.queryByText("Não foi possível carregar os vencimentos.")).toBeNull();
  });

  it("falha na primeira carga não afirma que não há nada", async () => {
    falhaLembretes = new Error("boom");
    abrir();
    await screen.findByText("Não foi possível carregar os lembretes.");

    expect(screen.queryByText("Nada para hoje.", { exact: false })).toBeNull();
  });

  it("falha depois de carregar mantém o que havia", async () => {
    abrir();
    await screen.findByText("Condomínio");
    await screen.findByText("Regar");

    falhaLembretes = new Error("boom");
    falhaVencimentos = new Error("boom");
    await atualizar();

    expect(await screen.findByText("Não foi possível carregar os vencimentos.")).toBeTruthy();
    expect(screen.getByText("Não foi possível carregar os lembretes.")).toBeTruthy();
    expect(screen.getByText("Condomínio")).toBeTruthy();
    expect(screen.getByText("Regar")).toBeTruthy();
  });

  it("vira o dia", async () => {
    lembretes = [L({ id: 1, titulo: "Pagar guia", data: "2026-01-05" })];
    render(embrulhar(<App />));
    await screen.findByText("Pagar guia");
    expect(screen.getByRole("banner").textContent).toContain("5 DE JANEIRO");
    expect(screen.queryByText(/^atrasado · /)).toBeNull();

    vi.setSystemTime(new Date("2026-01-06T12:00:00"));
    await atualizar();

    expect(await screen.findByText(/^atrasado · 05\/01\/2026/)).toBeTruthy();
    expect(screen.getByRole("banner").textContent).toContain("6 DE JANEIRO");
  });

  it("blocos vazios ocupam uma linha", async () => {
    lembretes = [];
    itens = [];
    falta = 0;
    const u = userEvent.setup();
    abrir();
    await screen.findByText("Nenhuma conta vence nos próximos 7 dias.");

    expect(screen.getByText("Nada para hoje.", { exact: false })).toBeTruthy();
    expect(screen.queryByText(/Falta pagar no mês/)).toBeNull();
    await u.click(screen.getByRole("button", { name: "Criar lembrete" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
  });
});
