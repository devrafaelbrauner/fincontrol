// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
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
vi.mock("./components/AddTransacaoModal", () => ({ default: () => null }));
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
});
