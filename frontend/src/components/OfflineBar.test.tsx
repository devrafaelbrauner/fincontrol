// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { atualizarContadores, definirOffline, estadoOffline } from "../offline/estadoOffline";
import { enfileirar, marcarConflito, marcarErro, marcarPermanente } from "../offline/fila";
import OfflineBar from "./OfflineBar";

vi.mock("../api", () => ({ sincronizar: vi.fn() }));

const pend = (path: string, method = "POST") => enfileirar({ method, path, body: "{}" });

async function recusar(path: string, erro: string, method = "POST") {
  const item = await pend(path, method);
  await marcarPermanente(item.id, erro);
  return item;
}

beforeEach(async () => {
  _definirArmazemParaTeste(armazemMemoria());
  definirOffline(false);
  await atualizarContadores();
});

afterEach(() => {
  cleanup();
  _definirArmazemParaTeste(null);
});

describe("OfflineBar: itens recusados (BUG-02)", () => {
  it("atualizarContadores conta recusadas só pelos permanente, sem misturar com pendentes/conflitos", async () => {
    await pend("/a");
    const erro = await pend("/b");
    await marcarErro(erro.id, "500");
    const conflito = await pend("/c");
    await marcarConflito(conflito.id, "409");
    await recusar("/d", "x");
    await recusar("/e", "y");
    await atualizarContadores();

    expect(estadoOffline()).toMatchObject({ pendentes: 2, conflitos: 1, recusadas: 2 });
  });

  it("sem nada ativo a barra não renderiza", () => {
    const { container } = render(<OfflineBar />);

    expect(estadoOffline().recusadas).toBe(0);
    expect(container.firstChild).toBeNull();
  });

  it("só com um item permanente a barra aparece com título síncrono, item e erro do servidor", async () => {
    await recusar("/variaveis/1", "valor_cents deve ser maior que zero");
    await atualizarContadores();
    render(<OfflineBar />);

    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByText("1 alteração recusada pelo servidor")).toBeTruthy();
    expect(await screen.findByText(/POST \/variaveis\/1/)).toBeTruthy();
    expect(screen.getByText("Servidor: valor_cents deve ser maior que zero")).toBeTruthy();
  });

  it("com dois itens: título no plural e itens em ordem crescente de id", async () => {
    await recusar("/segundo", "b");
    await recusar("/terceiro", "c");
    await atualizarContadores();
    const { container } = render(<OfflineBar />);

    expect(screen.getByText("2 alterações recusadas pelo servidor")).toBeTruthy();
    await screen.findByText(/POST \/segundo/);
    const itens = [...container.querySelectorAll(".offline-recusadas li > span")].map((s) => s.textContent);
    expect(itens[0]).toContain("/segundo");
    expect(itens[1]).toContain("/terceiro");
  });

  it("item sem detalhe do erro mostra o texto de reserva e nunca 'undefined'", async () => {
    await recusar("/variaveis/2", "");
    await atualizarContadores();
    const { container } = render(<OfflineBar />);

    expect(await screen.findByText("Servidor: sem detalhe da recusa")).toBeTruthy();
    expect(container.textContent).not.toMatch(/undefined/);
  });

  it("erro de 400 caracteres é cortado em 280 + reticências, com o texto completo no title", async () => {
    const longo = "x".repeat(400);
    await recusar("/variaveis/3", longo);
    await atualizarContadores();
    const { container } = render(<OfflineBar />);

    await screen.findByText(/POST \/variaveis\/3/);
    const detalhe = container.querySelector("li small.offline-erro") as HTMLElement;
    expect(detalhe.textContent).toBe(`Servidor: ${"x".repeat(280)}…`);
    expect(detalhe.getAttribute("title")).toBe(longo);
  });

  it("o contêiner do bloco carrega a classe offline-recusadas", async () => {
    await recusar("/variaveis/4", "e");
    await atualizarContadores();
    const { container } = render(<OfflineBar />);

    expect(container.querySelector(".offline-conflitos.offline-recusadas")).not.toBeNull();
  });

  it("regressão: o bloco de conflitos segue funcionando", async () => {
    const item = await pend("/variaveis/9", "PUT");
    await marcarConflito(item.id, "409");
    await atualizarContadores();
    render(<OfflineBar />);

    expect(screen.getByText("1 edição(ões) em conflito")).toBeTruthy();
    expect(await screen.findByText("PUT /variaveis/9")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Atualizar dados" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Manter minha edição" })).toBeTruthy();
    expect(screen.queryByText(/recusada/)).toBeNull();
  });
});
