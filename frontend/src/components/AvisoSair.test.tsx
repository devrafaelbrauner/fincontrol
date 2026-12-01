// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { logout, sincronizar } from "../api";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { atualizarContadores, definirOffline } from "../offline/estadoOffline";
import { enfileirar, listarFila, marcarConflito, marcarPermanente, removerItem } from "../offline/fila";
import type { Resultado } from "../offline/sincronizador";
import { useSairComAviso } from "./AvisoSair";

vi.mock("../api", () => ({ logout: vi.fn(), sincronizar: vi.fn() }));

function Tela() {
  const { sair, dialogo } = useSairComAviso();
  return (
    <>
      <button onClick={() => void sair()}>Sair</button>
      <button onClick={() => void sair(true)}>Sair de todos</button>
      {dialogo}
    </>
  );
}

const pend = (path: string) => enfileirar({ method: "POST", path, body: "{}" });
const resultado = (parcial: Partial<Resultado> = {}): Resultado =>
  ({ aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false, ...parcial });

async function abrirDialogo() {
  render(<Tela />);
  await userEvent.click(screen.getByRole("button", { name: "Sair" }));
  return screen.findByRole("dialog");
}

beforeEach(async () => {
  _definirArmazemParaTeste(armazemMemoria());
  definirOffline(false);
  await atualizarContadores();
  vi.mocked(logout).mockReset().mockResolvedValue(undefined);
  vi.mocked(sincronizar).mockReset().mockResolvedValue(resultado());
});

afterEach(() => {
  cleanup();
  _definirArmazemParaTeste(null);
});

describe("Sair com a fila offline", () => {
  it("fila vazia: sai direto, sem diálogo", async () => {
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));

    await waitFor(() => expect(logout).toHaveBeenCalledWith(false));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("'Sair de todos' com fila vazia também sai direto, propagando todos=true", async () => {
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair de todos" }));

    await waitFor(() => expect(logout).toHaveBeenCalledWith(true));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("com pendências: abre o diálogo com a quantidade e NÃO sai", async () => {
    await pend("/variaveis");
    await pend("/entradas");
    const dialogo = await abrirDialogo();

    expect(dialogo.getAttribute("aria-label")).toBe("Alterações não enviadas");
    expect(dialogo.textContent).toContain("2 alterações que ainda não chegaram ao servidor");
    expect(logout).not.toHaveBeenCalled();
    for (const nome of ["Sincronizar agora", "Sair e descartar", "Cancelar"]) {
      expect(screen.getByRole("button", { name: nome })).toBeTruthy();
    }
  });

  it("Cancelar e Esc fecham o diálogo sem sair e sem tocar na fila", async () => {
    await pend("/variaveis");
    await abrirDialogo();

    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await screen.findByRole("dialog");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();

    expect(logout).not.toHaveBeenCalled();
    expect(await listarFila()).toHaveLength(1);
  });

  it("'Sair e descartar' faz o logout (que apaga a fila), respeitando 'todos'", async () => {
    await pend("/variaveis");
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair de todos" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sair e descartar" }));

    await waitFor(() => expect(logout).toHaveBeenCalledWith(true));
    expect(sincronizar).not.toHaveBeenCalled();
  });

  it("'Sair e descartar' com logout falhando: mostra o erro e reabilita os botões", async () => {
    await pend("/variaveis");
    vi.mocked(logout).mockRejectedValue(new Error("disco cheio"));
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sair e descartar" }));

    expect((await screen.findByRole("alert")).textContent).toContain("disco cheio");
    expect((screen.getByRole("button", { name: "Sair e descartar" }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("Sincronizar agora", () => {
  it("com sucesso: esvazia a fila e faz UM logout; os botões ficam travados", async () => {
    await pend("/variaveis");
    await pend("/entradas");
    vi.mocked(sincronizar).mockImplementation(async () => {
      for (const i of await listarFila()) await removerItem(i.id);
      return resultado({ aplicados: 2 });
    });
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    await waitFor(() => expect(logout).toHaveBeenCalledWith(false));
    expect(logout).toHaveBeenCalledTimes(1);
    expect(sincronizar).toHaveBeenCalledTimes(1);
    for (const b of screen.getAllByRole("button")) {
      if (b.textContent === "Sair agora" || b.textContent === "Cancelar") expect((b as HTMLButtonElement).disabled).toBe(true);
    }
  });

  it("sem conexão: volta ao diálogo com o motivo e não sai", async () => {
    await pend("/variaveis");
    vi.mocked(sincronizar).mockImplementation(async () => { definirOffline(true); return resultado({ parouPorRede: true }); });
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    expect((await screen.findByRole("alert")).textContent).toContain("Sem conexão");
    expect((screen.getByRole("button", { name: "Sincronizar agora" }) as HTMLButtonElement).disabled).toBe(false);
    expect(logout).not.toHaveBeenCalled();
    expect(await listarFila()).toHaveLength(1);
  });

  it("sessão expirada no replay: diz que nada foi perdido e não sai", async () => {
    await pend("/variaveis");
    vi.mocked(sincronizar).mockResolvedValue(resultado({ precisaLogin: true }));
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    const texto = (await screen.findByRole("alert")).textContent ?? "";
    expect(texto).toContain("sessão expirou");
    expect(texto).toContain("Nada foi perdido");
    expect(logout).not.toHaveBeenCalled();
  });

  it("termina em conflito: mostra o conflito e não sai", async () => {
    const item = await pend("/variaveis/7");
    vi.mocked(sincronizar).mockImplementation(async () => {
      await marcarConflito(item.id, "versão antiga");
      return resultado({ conflitos: 1 });
    });
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    expect((await screen.findByRole("alert")).textContent).toContain("1 edição em conflito");
    // Sem pendentes não há o que sincronizar: só resta descartar ou cancelar.
    expect(screen.queryByRole("button", { name: "Sincronizar agora" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();
  });

  it.each([400, 422])("servidor recusa com %i: NÃO sai sozinho e informa a contagem", async (status) => {
    const a = await pend("/variaveis");
    const b = await pend("/entradas");
    vi.mocked(sincronizar).mockImplementation(async () => {
      await marcarPermanente(a.id, `HTTP ${status}`);
      await marcarPermanente(b.id, `HTTP ${status}`);
      return resultado({ erros: 2 });
    });
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    expect((await screen.findByRole("alert")).textContent).toContain("2 alterações foram recusadas pelo servidor");
    expect(logout).not.toHaveBeenCalled();
    expect(await listarFila()).toHaveLength(2);
    // A escolha segue com o dono.
    expect(screen.getByRole("button", { name: "Sair e descartar" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeTruthy();
  });

  it("lança erro: mostra a mensagem e não sai", async () => {
    await pend("/variaveis");
    vi.mocked(sincronizar).mockRejectedValue(new Error("Falha inesperada"));
    await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    expect((await screen.findByRole("alert")).textContent).toContain("Falha inesperada");
    expect(logout).not.toHaveBeenCalled();
  });

  it("durante o replay o foco fica dentro do diálogo (não escapa para o fundo)", async () => {
    await pend("/variaveis");
    let liberar!: (r: Resultado) => void;
    vi.mocked(sincronizar).mockReturnValue(new Promise<Resultado>((r) => { liberar = r; }));
    const dialogo = await abrirDialogo();
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }));

    await waitFor(() => expect((screen.getByRole("button", { name: "Sincronizando…" }) as HTMLButtonElement).disabled).toBe(true));
    expect(dialogo.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(document.body);

    await act(async () => { liberar(resultado({ parouPorRede: true })); });
  });
});

describe("itens que seriam perdidos sem aviso", () => {
  it("fila só com itens recusados (permanente) abre o diálogo e NÃO sai", async () => {
    const item = await pend("/variaveis");
    await marcarPermanente(item.id, "HTTP 422");
    const dialogo = await abrirDialogo();

    expect(dialogo.textContent).toContain("1 alteração foi recusada pelo servidor");
    expect(screen.queryByRole("button", { name: "Sincronizar agora" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();
  });

  it("só conflitos na fila também avisam, sem oferecer sincronizar", async () => {
    const item = await pend("/variaveis/7");
    await marcarConflito(item.id, "versão antiga");
    const dialogo = await abrirDialogo();

    expect(dialogo.textContent).toContain("1 edição em conflito");
    expect(screen.queryByRole("button", { name: "Sincronizar agora" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();
  });
});

describe("fila zera com o diálogo aberto", () => {
  it("mostra 'Tudo sincronizado' com 'Sair agora' (nunca texto vazio) e sai ao confirmar", async () => {
    const item = await pend("/variaveis");
    await abrirDialogo();

    // Volta a conexão e o replay de fundo esvazia a fila.
    await removerItem(item.id);
    await act(async () => { await atualizarContadores(); });

    const dialogo = await screen.findByRole("dialog", { name: "Tudo sincronizado" });
    expect(dialogo.textContent).not.toMatch(/Você tem\s*\./);
    expect(screen.queryByRole("button", { name: "Sair e descartar" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Sair agora" }));
    await waitFor(() => expect(logout).toHaveBeenCalledWith(false));
  });
});
