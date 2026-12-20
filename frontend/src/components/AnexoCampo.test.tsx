// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { abrirAnexo } = vi.hoisted(() => ({ abrirAnexo: vi.fn() }));
vi.mock("../api", () => ({ abrirAnexo, apiUpload: vi.fn() }));

import AnexoCampo from "./AnexoCampo";

afterEach(() => {
  cleanup();
  abrirAnexo.mockReset();
});

describe("AnexoCampo", () => {
  it("avisa o usuário quando o anexo não abre (ex.: aparelho sem leitor de PDF)", async () => {
    abrirAnexo.mockRejectedValue(new Error("Este aparelho não tem um app para abrir esse tipo de arquivo."));
    const { getByText, getByRole, queryByText } = render(<AnexoCampo anexoId={7} onChange={() => {}} />);

    await act(async () => { fireEvent.click(getByText("📎 ver anexo")); });

    expect(abrirAnexo).toHaveBeenCalledWith(7);
    expect(getByText(/Este aparelho não tem um app/)).toBeTruthy();

    // Remover o anexo leva o aviso junto.
    await act(async () => { fireEvent.click(getByRole("button", { name: "Remover anexo" })); });
    expect(queryByText(/Este aparelho não tem um app/)).toBeNull();
  });

  it("abrindo sem erro, não mostra aviso", async () => {
    abrirAnexo.mockResolvedValue(undefined);
    const { getByText, container } = render(<AnexoCampo anexoId={7} onChange={() => {}} />);

    await act(async () => { fireEvent.click(getByText("📎 ver anexo")); });

    expect(container.querySelector(".erro")).toBeNull();
  });
});
