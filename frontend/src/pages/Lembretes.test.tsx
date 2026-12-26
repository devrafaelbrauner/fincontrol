// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Atalhos from "../components/Atalhos";
import { ToastProvider } from "../components/Toast";
import { EstadoProvider } from "../estado";
import type { Lembrete } from "../lembretes";
import Lembretes from "./Lembretes";

const m = vi.hoisted(() => ({ api: vi.fn() }));
// Só `api` é trocada: hojeISO/ehConflito seguem os reais.
vi.mock("../api", async (original) => ({ ...(await original<Record<string, unknown>>()), api: m.api }));

type Init = { method?: string; body?: string; headers?: Record<string, string> };

const L = (p: Partial<Lembrete> & { id: number; titulo: string }): Lembrete => ({
  nota: null, data: null, hora: null, repeticao: "nenhuma", concluido: false, versao: 3, ...p,
});

let abertos: Lembrete[];
let concluidos: Lembrete[];
let falhaEscrita: Error | null;

function rotear(path: string, init: Init = {}) {
  const metodo = init.method ?? "GET";
  if (metodo === "GET" && path === "/lembretes") return Promise.resolve(abertos.map((l) => ({ ...l })));
  if (metodo === "GET" && path === "/lembretes?concluidos=1") return Promise.resolve(concluidos.map((l) => ({ ...l })));
  if (metodo !== "GET" && /^\/lembretes(\/\d+)?$/.test(path)) {
    if (falhaEscrita) return Promise.reject(falhaEscrita);
    return Promise.resolve(metodo === "POST" ? { id: 99 } : { ok: true });
  }
  throw new Error("rota inesperada " + metodo + " " + path);
}

const chamadas = (metodo: string) =>
  m.api.mock.calls.filter(([, init]) => ((init as Init | undefined)?.method ?? "GET") === metodo) as [string, Init][];

function abrir() {
  return render(
    <EstadoProvider>
      <ToastProvider>
        <Lembretes />
      </ToastProvider>
    </EstadoProvider>,
  );
}

const grupo = (nome: string) => screen.getByRole("region", { name: nome });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-08-15T12:00:00"));
  abertos = [L({ id: 1, titulo: "Regar", data: "2026-08-15" })];
  concluidos = [];
  falhaEscrita = null;
  m.api.mockImplementation(rotear);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  m.api.mockReset();
});

describe("Lembretes", () => {
  it("agrupa em Atrasados, Hoje, Próximos e Sem data", async () => {
    abertos = [
      L({ id: 1, titulo: "de hoje", data: "2026-08-15" }),
      L({ id: 2, titulo: "velho", data: "2026-08-10" }),
      L({ id: 3, titulo: "futuro", data: "2026-09-01" }),
      L({ id: 4, titulo: "solto" }),
    ];
    abrir();
    await screen.findByText("de hoje");

    expect(within(grupo("Atrasados")).getByText("velho")).toBeTruthy();
    expect(within(grupo("Hoje")).getByText("de hoje")).toBeTruthy();
    expect(within(grupo("Próximos")).getByText("futuro")).toBeTruthy();
    expect(within(grupo("Sem data")).getByText("solto")).toBeTruthy();
  });

  it("grupo vazio não aparece", async () => {
    abrir();
    await screen.findByText("Regar");

    expect(screen.getByRole("region", { name: "Hoje" })).toBeTruthy();
    for (const nome of ["Atrasados", "Próximos", "Sem data"]) {
      expect(screen.queryByRole("region", { name: nome })).toBeNull();
    }
  });

  it("cria um lembrete", async () => {
    const u = userEvent.setup();
    abrir();
    await screen.findByText("Regar");

    await u.click(screen.getByRole("button", { name: "Novo lembrete" }));
    await u.type(screen.getByLabelText("Título"), "Comprar pão");
    await u.click(screen.getByRole("button", { name: "Criar" }));

    await waitFor(() => expect(chamadas("POST")).toHaveLength(1));
    const [caminho, init] = chamadas("POST")[0];
    expect(caminho).toBe("/lembretes");
    expect(JSON.parse(init.body!)).toEqual({
      titulo: "Comprar pão", nota: null, data: null, hora: null, repeticao: "nenhuma",
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("sem data, hora e repetição ficam desabilitadas", async () => {
    const u = userEvent.setup();
    abrir();
    await screen.findByText("Regar");
    await u.click(screen.getByRole("button", { name: "Novo lembrete" }));

    const hora = screen.getByLabelText("Horário") as HTMLInputElement;
    const repeticao = screen.getByLabelText("Repetição") as HTMLSelectElement;
    expect(hora.disabled).toBe(true);
    expect(repeticao.disabled).toBe(true);
    expect(screen.getByText("Escolha uma data para usar horário ou repetição")).toBeTruthy();

    await u.type(screen.getByLabelText("Data"), "2026-08-20");
    expect(hora.disabled).toBe(false);
    expect(repeticao.disabled).toBe(false);
  });

  it("edita com a versão lida; apagar a data zera horário e repetição", async () => {
    abertos = [L({ id: 1, titulo: "Regar", data: "2026-08-15", hora: "09:00", repeticao: "diaria" })];
    const u = userEvent.setup();
    abrir();

    await u.click(await screen.findByRole("button", { name: "Editar Regar" }));
    await u.clear(screen.getByLabelText("Data"));
    await u.click(screen.getByRole("button", { name: "Salvar" }));

    await waitFor(() => expect(chamadas("PATCH")).toHaveLength(1));
    const [caminho, init] = chamadas("PATCH")[0];
    expect(caminho).toBe("/lembretes/1");
    expect(init.headers).toEqual({ "If-Match": "3" });
    expect(JSON.parse(init.body!)).toEqual({
      titulo: "Regar", nota: null, data: null, hora: null, repeticao: "nenhuma",
    });
  });

  it("excluir pede confirmação", async () => {
    const confirmar = vi.spyOn(window, "confirm").mockReturnValue(false);
    const u = userEvent.setup();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Editar Regar" }));

    await u.click(screen.getByRole("button", { name: "Excluir" }));
    expect(chamadas("DELETE")).toHaveLength(0);

    confirmar.mockReturnValue(true);
    await u.click(screen.getByRole("button", { name: "Excluir" }));
    await waitFor(() => expect(chamadas("DELETE")).toHaveLength(1));
    const [caminho, init] = chamadas("DELETE")[0];
    expect(caminho).toBe("/lembretes/1");
    expect(init.headers).toEqual({ "If-Match": "3" });
  });

  it("conclui com a versão lida", async () => {
    const u = userEvent.setup();
    abrir();

    await u.click(await screen.findByRole("checkbox", { name: "Concluir Regar" }));

    await waitFor(() => expect(chamadas("PATCH")).toHaveLength(1));
    const [caminho, init] = chamadas("PATCH")[0];
    expect(caminho).toBe("/lembretes/1");
    expect(init.body).toBe('{"concluido":true}');
    expect(init.headers).toEqual({ "If-Match": "3" });
  });

  it("não mostra entre os abertos o que foi concluído sem internet", async () => {
    abertos.push(L({ id: 2, titulo: "feito", concluido: true }));
    abrir();
    await screen.findByText("Regar");

    expect(screen.queryByText("feito")).toBeNull();
  });

  it("lembrete ainda não salvo não pode ser concluído", async () => {
    abertos = [{ id: -2, titulo: "Novo" }];
    abrir();

    const caixa = await screen.findByRole("checkbox", { name: "Concluir Novo" });
    expect((caixa as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Editar Novo" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Aguardando conexão para salvar")).toBeTruthy();
  });

  it("conflito recarrega", async () => {
    falhaEscrita = Object.assign(new Error("Registro alterado em outro aparelho."), { status: 409 });
    const u = userEvent.setup();
    abrir();

    await u.click(await screen.findByRole("checkbox", { name: "Concluir Regar" }));

    expect(await screen.findByText("Este lembrete mudou em outro aparelho. A lista foi atualizada.")).toBeTruthy();
    await waitFor(() => expect(chamadas("GET")).toHaveLength(2));
  });

  it("mostra concluídos e reabre", async () => {
    concluidos = [L({ id: 8, titulo: "antigo", concluido: true, versao: 5 })];
    const u = userEvent.setup();
    abrir();
    await screen.findByText("Regar");

    await u.click(screen.getByRole("checkbox", { name: "Mostrar concluídos" }));
    await u.click(await screen.findByRole("checkbox", { name: "Reabrir antigo" }));

    expect(m.api).toHaveBeenCalledWith("/lembretes?concluidos=1");
    await waitFor(() => expect(chamadas("PATCH")).toHaveLength(1));
    const [caminho, init] = chamadas("PATCH")[0];
    expect(caminho).toBe("/lembretes/8");
    expect(init.body).toBe('{"concluido":false}');
    expect(init.headers).toEqual({ "If-Match": "5" });
  });

  it("lista vazia convida a criar", async () => {
    abertos = [];
    abrir();

    expect(await screen.findByText("Nenhum lembrete. Crie o primeiro.")).toBeTruthy();
  });
});

describe("atalho de lembretes", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  const rotulos = () => {
    render(<MemoryRouter><Atalhos /></MemoryRouter>);
    return screen.getAllByRole("link").map((a) => a.textContent);
  };

  it("com servidor, entra depois de Hoje e Finanças", () => {
    expect(rotulos().slice(0, 3)).toEqual(["Hoje", "Finanças", "Lembretes"]);
  });

  it("não existe com o backend embutido", () => {
    vi.stubGlobal("isTauri", true);
    expect(rotulos()).not.toContain("Lembretes");
    expect(screen.getAllByRole("link")[0].textContent).toBe("Visão geral");
  });
});
