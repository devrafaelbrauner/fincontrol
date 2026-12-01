// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { logout, sincronizar } from "../api";
import { _definirArmazemParaTeste, armazemMemoria } from "../offline/banco";
import { atualizarContadores, definirOffline } from "../offline/estadoOffline";
import { enfileirar, listarFila, marcarConflito, removerItem } from "../offline/fila";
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

beforeEach(async () => {
  _definirArmazemParaTeste(armazemMemoria());
  definirOffline(false);
  await atualizarContadores();
  vi.mocked(logout).mockReset().mockResolvedValue(undefined);
  vi.mocked(sincronizar).mockReset().mockResolvedValue(undefined);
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
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));

    const dialogo = await screen.findByRole("dialog", { name: "Alterações não enviadas" });
    expect(dialogo.textContent).toContain("2 alterações que ainda não chegaram ao servidor");
    expect(logout).not.toHaveBeenCalled();
    for (const nome of ["Sincronizar agora", "Sair e descartar", "Cancelar"]) {
      expect(screen.getByRole("button", { name: nome })).toBeTruthy();
    }
  });

  it("Cancelar e Esc fecham o diálogo sem sair e sem tocar na fila", async () => {
    await pend("/variaveis");
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await screen.findByRole("dialog");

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

  it("Sincronizar agora com sucesso: esvazia a fila e segue o logout", async () => {
    await pend("/variaveis");
    await pend("/entradas");
    vi.mocked(sincronizar).mockImplementation(async () => {
      for (const i of await listarFila()) await removerItem(i.id);
    });
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sincronizar agora" }));

    await waitFor(() => expect(logout).toHaveBeenCalledWith(false));
    expect(sincronizar).toHaveBeenCalledTimes(1);
  });

  it("Sincronizar agora sem conexão: volta ao diálogo com o motivo e não sai", async () => {
    await pend("/variaveis");
    vi.mocked(sincronizar).mockImplementation(async () => { definirOffline(true); });
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sincronizar agora" }));

    const alerta = await screen.findByRole("alert");
    expect(alerta.textContent).toContain("Sem conexão");
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Sincronizar agora" }) as HTMLButtonElement).disabled).toBe(false);
    expect(logout).not.toHaveBeenCalled();
    expect(await listarFila()).toHaveLength(1);
  });

  it("Sincronizar agora que termina em conflito: mostra o conflito e não sai", async () => {
    const item = await pend("/variaveis/7");
    vi.mocked(sincronizar).mockImplementation(async () => { await marcarConflito(item.id, "versão antiga"); });
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sincronizar agora" }));

    const alerta = await screen.findByRole("alert");
    expect(alerta.textContent).toContain("1 edição ficou em conflito");
    // Sem pendentes não há o que sincronizar: só resta descartar ou cancelar.
    expect(screen.queryByRole("button", { name: "Sincronizar agora" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();
  });

  it("Sincronizar agora que lança erro: mostra a mensagem e não sai", async () => {
    await pend("/variaveis");
    vi.mocked(sincronizar).mockRejectedValue(new Error("Falha inesperada"));
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sincronizar agora" }));

    expect((await screen.findByRole("alert")).textContent).toContain("Falha inesperada");
    expect(logout).not.toHaveBeenCalled();
  });

  it("só conflitos na fila também avisam (seriam perdidos), sem oferecer sincronizar", async () => {
    const item = await pend("/variaveis/7");
    await marcarConflito(item.id, "versão antiga");
    render(<Tela />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));

    const dialogo = await screen.findByRole("dialog");
    expect(dialogo.textContent).toContain("1 edição em conflito");
    expect(screen.queryByRole("button", { name: "Sincronizar agora" })).toBeNull();
    expect(logout).not.toHaveBeenCalled();
  });
});
