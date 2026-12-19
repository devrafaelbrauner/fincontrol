// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import ContasFixas from "./ContasFixas";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl/paraCents/ehConflito seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Lancamento = {
  id: number; versao: number; conta_fixa_id: number; conta_versao: number; nome: string;
  valor_cents: number; dia_vencimento: number; vencimento: string;
  status: "pago" | "pendente" | "atrasado"; anexo_id: number | null;
};
type Init = { method?: string; body?: string; headers?: Record<string, string> };

const LISTA = "/contas-fixas/lancamentos/2026-08";

// `versao` (do lançamento) e `conta_versao` (da conta fixa) são DIFERENTES de
// propósito: pagar usa a primeira; editar e excluir exigem a segunda.
const internet = (): Lancamento => ({
  id: 1, versao: 2, conta_fixa_id: 11, conta_versao: 8, nome: "Internet", valor_cents: 10000,
  dia_vencimento: 10, vencimento: "2026-08-10", status: "pago", anexo_id: null,
});
const aluguel = (): Lancamento => ({
  id: 2, versao: 3, conta_fixa_id: 22, conta_versao: 9, nome: "Aluguel", valor_cents: 20000,
  dia_vencimento: 25, vencimento: "2026-08-25", status: "pendente", anexo_id: null,
});
const luz = (): Lancamento => ({
  id: 3, versao: 4, conta_fixa_id: 33, conta_versao: 10, nome: "Luz", valor_cents: 5000,
  dia_vencimento: 5, vencimento: "2026-08-05", status: "atrasado", anexo_id: null,
});

// Estado mutável do "servidor": o GET seguinte à escrita reflete a escrita.
let lista: Lancamento[];
let falhaEscrita: Error | null;

const chamadas = (metodo: string, caminho?: string) =>
  m.api.mock.calls.filter(([c, init]) =>
    ((init as Init | undefined)?.method ?? "GET") === metodo && (caminho === undefined || c === caminho));

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  if (metodo === "GET" && path === LISTA) return Promise.resolve(lista.map((l) => ({ ...l })));

  const pagamento = /^\/contas-fixas\/lancamentos\/(\d+)\/(pagar|desfazer-pagamento)$/.exec(path);
  if (pagamento && metodo === "POST") {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    const status = pagamento[2] === "pagar" ? "pago" : "pendente";
    lista = lista.map((l) => (l.id === Number(pagamento[1]) ? { ...l, status, versao: l.versao + 1 } : l));
    return Promise.resolve({});
  }

  const conta = /^\/contas-fixas\/(\d+)$/.exec(path);
  if (conta && (metodo === "PATCH" || metodo === "DELETE")) {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    const id = Number(conta[1]);
    if (metodo === "DELETE") lista = lista.filter((l) => l.conta_fixa_id !== id);
    else {
      const c = JSON.parse(init.body ?? "{}") as { nome: string; dia_vencimento: number; valor_estimado_cents: number };
      lista = lista.map((l) => (l.conta_fixa_id === id
        ? { ...l, nome: c.nome, dia_vencimento: c.dia_vencimento, valor_cents: c.valor_estimado_cents, conta_versao: l.conta_versao + 1 }
        : l));
    }
    return Promise.resolve({});
  }
  throw new Error("rota inesperada " + metodo + " " + path);
}

function abrir() {
  return render(
    <EstadoProvider>
      <ToastProvider>
        <ContasFixas />
      </ToastProvider>
    </EstadoProvider>,
  );
}

/** Valor mostrado no indicador de rótulo `rotulo` da faixa de KPIs. */
function kpi(rotulo: string): string {
  const caixa = screen.getByText(rotulo, { selector: ".eyebrow" }).closest(".kpi");
  return caixa?.querySelector(".kpi-valor")?.textContent ?? "";
}

const linha = (nome: string) => within(screen.getByText(nome).closest("tr") as HTMLElement);

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  lista = [internet(), aluguel(), luz()];
  falhaEscrita = null;
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  m.api.mockReset();
});

describe("ContasFixas", () => {
  it("lista as contas fixas com os quatro indicadores", async () => {
    abrir();

    expect(await screen.findByText("Internet")).toBeTruthy();
    expect(screen.getByText("Aluguel")).toBeTruthy();
    expect(screen.getByText("Luz")).toBeTruthy();
    expect(m.api).toHaveBeenCalledWith(LISTA);
    // Contas à mão: total 100+200+50 = 350; pago 100; em aberto 350-100 = 250
    // (o atrasado conta como em aberto); atrasado 50.
    expect(kpi("Total do mês")).toMatch(/^R\$\s*350,00$/);
    expect(kpi("Pago")).toMatch(/^R\$\s*100,00$/);
    expect(kpi("Em aberto")).toMatch(/^R\$\s*250,00$/);
    expect(kpi("Atrasado")).toMatch(/^R\$\s*50,00$/);
  });

  it("sem contas mostra o aviso e nenhum indicador", async () => {
    lista = [];
    abrir();

    expect(await screen.findByText(/Nenhuma conta fixa\./)).toBeTruthy();
    expect(screen.queryByText("Total do mês")).toBeNull();
    expect(screen.queryByText("Em aberto")).toBeNull();
  });

  it("pagar manda POST com If-Match da versão do lançamento e recarrega", async () => {
    abrir();
    await screen.findByText("Aluguel");
    expect(chamadas("GET", LISTA)).toHaveLength(1);

    await userEvent.click(linha("Aluguel").getByRole("button", { name: "Pagar" }));

    expect(await screen.findByText("Marcada como paga.")).toBeTruthy();
    expect(m.api).toHaveBeenCalledWith(
      "/contas-fixas/lancamentos/2/pagar",
      { method: "POST", body: "{}", headers: { "If-Match": "3" } },
    );
    await waitFor(() => expect(chamadas("GET", LISTA)).toHaveLength(2));
    // A lista recarregada reflete o pagamento: Pago = 100 + 200.
    await waitFor(() => expect(kpi("Pago")).toMatch(/^R\$\s*300,00$/));
  });

  it("desfazer manda desfazer-pagamento", async () => {
    abrir();
    await screen.findByText("Internet");

    await userEvent.click(linha("Internet").getByRole("button", { name: "Desfazer" }));

    expect(await screen.findByText("Pagamento desfeito.")).toBeTruthy();
    expect(m.api).toHaveBeenCalledWith(
      "/contas-fixas/lancamentos/1/desfazer-pagamento",
      { method: "POST", body: "{}", headers: { "If-Match": "2" } },
    );
  });
});
