// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import Variaveis from "./Variaveis";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl/paraCents/ehConflito seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Linha = {
  id: number; versao: number; descricao: string; valor_cents: number; data: string;
  forma_pagamento: string | null; anexo_id: number | null; categoria_id: number | null;
  conta_id: number | null; conta_nome: string | null;
  parcelamento_id: number | null; parcela_num: number | null; parcelas_total: number | null;
  parcelamento_versao: number | null; pai_id: number | null; pai_descricao: string | null;
};
type Conta = { id: number; banco: string; nome: string; tipo: string; ativa: boolean };
type Init = { method?: string; body?: string; headers?: Record<string, string> };

const LISTA = "/variaveis?de=2026-08-01&ate=2026-08-31";

// Lançamento simples: versão 4.
const mercado = (extra: Partial<Linha> = {}): Linha => ({
  id: 1, versao: 4, descricao: "Mercado", valor_cents: 12345, data: "2026-08-05",
  forma_pagamento: null, anexo_id: null, categoria_id: null, conta_id: null, conta_nome: null,
  parcelamento_id: null, parcela_num: null, parcelas_total: null, parcelamento_versao: null,
  pai_id: null, pai_descricao: null, ...extra,
});
// Parcela 2/3 de uma compra: versão da PARCELA 4, versão do PARCELAMENTO 9.
const notebook = (extra: Partial<Linha> = {}): Linha => mercado({
  id: 2, versao: 4, descricao: "Notebook", valor_cents: 30000, data: "2026-08-10",
  parcelamento_id: 5, parcela_num: 2, parcelas_total: 3, parcelamento_versao: 9, ...extra,
});

const corrente: Conta = { id: 7, banco: "Nubank", nome: "Corrente", tipo: "corrente", ativa: true };
const CATEGORIAS = [
  { id: 10, nome: "Alimentação", tipo: "variavel" },
  { id: 11, nome: "Lazer", tipo: "variavel" },
  { id: 12, nome: "Salário", tipo: "entrada" },
];

// Estado mutável do "servidor": o GET seguinte à escrita reflete a escrita.
let itens: Linha[];
let contas: Conta[];
let falhaEscrita: Error | null;

const chamadas = (metodo: string, caminho?: string) =>
  m.api.mock.calls.filter(([c, init]) =>
    ((init as Init | undefined)?.method ?? "GET") === metodo && (caminho === undefined || c === caminho));

/** Erro idêntico ao que `api()` lança num 409: Error com `status`. */
const conflito = () => Object.assign(new Error("Registro alterado em outro aparelho."), { status: 409 });

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  if (metodo === "GET" && path === LISTA) {
    return Promise.resolve({ itens: itens.map((i) => ({ ...i })), total_cents: itens.reduce((s, i) => s + i.valor_cents, 0) });
  }
  if (metodo === "GET" && path === "/categorias") return Promise.resolve(CATEGORIAS);
  if (metodo === "GET" && path === "/contas-bancarias") return Promise.resolve({ itens: contas });

  const inteira = /^\/variaveis\/parcelado\/(\d+)$/.exec(path);
  if (inteira && (metodo === "DELETE" || metodo === "PATCH")) {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    const pid = Number(inteira[1]);
    const doGrupo = itens.filter((i) => i.parcelamento_id === pid);
    if (metodo === "DELETE") {
      itens = itens.filter((i) => i.parcelamento_id !== pid);
      return Promise.resolve({ parcelas_removidas: doGrupo.length });
    }
    const { categoria_id } = JSON.parse(init.body ?? "{}") as { categoria_id: number | null };
    itens = itens.map((i) => (i.parcelamento_id === pid ? { ...i, categoria_id } : i));
    return Promise.resolve({});
  }

  const alvo = /^\/variaveis\/(\d+)$/.exec(path);
  if (alvo && (metodo === "DELETE" || metodo === "PATCH")) {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    const id = Number(alvo[1]);
    if (metodo === "DELETE") itens = itens.filter((i) => i.id !== id);
    else {
      const campos = JSON.parse(init.body ?? "{}") as Partial<Linha>;
      itens = itens.map((i) => (i.id === id ? { ...i, ...campos, versao: i.versao + 1 } : i));
    }
    return Promise.resolve({});
  }

  const desdobrar = /^\/variaveis\/(\d+)\/desdobrar$/.exec(path);
  if (desdobrar && metodo === "POST") {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    return Promise.resolve({});
  }
  throw new Error("rota inesperada " + metodo + " " + path);
}

function abrir() {
  return render(
    <EstadoProvider>
      <ToastProvider>
        <Variaveis />
      </ToastProvider>
    </EstadoProvider>,
  );
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  itens = [mercado(), notebook()];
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

describe("Variaveis", () => {
  it("lista os lançamentos do mês com o total", async () => {
    abrir();

    expect(await screen.findByText("Mercado")).toBeTruthy();
    expect(screen.getByText("Notebook")).toBeTruthy();
    // brl usa NBSP; o total é partido em nós por ValorHero, então lê-se o texto do herói.
    expect(screen.getByText(/R\$\s*123,45/, { selector: "td" })).toBeTruthy();
    expect(screen.getByText(/R\$\s*300,00/, { selector: "td" })).toBeTruthy();
    expect(document.querySelector(".hero-valor")?.textContent).toMatch(/^R\$\s*423,45$/);
    expect(m.api).toHaveBeenCalledWith(LISTA);
  });

  it("a busca filtra pela descrição sem nova chamada de rede", async () => {
    abrir();
    await screen.findByText("Mercado");
    expect(chamadas("GET", LISTA)).toHaveLength(1);

    await userEvent.type(screen.getByLabelText("Buscar"), "note");

    expect(screen.queryByText("Mercado")).toBeNull();
    expect(screen.getByText("Notebook")).toBeTruthy();
    expect(chamadas("GET", LISTA)).toHaveLength(1);
  });

  it("excluir lançamento simples pergunta e manda DELETE com If-Match", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Excluir" }));

    expect(await screen.findByText("Lançamento excluído.")).toBeTruthy();
    expect(confirmar).toHaveBeenCalledWith("Excluir este lançamento?");
    expect(m.api).toHaveBeenCalledWith("/variaveis/1", { method: "DELETE", headers: { "If-Match": "4" } });
    await waitFor(() => expect(screen.queryByText("Mercado")).toBeNull());
    expect(screen.getByText("Notebook")).toBeTruthy();
  });

  it("excluir uma parcela pergunta com n/total e só apaga aquela parcela", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Excluir esta parcela" }));

    expect(await screen.findByText("Lançamento excluído.")).toBeTruthy();
    expect(confirmar).toHaveBeenCalledOnce();
    expect(String(confirmar.mock.calls[0]?.[0])).toContain("(2/3)");
    // Versão da PARCELA (4), não a do parcelamento (9).
    expect(m.api).toHaveBeenCalledWith("/variaveis/2", { method: "DELETE", headers: { "If-Match": "4" } });
    expect(chamadas("DELETE", "/variaveis/parcelado/5")).toHaveLength(0);
  });

  it("excluir a compra parcelada inteira apaga o parcelamento com a versão do parcelamento", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Excluir a compra parcelada inteira" }));

    expect(await screen.findByText("Compra parcelada excluída (1 parcelas).")).toBeTruthy();
    const pergunta = String(confirmar.mock.calls[0]?.[0]);
    expect(pergunta).toContain("INTEIRA");
    expect(pergunta).toContain("3 parcelas");
    expect(m.api).toHaveBeenCalledWith("/variaveis/parcelado/5", { method: "DELETE", headers: { "If-Match": "9" } });
    expect(chamadas("DELETE", "/variaveis/2")).toHaveLength(0);
  });

  it("confirmação recusada nas duas exclusões não chama a rede", async () => {
    vi.stubGlobal("confirm", vi.fn(() => false));
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Excluir" }));
    await userEvent.click(screen.getByRole("button", { name: "Excluir esta parcela" }));
    await userEvent.click(screen.getByRole("button", { name: "Excluir a compra parcelada inteira" }));

    expect(chamadas("DELETE")).toHaveLength(0);
    expect(screen.getByText("Mercado")).toBeTruthy();
    expect(screen.getByText("Notebook")).toBeTruthy();
  });

  it("conflito (409) ao excluir avisa sem estilo de erro e recarrega a lista", async () => {
    vi.stubGlobal("confirm", vi.fn(() => true));
    falhaEscrita = conflito();
    abrir();
    await screen.findByText("Mercado");
    expect(chamadas("GET", LISTA)).toHaveLength(1);

    await userEvent.click(screen.getByRole("button", { name: "Excluir" }));

    const aviso = await screen.findByText("Registro alterado em outro aparelho.");
    expect(aviso.closest("[role=status]")?.classList.contains("erro")).toBe(false);
    await waitFor(() => expect(chamadas("GET", LISTA)).toHaveLength(2));
    expect(screen.getByText("Mercado")).toBeTruthy();
  });

  it("erro comum ao excluir mostra toast de erro e não recarrega a lista", async () => {
    vi.stubGlobal("confirm", vi.fn(() => true));
    falhaEscrita = new Error("falha");
    abrir();
    await screen.findByText("Mercado");

    await userEvent.click(screen.getByRole("button", { name: "Excluir" }));

    const aviso = await screen.findByText("falha");
    expect(aviso.closest("[role=status]")?.classList.contains("erro")).toBe(true);
    expect(chamadas("GET", LISTA)).toHaveLength(1);
    expect(screen.getByText("Mercado")).toBeTruthy();
  });

  it("trocar a categoria de um lançamento simples manda PATCH com categoria_id e If-Match", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();
    await screen.findAllByRole("option", { name: "Lazer" });

    await userEvent.selectOptions(screen.getByLabelText("Categoria de Mercado"), "10");

    expect(m.api).toHaveBeenCalledWith("/variaveis/1", {
      method: "PATCH", body: JSON.stringify({ categoria_id: 10 }), headers: { "If-Match": "4" },
    });
    expect(confirmar).not.toHaveBeenCalled();
  });

  it("só categorias do tipo variável aparecem no seletor", async () => {
    abrir();
    await screen.findAllByRole("option", { name: "Lazer" });

    expect(screen.queryByRole("option", { name: "Salário" })).toBeNull();
  });

  it("trocar a categoria de uma parcela com confirm verdadeiro vale para todas", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    abrir();
    await screen.findAllByRole("option", { name: "Lazer" });

    await userEvent.selectOptions(screen.getByLabelText("Categoria de Notebook"), "11");

    // Versão do PARCELAMENTO (9), não a da parcela (4).
    expect(m.api).toHaveBeenCalledWith("/variaveis/parcelado/5", {
      method: "PATCH", body: JSON.stringify({ categoria_id: 11 }), headers: { "If-Match": "9" },
    });
    expect(chamadas("PATCH", "/variaveis/2")).toHaveLength(0);
  });

  it("trocar a categoria de uma parcela com confirm falso vale só para ela", async () => {
    const confirmar = vi.fn((_texto: string) => false);
    vi.stubGlobal("confirm", confirmar);
    abrir();
    await screen.findAllByRole("option", { name: "Lazer" });

    await userEvent.selectOptions(screen.getByLabelText("Categoria de Notebook"), "11");

    expect(String(confirmar.mock.calls[0]?.[0])).toContain("(2/3)");
    expect(m.api).toHaveBeenCalledWith("/variaveis/2", {
      method: "PATCH", body: JSON.stringify({ categoria_id: 11 }), headers: { "If-Match": "4" },
    });
    expect(chamadas("PATCH", "/variaveis/parcelado/5")).toHaveLength(0);
  });

  it("trocar a conta manda PATCH só da linha, sem pergunta de grupo", async () => {
    const confirmar = vi.fn((_texto: string) => true);
    vi.stubGlobal("confirm", confirmar);
    contas = [corrente];
    abrir();
    await screen.findAllByRole("option", { name: "Corrente · Nubank" });

    await userEvent.selectOptions(screen.getByLabelText("Conta de Notebook"), "7");

    expect(m.api).toHaveBeenCalledWith("/variaveis/2", {
      method: "PATCH", body: JSON.stringify({ conta_id: 7 }), headers: { "If-Match": "4" },
    });
    expect(chamadas("PATCH", "/variaveis/parcelado/5")).toHaveLength(0);
    expect(confirmar).not.toHaveBeenCalled();
  });

  it("desvincular a conta manda conta_id null explícito", async () => {
    contas = [corrente];
    itens = [mercado({ conta_id: 7, conta_nome: "Corrente" })];
    abrir();
    const seletor = await screen.findByLabelText("Conta de Mercado");
    await screen.findAllByRole("option", { name: "Corrente · Nubank" });

    await userEvent.selectOptions(seletor, "— sem conta —");

    expect(m.api).toHaveBeenCalledWith("/variaveis/1", {
      method: "PATCH", body: JSON.stringify({ conta_id: null }), headers: { "If-Match": "4" },
    });
  });

  it("PATCH com conflito (409) avisa e recarrega a lista", async () => {
    vi.stubGlobal("confirm", vi.fn(() => true));
    falhaEscrita = conflito();
    abrir();
    await screen.findAllByRole("option", { name: "Lazer" });
    expect(chamadas("GET", LISTA)).toHaveLength(1);

    await userEvent.selectOptions(screen.getByLabelText("Categoria de Mercado"), "10");

    const aviso = await screen.findByText("Registro alterado em outro aparelho.");
    expect(aviso.closest("[role=status]")?.classList.contains("erro")).toBe(false);
    await waitFor(() => expect(chamadas("GET", LISTA).length).toBeGreaterThan(1));
    // A lista recarregada traz a categoria do servidor (a escrita falhou).
    expect((screen.getByLabelText("Categoria de Mercado") as HTMLSelectElement).value).toBe("");
  });

  it("desdobrar: o botão de salvar só habilita quando a soma das parcelas fecha com o valor original", async () => {
    itens = [mercado({ valor_cents: 10000 })];
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Desdobrar em parcelas" }));
    const primeira = await screen.findByLabelText("Valor da parcela 1");
    const segunda = screen.getByLabelText("Valor da parcela 2");
    const salvar = () => screen.getByRole("button", { name: "Desdobrar em 2 parcelas" }) as HTMLButtonElement;
    // Abre com duas metades iguais: a soma já fecha.
    expect(salvar().disabled).toBe(false);

    // 40,00 + 50,00 = 90,00 ≠ 100,00
    await userEvent.clear(primeira);
    await userEvent.type(primeira, "40,00");
    expect(salvar().disabled).toBe(true);
    expect(chamadas("POST")).toHaveLength(0);

    // 60,00 + 40,00 = 100,00
    await userEvent.clear(primeira);
    await userEvent.type(primeira, "60,00");
    await userEvent.clear(segunda);
    await userEvent.type(segunda, "40,00");
    expect(salvar().disabled).toBe(false);

    await userEvent.click(salvar());

    expect(await screen.findByText("Desdobrado em 2 parcelas.")).toBeTruthy();
    expect(m.api).toHaveBeenCalledWith("/variaveis/1/desdobrar", {
      method: "POST",
      body: JSON.stringify({
        parcelas: [
          { valor_cents: 6000, categoria_id: null, descricao: null },
          { valor_cents: 4000, categoria_id: null, descricao: null },
        ],
      }),
      headers: { "If-Match": "4" },
    });
  });

  it("desdobrar: uma linha ilegível mantém o botão de salvar desabilitado", async () => {
    itens = [mercado({ valor_cents: 10000 })];
    abrir();

    await userEvent.click(await screen.findByRole("button", { name: "Desdobrar em parcelas" }));
    await userEvent.clear(await screen.findByLabelText("Valor da parcela 2"));

    expect((screen.getByRole("button", { name: "Desdobrar em 2 parcelas" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
