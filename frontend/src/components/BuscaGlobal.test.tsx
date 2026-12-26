// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EstadoProvider, useCompetencia } from "../estado";
import BuscaGlobal from "./BuscaGlobal";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: brl/paraCents seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

function Onde() {
  const { pathname } = useLocation();
  const { competencia } = useCompetencia();
  return <p data-testid="onde">{pathname} {competencia}</p>;
}

const fechar = vi.fn();

async function buscar() {
  render(
    <MemoryRouter>
      <EstadoProvider>
        <BuscaGlobal aberto aoFechar={fechar} />
        <Onde />
      </EstadoProvider>
    </MemoryRouter>,
  );
  await userEvent.type(screen.getByLabelText("Texto da busca"), "reuniao");
  await screen.findByText("Lembretes (2)");
}

beforeEach(() => {
  m.api.mockResolvedValue({
    truncado: false,
    itens: [
      { tipo: "lembrete", id: 1, descricao: "Reunião", valor_cents: null, data: "2001-02-03", concluido: false },
      { tipo: "lembrete", id: 2, descricao: "Pauta", valor_cents: null, data: null, concluido: true },
    ],
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("BuscaGlobal — lembretes", () => {
  it("mostra o grupo sem valor em reais e sem caixa de seleção", async () => {
    await buscar();

    expect(screen.getByRole("button", { name: /Reunião/ }).textContent).toContain("03/02/2001");
    expect(screen.getByRole("button", { name: /Pauta/ }).textContent).toMatch(/sem data.*concluído/);
    // \s também casa o U+00A0 que o brl() põe entre "R$" e o número.
    expect(document.body.textContent).not.toMatch(/R\$\s*\d/);
    expect(screen.getByRole("button", { name: /Reunião/ }).textContent).not.toContain("R$");
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it.each(["Reunião", "Pauta"])("clicar em %s leva a /lembretes sem trocar o mês", async (nome) => {
    await buscar();
    const mes = screen.getByTestId("onde").textContent!.split(" ")[1];

    await userEvent.click(screen.getByRole("button", { name: new RegExp(nome) }));

    expect(screen.getByTestId("onde").textContent).toBe(`/lembretes ${mes}`);
    expect(fechar).toHaveBeenCalled();
  });
});
