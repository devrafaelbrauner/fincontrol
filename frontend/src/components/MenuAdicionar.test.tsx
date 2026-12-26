// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MenuAdicionar from "./MenuAdicionar";

const aoFechar = vi.fn();
const aoLembrete = vi.fn();
const aoTransacao = vi.fn();

beforeEach(() => {
  vi.resetAllMocks();
  render(<MenuAdicionar aberto aoFechar={aoFechar} aoLembrete={aoLembrete} aoTransacao={aoTransacao} />);
});
afterEach(cleanup);

describe("MenuAdicionar", () => {
  it("mostra Lembrete e Transação", () => {
    expect(screen.getByRole("dialog", { name: "Adicionar" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Lembrete" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Transação" })).toBeTruthy();
  });

  it("Lembrete chama só o seu retorno e fecha o menu", async () => {
    await userEvent.click(screen.getByRole("button", { name: "Lembrete" }));
    expect(aoLembrete).toHaveBeenCalledTimes(1);
    expect(aoTransacao).not.toHaveBeenCalled();
    expect(aoFechar).toHaveBeenCalledTimes(1);
  });

  it("Transação chama só o seu retorno e fecha o menu", async () => {
    await userEvent.click(screen.getByRole("button", { name: "Transação" }));
    expect(aoTransacao).toHaveBeenCalledTimes(1);
    expect(aoLembrete).not.toHaveBeenCalled();
    expect(aoFechar).toHaveBeenCalledTimes(1);
  });

  it("Esc fecha sem escolher nada", async () => {
    await userEvent.keyboard("{Escape}");
    expect(aoFechar).toHaveBeenCalledTimes(1);
    expect(aoLembrete).not.toHaveBeenCalled();
    expect(aoTransacao).not.toHaveBeenCalled();
  });
});
