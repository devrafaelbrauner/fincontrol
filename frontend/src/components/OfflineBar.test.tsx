// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { atualizarContadores, definirOffline, estadoOffline } from "../offline/estadoOffline";
import { enfileirar, listarFila, marcarConflito, marcarErro, marcarPermanente } from "../offline/fila";
import OfflineBar from "./OfflineBar";
import { ToastProvider } from "./Toast";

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

const PERGUNTA = "Descartar esta alteração? Ela não será enviada.";
const descartar = (path: string) => screen.findByRole("button", { name: `Descartar alteração POST ${path}` });
const confirmar = (path: string) => screen.getByRole("button", { name: `Sim, descartar alteração POST ${path}` });
const cancelar = () => screen.getByRole("button", { name: "Cancelar" });

async function renderizarComRecusadas(...paths: string[]) {
  for (const p of paths) await recusar(p, "payload inválido");
  await atualizarContadores();
  return render(<ToastProvider><OfflineBar /></ToastProvider>);
}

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

  it("sem botão 'Tentar de novo'; Descartar e Sim, descartar são btn-perigo e Cancelar não", async () => {
    await renderizarComRecusadas("/variaveis/1");
    const botao = await descartar("/variaveis/1");
    expect(screen.queryByText(/Tentar de novo/)).toBeNull();
    expect(botao.className).toContain("btn-perigo");

    await userEvent.click(botao);
    expect(confirmar("/variaveis/1").className).toContain("btn-perigo");
    expect(cancelar().className).not.toContain("btn-perigo");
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

describe("OfflineBar: descartar item recusado (BUG-02)", () => {
  it("Descartar abre a confirmação inline e foca Cancelar", async () => {
    await renderizarComRecusadas("/variaveis/1");
    await userEvent.click(await descartar("/variaveis/1"));

    expect(screen.getByText(PERGUNTA)).toBeTruthy();
    expect(confirmar("/variaveis/1")).toBeTruthy();
    expect(document.activeElement).toBe(cancelar());
  });

  it("só um item fica em confirmação por vez", async () => {
    await renderizarComRecusadas("/a", "/b");
    await userEvent.click(await descartar("/a"));
    await userEvent.click(await descartar("/b"));

    expect(screen.getAllByText(PERGUNTA)).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Descartar alteração POST /a" })).toBeTruthy();
    expect(confirmar("/b")).toBeTruthy();
  });

  it("Cancelar volta ao Descartar do mesmo item, devolve o foco e a fila fica intacta", async () => {
    await renderizarComRecusadas("/a", "/b");
    await userEvent.click(await descartar("/b"));
    await userEvent.click(cancelar());

    expect(screen.queryByText(PERGUNTA)).toBeNull();
    const volta = screen.getByRole("button", { name: "Descartar alteração POST /b" });
    expect(document.activeElement).toBe(volta);
    expect((await listarFila()).map((i) => i.path)).toEqual(["/a", "/b"]);
  });

  it("Esc na confirmação cancela, devolve o foco ao Descartar do item e a fila fica intacta", async () => {
    await renderizarComRecusadas("/a", "/b");
    await userEvent.click(await descartar("/b"));
    expect(document.activeElement).toBe(cancelar());
    await userEvent.keyboard("{Escape}");

    expect(screen.queryByText(PERGUNTA)).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Descartar alteração POST /b" }));
    expect((await listarFila()).map((i) => i.path)).toEqual(["/a", "/b"]);
  });

  it("sucesso: remove da fila, avisa as telas, mostra o toast e foca o primeiro Descartar restante", async () => {
    const ouvinte = vi.fn();
    window.addEventListener("fincontrol:atualizar", ouvinte);
    try {
      await renderizarComRecusadas("/a", "/b");
      await userEvent.click(await descartar("/a"));
      await userEvent.click(confirmar("/a"));

      expect(await screen.findByText("Alteração descartada.")).toBeTruthy();
      await waitFor(() => expect(screen.queryByText(/POST \/a/)).toBeNull());
      expect((await listarFila()).map((i) => i.path)).toEqual(["/b"]);
      expect(ouvinte).toHaveBeenCalledTimes(1);
      expect(estadoOffline().recusadas).toBe(1);
      await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole("button", { name: "Descartar alteração POST /b" })));
    } finally {
      window.removeEventListener("fincontrol:atualizar", ouvinte);
    }
  });

  it("descartando o último item a barra some", async () => {
    const { container } = await renderizarComRecusadas("/a");
    await userEvent.click(await descartar("/a"));
    await userEvent.click(confirmar("/a"));

    await waitFor(() => expect(container.querySelector(".offline-barra")).toBeNull());
    expect(await listarFila()).toHaveLength(0);
    expect(screen.getByText("Alteração descartada.")).toBeTruthy();
  });

  it("em andamento: botões desabilitados, aria-busy e 'Descartando…' até o armazém responder", async () => {
    const base = armazemMemoria();
    _definirArmazemParaTeste(base);
    await recusar("/a", "e");
    await atualizarContadores();
    let liberar!: () => void;
    const trava = new Promise<void>((r) => { liberar = r; }); // lib do projeto não tem Promise.withResolvers
    _definirArmazemParaTeste({ ...base, apagar: async (loja, chave) => { await trava; return base.apagar(loja, chave); } });
    const { container } = render(<ToastProvider><OfflineBar /></ToastProvider>);

    await userEvent.click(await descartar("/a"));
    await userEvent.click(confirmar("/a"));

    const rotulo = await screen.findByRole("button", { name: /Descartando…/ });
    expect((rotulo as HTMLButtonElement).disabled).toBe(true);
    expect((cancelar() as HTMLButtonElement).disabled).toBe(true);
    expect(container.querySelector("li")?.getAttribute("aria-busy")).toBe("true");

    liberar();
    await waitFor(() => expect(container.querySelector(".offline-barra")).toBeNull());
  });

  it("falha ao descartar: o item permanece, o botão volta habilitado, o foco vai a Cancelar e o toast de erro aparece", async () => {
    const base = armazemMemoria();
    _definirArmazemParaTeste(base);
    await recusar("/a", "e");
    await atualizarContadores();
    _definirArmazemParaTeste({ ...base, apagar: () => Promise.reject(new Error("armazém caiu")) });
    render(<ToastProvider><OfflineBar /></ToastProvider>);

    await userEvent.click(await descartar("/a"));
    await userEvent.click(confirmar("/a"));

    expect(await screen.findByText("Não foi possível descartar a alteração. Tente de novo.")).toBeTruthy();
    const sim = confirmar("/a") as HTMLButtonElement;
    expect(sim.disabled).toBe(false);
    expect(document.activeElement).toBe(cancelar());
    expect(screen.getByText(/POST \/a/)).toBeTruthy();
    expect((await listarFila()).map((i) => i.path)).toEqual(["/a"]);
  });
});
