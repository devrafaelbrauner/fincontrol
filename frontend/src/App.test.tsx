// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ToastProvider } from "./components/Toast";
import { EstadoProvider } from "./estado";

const m = vi.hoisted(() => ({ local: false }));
vi.mock("./plataforma", async (original) => ({
  ...(await original<Record<string, unknown>>()), isBackendLocal: () => m.local,
}));
vi.mock("./api", async (original) => ({ ...(await original<Record<string, unknown>>()), getToken: () => "token" }));
vi.mock("./tema", () => ({ useTema: () => ["dark", () => {}] }));
vi.mock("./components/OfflineBar", () => ({ default: () => null }));
vi.mock("./components/BannerVersao", () => ({ default: () => null }));
vi.mock("./components/BuscaGlobal", () => ({ default: () => null }));
vi.mock("./components/AddTransacaoModal", () => ({
  default: ({ aberto }: { aberto: boolean }) => (aberto ? <p>modal-transacao</p> : null),
}));
vi.mock("./pages/Hoje", () => ({ default: () => <p>pagina-hoje</p> }));
vi.mock("./pages/Dashboard", () => ({ default: () => <p>pagina-dashboard</p> }));
vi.mock("./pages/Lembretes", () => ({ default: () => <p>pagina-lembretes</p> }));
vi.mock("./pages/ContasFixas", () => ({ default: () => <p>pagina-fixas</p> }));

function abrir(caminho: string) {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <EstadoProvider>
        <ToastProvider>
          <App />
        </ToastProvider>
      </EstadoProvider>
    </MemoryRouter>,
  );
}
const seletor = () => screen.queryByRole("group", { name: "Competência" });

beforeEach(() => { m.local = false; });
afterEach(cleanup);

describe("App", () => {
  it("servidor: início é Hoje", () => {
    abrir("/");
    expect(screen.getByText("pagina-hoje")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Hoje");
    cleanup();
    abrir("/financas");
    expect(screen.getByText("pagina-dashboard")).toBeTruthy();
    expect(screen.getByText("FINANÇAS")).toBeTruthy();
  });

  it("modo local: início continua o resumo", () => {
    m.local = true;
    for (const caminho of ["/", "/financas", "/lembretes"]) {
      abrir(caminho);
      expect(screen.getByText("pagina-dashboard")).toBeTruthy();
      expect(screen.queryByText("pagina-hoje")).toBeNull();
      cleanup();
    }
    abrir("/lembretes");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Visão geral");
    expect(seletor()).toBeTruthy();
  });

  it("seletor de mês só nas telas financeiras", () => {
    for (const [caminho, visivel] of [["/", false], ["/lembretes", false], ["/financas", true], ["/fixas", true]] as const) {
      abrir(caminho);
      expect([caminho, seletor() !== null]).toEqual([caminho, visivel]);
      cleanup();
    }
  });

  it("modo local: o botão abre a transação direto, sem menu", async () => {
    m.local = true;
    for (const nome of ["Transação", "Adicionar transação"]) {
      abrir("/");
      await userEvent.click(screen.getByRole("button", { name: nome }));
      expect(screen.getByText("modal-transacao")).toBeTruthy();
      expect(screen.queryByRole("dialog", { name: "Adicionar" })).toBeNull();
      cleanup();
    }
  });

  it("o botão do cabeçalho tem nome acessível mesmo com o texto escondido", () => {
    for (const [local, rotulo] of [[true, "Transação"], [false, "Adicionar"]] as const) {
      m.local = local;
      abrir("/");
      const botao = document.querySelector("header .btn-primario");
      expect(botao?.getAttribute("aria-label")).toBe(rotulo);
      expect(document.querySelector<HTMLElement>(".fab-hub")?.dataset.rotulo).toBe(rotulo);
      cleanup();
    }
  });

  it("servidor: os dois botões abrem o menu, que leva à transação", async () => {
    for (const indice of [0, 1]) {
      abrir("/");
      const botoes = screen.getAllByRole("button", { name: "Adicionar" });
      expect(botoes.map((b) => b.dataset.rotulo)).toEqual([undefined, "Adicionar"]);
      await userEvent.click(botoes[indice]);
      expect(screen.queryByText("modal-transacao")).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "Transação" }));
      expect(screen.getByText("modal-transacao")).toBeTruthy();
      expect(screen.queryByRole("dialog", { name: "Adicionar" })).toBeNull();
      cleanup();
    }
  });

  it("servidor: Lembrete no menu abre um lembrete novo, com foco no título", async () => {
    abrir("/");
    await userEvent.click(screen.getAllByRole("button", { name: "Adicionar" })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Lembrete" }));
    expect(screen.getByRole("dialog", { name: "Novo lembrete" })).toBeTruthy();
    expect(screen.queryByRole("dialog", { name: "Adicionar" })).toBeNull();
    expect(document.activeElement).toBe(screen.getByLabelText("Título"));
  });
});
