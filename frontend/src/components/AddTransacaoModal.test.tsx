// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EstadoProvider } from "../estado";
import AddTransacaoModal from "./AddTransacaoModal";
import { ToastProvider } from "./Toast";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl/paraCents/hojeISO seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Init = { method?: string; body?: string };

const CATEGORIAS = [
  { id: 1, nome: "Mercado", tipo: "variavel" },
  { id: 2, nome: "Salário", tipo: "entrada" },
  { id: 3, nome: "Moradia", tipo: "fixa" },
];

let falhaEscrita: Error | null;
const aoFechar = vi.fn();

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  if (metodo === "GET" && path === "/categorias") return Promise.resolve(CATEGORIAS);
  if (metodo === "GET" && path === "/contas-bancarias") return Promise.resolve({ itens: [] });
  if (metodo === "POST" && ["/variaveis", "/entradas", "/contas-fixas", "/variaveis/parcelado"].includes(path)) {
    return falhaEscrita ? Promise.reject(falhaEscrita) : Promise.resolve({ id: 1 });
  }
  throw new Error("rota inesperada " + metodo + " " + path);
}

const posts = () => m.api.mock.calls.filter(([, init]) => (init as Init | undefined)?.method === "POST");
/** Corpo JSON do (único) POST feito em `caminho`. */
function corpoDe(caminho: string) {
  const feitos = posts().filter(([c]) => c === caminho);
  expect(feitos).toHaveLength(1);
  return JSON.parse((feitos[0][1] as Init).body ?? "null");
}

async function abrir() {
  render(
    <EstadoProvider>
      <ToastProvider>
        <AddTransacaoModal aberto aoFechar={aoFechar} />
      </ToastProvider>
    </EstadoProvider>,
  );
  // O modal busca categorias ao abrir; espera o select aparecer para não correr com o setState.
  await screen.findByLabelText("Categoria");
}

const digitar = (rotulo: string, texto: string) => userEvent.type(screen.getByLabelText(rotulo), texto);
const salvar = () => userEvent.click(screen.getByRole("button", { name: "Salvar" }));
/** Os inputs numéricos têm min/max: com valor fora da faixa o navegador (e o jsdom) barra o clique em
 *  Salvar antes do onSubmit. Enviar o formulário direto exercita a validação própria do modal. */
const enviarFormulario = () => fireEvent.submit(screen.getByRole("button", { name: "Salvar" }).closest("form")!);

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  falhaEscrita = null;
  aoFechar.mockReset();
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  m.api.mockReset();
});

describe("AddTransacaoModal — criar", () => {
  it("despesa: POST /variaveis com valor em centavos e fecha", async () => {
    await abrir();
    await digitar("Descrição", "Padaria");
    await digitar("Valor (R$)", "1.234,56");

    await salvar();

    expect(await screen.findByText("Transação adicionada.")).toBeTruthy();
    expect(corpoDe("/variaveis")).toEqual({
      descricao: "Padaria", valor_cents: 123456, data: "2026-08-15", forma_pagamento: "pix",
      categoria_id: null, anexo_id: null, conta_id: null,
    });
    expect(aoFechar).toHaveBeenCalledOnce();
  });

  it("receita recorrente: POST /entradas", async () => {
    await abrir();
    await userEvent.click(screen.getByRole("tab", { name: "Receita" }));
    await digitar("Descrição", "Salário");
    await digitar("Valor (R$)", "5000");
    await userEvent.click(screen.getByLabelText("Receita recorrente"));

    await salvar();

    expect(await screen.findByText("Transação adicionada.")).toBeTruthy();
    expect(corpoDe("/entradas")).toEqual({
      descricao: "Salário", valor_cents: 500000, data: "2026-08-15", recorrente: true,
      categoria_id: null, conta_id: null,
    });
    expect(aoFechar).toHaveBeenCalledOnce();
  });

  it("conta fixa: POST /contas-fixas com nome, dia e valor estimado", async () => {
    await abrir();
    await userEvent.click(screen.getByRole("tab", { name: "Conta fixa" }));
    await digitar("Nome da conta", "Internet");
    await digitar("Valor (R$)", "99,90");
    await userEvent.clear(screen.getByLabelText("Dia de vencimento"));
    await digitar("Dia de vencimento", "5");

    await salvar();

    expect(await screen.findByText("Conta fixa criada.")).toBeTruthy();
    expect(corpoDe("/contas-fixas")).toEqual({ nome: "Internet", dia_vencimento: 5, valor_estimado_cents: 9990 });
    expect(aoFechar).toHaveBeenCalledOnce();
  });

  it("compra parcelada: POST /variaveis/parcelado e mostra o total", async () => {
    await abrir();
    await digitar("Descrição", "Geladeira");
    await userEvent.click(screen.getByLabelText("Compra parcelada"));
    await digitar("Valor da parcela (R$)", "100,00");
    await userEvent.clear(screen.getByLabelText("Número de parcelas"));
    await digitar("Número de parcelas", "3");

    expect(screen.getByText(/3× de 100,00 = R\$ 300,00/)).toBeTruthy();
    await salvar();

    expect(await screen.findByText("Compra em 3× criada — uma parcela por mês.")).toBeTruthy();
    expect(corpoDe("/variaveis/parcelado")).toEqual({
      descricao: "Geladeira", valor_parcela_cents: 10000, parcelas: 3, primeira_data: "2026-08-15",
      forma_pagamento: "pix", categoria_id: null, anexo_id: null,
    });
    expect(aoFechar).toHaveBeenCalledOnce();
  });
});

describe("AddTransacaoModal — validação sem rede", () => {
  it("descrição vazia", async () => {
    await abrir();
    await digitar("Valor (R$)", "10,00");

    await salvar();

    expect(await screen.findByText("Informe uma descrição.")).toBeTruthy();
    expect(posts()).toHaveLength(0);
    expect(aoFechar).not.toHaveBeenCalled();
  });

  it.each(["0", "abc"])("valor %j é recusado", async (valor) => {
    await abrir();
    await digitar("Descrição", "Padaria");
    await digitar("Valor (R$)", valor);

    await salvar();

    expect(await screen.findByText("Informe um valor válido.")).toBeTruthy();
    expect(posts()).toHaveLength(0);
  });

  it.each(["1", "73"])("%s parcela(s) fica fora de 2..72", async (parcelas) => {
    await abrir();
    await digitar("Descrição", "Geladeira");
    await userEvent.click(screen.getByLabelText("Compra parcelada"));
    await digitar("Valor da parcela (R$)", "100,00");
    await userEvent.clear(screen.getByLabelText("Número de parcelas"));
    await digitar("Número de parcelas", parcelas);

    await salvar();
    expect(posts()).toHaveLength(0); // barrado pelo min/max nativo, sem mensagem do modal
    enviarFormulario();

    expect(await screen.findByText("Entre 2 e 72 parcelas.")).toBeTruthy();
    expect(posts()).toHaveLength(0);
  });

  it.each(["0", "32"])("dia de vencimento %s fica fora de 1..31", async (dia) => {
    await abrir();
    await userEvent.click(screen.getByRole("tab", { name: "Conta fixa" }));
    await digitar("Nome da conta", "Internet");
    await digitar("Valor (R$)", "99,90");
    await userEvent.clear(screen.getByLabelText("Dia de vencimento"));
    await digitar("Dia de vencimento", dia);

    await salvar();
    expect(posts()).toHaveLength(0); // barrado pelo min/max nativo, sem mensagem do modal
    enviarFormulario();

    expect(await screen.findByText("Dia entre 1 e 31.")).toBeTruthy();
    expect(posts()).toHaveLength(0);
  });
});

describe("AddTransacaoModal — erro do servidor", () => {
  it("mostra toast de erro, não fecha e preserva os campos", async () => {
    falhaEscrita = new Error("sem espaço");
    await abrir();
    await digitar("Descrição", "Padaria");
    await digitar("Valor (R$)", "50,00");

    await salvar();

    const aviso = await screen.findByText("sem espaço");
    expect(aviso.closest("[role=status]")?.classList.contains("erro")).toBe(true);
    expect(aoFechar).not.toHaveBeenCalled();
    expect((screen.getByLabelText("Descrição") as HTMLInputElement).value).toBe("Padaria");
    expect((screen.getByLabelText("Valor (R$)") as HTMLInputElement).value).toBe("50,00");
  });
});
