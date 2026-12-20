// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import Dashboard from "./Dashboard";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl e o resto seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Vencimento = { id: number; nome: string; valor_cents: number | null; vencimento: string; status: string };
type Dash = {
  competencia: string; entradas_cents: number; fixas_cents: number; variaveis_cents: number;
  saldo_cents: number; proximos_vencimentos: Vencimento[];
};
type Orcamento = {
  categoria_id: number; nome: string; cor: string | null; limite_cents: number; gasto_cents: number;
};
type Init = { method?: string; body?: string };

const COMPETENCIAS = ["2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08"];

// Mês padrão: recebeu 5.000,00, fixas 1.000,00, variáveis 1.500,00, saldo 2.500,00.
const mes = (competencia: string, extra: Partial<Dash> = {}): Dash => ({
  competencia, entradas_cents: 500000, fixas_cents: 100000, variaveis_cents: 150000,
  saldo_cents: 250000, proximos_vencimentos: [], ...extra,
});
const zerado = (competencia: string): Dash => mes(competencia, {
  entradas_cents: 0, fixas_cents: 0, variaveis_cents: 0, saldo_cents: 0,
});

// "Servidor" mutável de cada teste.
let dashes: Record<string, Dash>;
let orcamentos: Orcamento[];
let falhaDashboard: Error | null;
let respostaInsights: { insights: unknown; gerado_em?: string };

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  const dash = /^\/dashboard\/(\d{4}-\d{2})$/.exec(path);
  if (metodo === "GET" && dash) {
    if (falhaDashboard) return Promise.reject(falhaDashboard);
    return Promise.resolve(dashes[dash[1]]);
  }
  if (metodo === "GET" && path === "/variaveis?de=2026-08-01&ate=2026-08-31") return Promise.resolve({ itens: [] });
  if (metodo === "GET" && path === "/categorias") return Promise.resolve([]);
  if (metodo === "GET" && path === "/metas") return Promise.resolve([]);
  if (metodo === "GET" && path === "/orcamentos?competencia=2026-08") return Promise.resolve(orcamentos);
  if (metodo === "GET" && path === "/ia/insights/2026-08") return Promise.resolve({ insights: null });
  if (metodo === "POST" && path === "/ia/insights/2026-08") return Promise.resolve(respostaInsights);
  throw new Error("rota inesperada " + metodo + " " + path);
}

function abrir() {
  return render(
    <MemoryRouter>
      <EstadoProvider>
        <ToastProvider>
          <Dashboard />
        </ToastProvider>
      </EstadoProvider>
    </MemoryRouter>,
  );
}

/** Mês atual da lista de seis (agosto): configura só ele. */
const comAgosto = (extra: Partial<Dash>) => { dashes["2026-08"] = mes("2026-08", extra); };

const rotulo = () => document.querySelector(".visao-hero .eyebrow")?.textContent;
const heroValor = () => document.querySelector(".hero-valor")?.textContent ?? "";
const trilho = (nome: string) =>
  screen.getByText(nome, { selector: ".trilho-rotulo" }).closest(".trilho-item")?.querySelector(".trilho-valor")?.textContent ?? "";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  // O jsdom não tem matchMedia; com `matches: true` o AnimatedNumber mostra o valor final sem animar.
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  dashes = Object.fromEntries(COMPETENCIAS.map((c) => [c, mes(c)]));
  orcamentos = [];
  falhaDashboard = null;
  respostaInsights = { insights: null };
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  m.api.mockReset();
});

describe("Dashboard (Visão geral)", () => {
  it("busca os seis meses terminando na competência", async () => {
    abrir();
    await screen.findByText(/Resumo de/);

    for (const c of COMPETENCIAS) expect(m.api).toHaveBeenCalledWith(`/dashboard/${c}`);
    const mesesBuscados = m.api.mock.calls.map(([c]) => String(c)).filter((c) => c.startsWith("/dashboard/"));
    expect(mesesBuscados.sort()).toEqual(COMPETENCIAS.map((c) => `/dashboard/${c}`));
  });

  it("saldo positivo mostra 'Economia mensal' e os totais do mês", async () => {
    abrir();
    await screen.findByText(/Resumo de/);

    expect(rotulo()).toBe("Economia mensal");
    expect(heroValor()).toMatch(/^R\$\s*2\.500,00$/);
    expect(trilho("Receitas")).toMatch(/^R\$\s*5\.000,00$/);
    // Despesas = fixas 1.000,00 + variáveis 1.500,00.
    expect(trilho("Despesas")).toMatch(/^R\$\s*2\.500,00$/);
    // Variável por dia, no mês corrente, divide pelos 15 dias decorridos: 1.500,00 / 15.
    expect(trilho("Variável por dia (até hoje)")).toMatch(/^R\$\s*100,00$/);
    expect(screen.getByText(/R\$\s*5\.000,00/, { selector: ".leitura b" })).toBeTruthy();
  });

  it("saldo negativo mostra 'Faltando no mês'", async () => {
    comAgosto({ entradas_cents: 100000, saldo_cents: -150000 });
    abrir();
    await screen.findByText(/Resumo de/);

    expect(rotulo()).toBe("Faltando no mês");
    expect(heroValor()).toMatch(/^-R\$\s*1\.500,00$/);
  });

  it("mês zerado renderiza sem NaN, undefined nem Infinity", async () => {
    dashes = Object.fromEntries(COMPETENCIAS.map((c) => [c, zerado(c)]));
    const { container } = abrir();

    await screen.findByText(/Resumo de/);

    const texto = container.textContent ?? "";
    expect(texto).not.toMatch(/NaN|undefined|Infinity/);
    expect(heroValor()).toMatch(/^R\$\s*0,00$/);
  });

  describe("Dashboard: mês zerado (BUG-03)", () => {
    const leitura = () => document.querySelector(".leitura")?.textContent ?? "";

    it("entradas, fixas e variáveis em zero: hero neutro, sem afirmar economia nem vermelho", async () => {
      dashes = Object.fromEntries(COMPETENCIAS.map((c) => [c, zerado(c)]));
      const { container } = abrir();
      await screen.findByText(/Resumo de/);

      expect(rotulo()).toBe("Saldo do mês");
      expect(heroValor()).toMatch(/^R\$\s*0,00$/);
      expect(document.querySelector(".hero-valor")?.getAttribute("style") ?? "").toContain("var(--content)");
      expect(leitura()).toBe("Nenhuma entrada nem gasto registrado neste mês. Quando houver lançamentos, o resumo aparece aqui.");
      expect(container.textContent ?? "").not.toMatch(/economia|vermelho/i);
      expect(document.querySelector(".fio")).toBeNull();
    });

    it("regressão: só entradas (despesa 0) mantém 'Economia mensal'", async () => {
      comAgosto({ entradas_cents: 500000, fixas_cents: 0, variaveis_cents: 0, saldo_cents: 500000 });
      abrir();
      await screen.findByText(/Resumo de/);

      expect(rotulo()).toBe("Economia mensal");
      expect(leitura()).toContain("fecha o mês com economia");
    });

    it("regressão: sem entradas e com variáveis mantém 'Faltando no mês' e a nota do Fio", async () => {
      comAgosto({ entradas_cents: 0, fixas_cents: 0, variaveis_cents: 150000, saldo_cents: -150000 });
      abrir();
      await screen.findByText(/Resumo de/);

      expect(rotulo()).toBe("Faltando no mês");
      expect(leitura()).toContain("o mês fecha no vermelho");
      expect(screen.getByText(/Sem entradas neste mês/)).toBeTruthy();
    });

    it("regressão: entradas iguais às despesas (saldo 0) mantém 'Economia mensal'", async () => {
      comAgosto({ entradas_cents: 100000, fixas_cents: 40000, variaveis_cents: 60000, saldo_cents: 0 });
      abrir();
      await screen.findByText(/Resumo de/);

      expect(rotulo()).toBe("Economia mensal");
      expect(leitura()).toContain("fecha o mês com economia");
    });

    it("mês anterior com saldo e mês atual zerado: chip de variação segue e o rótulo é neutro", async () => {
      dashes["2026-07"] = mes("2026-07", { saldo_cents: 250000 });
      dashes["2026-08"] = zerado("2026-08");
      abrir();
      await screen.findByText(/Resumo de/);

      expect(document.querySelector(".chip-var")).not.toBeNull();
      expect(rotulo()).toBe("Saldo do mês");
    });
  });

  it("próximos vencimentos: compromisso sem valor mostra 'sem valor' e nunca R$ 0,00", async () => {
    comAgosto({
      proximos_vencimentos: [
        { id: 1, nome: "Seguro", valor_cents: null, vencimento: "2026-08-20", status: "pendente" },
        { id: 2, nome: "Condomínio", valor_cents: 45000, vencimento: "2026-08-25", status: "pendente" },
      ],
    });
    abrir();

    const seguro = within((await screen.findByText("Seguro")).closest("tr") as HTMLElement);
    expect(seguro.getByText("sem valor")).toBeTruthy();
    expect(seguro.queryByText(/0,00/)).toBeNull();
    expect(seguro.getByText("pendente")).toBeTruthy();
    const condominio = within(screen.getByText("Condomínio").closest("tr") as HTMLElement);
    expect(condominio.getByText(/R\$\s*450,00/)).toBeTruthy();
    expect(condominio.queryByText("sem valor")).toBeNull();
  });

  it("sem vencimentos mostra 'Nada pendente neste mês.'", async () => {
    abrir();

    expect(await screen.findByText(/Nada pendente neste mês\./)).toBeTruthy();
    expect(screen.queryByText("Próximos vencimentos")).toBeTruthy();
    expect(document.querySelector(".tabela-lisa")).toBeNull();
  });

  it("orçamentos: consumo a partir de 80% e de 100% é destacado, abaixo disso não", async () => {
    orcamentos = [
      { categoria_id: 10, nome: "Alimentação", cor: null, limite_cents: 100000, gasto_cents: 120000 },
      { categoria_id: 11, nome: "Lazer", cor: null, limite_cents: 50000, gasto_cents: 45000 },
      { categoria_id: 12, nome: "Transporte", cor: null, limite_cents: 20000, gasto_cents: 5000 },
    ];
    abrir();
    await screen.findByText("Orçamentos do mês");

    // Percentual e valores saem do texto da linha; a cor, do ponto e da barra.
    const item = (nome: string) => screen.getByText(nome, { selector: "span" }).closest(".item") as HTMLElement;
    expect(item("Alimentação").textContent).toMatch(/R\$\s*1\.200,00 de R\$\s*1\.000,00 · 120%/);
    expect(item("Lazer").textContent).toMatch(/R\$\s*450,00 de R\$\s*500,00 · 90%/);
    expect(item("Transporte").textContent).toMatch(/R\$\s*50,00 de R\$\s*200,00 · 25%/);
    const cor = (nome: string) => item(nome).querySelector(".ponto")?.getAttribute("style") ?? "";
    expect(cor("Alimentação")).toContain("var(--negative)");
    expect(cor("Lazer")).toContain("var(--warning)");
    expect(cor("Transporte")).toContain("var(--positive)");
  });

  it("sem orçamentos a seção não aparece", async () => {
    abrir();
    await screen.findByText(/Resumo de/);

    expect(screen.queryByText("Orçamentos do mês")).toBeNull();
  });

  it("erro da API mostra o parágrafo de erro no lugar da página", async () => {
    falhaDashboard = new Error("Falha de rede");
    abrir();

    const erro = await screen.findByText("Falha de rede");
    expect(erro.tagName).toBe("P");
    expect(erro.classList.contains("erro")).toBe(true);
    expect(screen.queryByText(/Resumo de/)).toBeNull();
  });

  it("Analisar mês manda POST em /ia/insights/<competência> e mostra o resultado", async () => {
    respostaInsights = {
      insights: { destaques: ["Gastou menos com mercado"], alertas: ["Lazer perto do limite"], sugestao: "Reforce a reserva" },
      gerado_em: "2026-08-15 12:00:00",
    };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: /Analisar mês/ }));

    expect(await screen.findByText("Gastou menos com mercado")).toBeTruthy();
    expect(m.api).toHaveBeenCalledWith("/ia/insights/2026-08", { method: "POST", body: "{}" });
    expect(screen.getByText(/Lazer perto do limite/)).toBeTruthy();
    expect(screen.getByText(/Reforce a reserva/)).toBeTruthy();
    // Com insights na tela, o botão passa a recalcular.
    await waitFor(() => expect(screen.getByRole("button", { name: /Recalcular/ })).toBeTruthy());
  });
});
