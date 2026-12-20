import { beforeEach, describe, expect, it, vi } from "vitest";

const { abrirAnexo } = vi.hoisted(() => ({ abrirAnexo: vi.fn() }));
vi.mock("@capacitor/core", () => ({
  Capacitor: { registerPlugin: () => ({ abrirAnexo }) },
}));

import { abrirAnexoNaCasca, mensagemDaAberturaDoAnexo } from "./cascaAndroid";

beforeEach(() => { abrirAnexo.mockReset(); });

/** Como o Capacitor entrega o `call.reject(codigo, codigo)` do Kotlin. */
function recusa(codigo: string) {
  return Object.assign(new Error(codigo), { code: codigo });
}

describe("abrirAnexoNaCasca", () => {
  it("sem app para o tipo (`sem_app`): rejeita com a orientação legível, não o código", async () => {
    abrirAnexo.mockRejectedValue(recusa("sem_app"));

    const erro = await abrirAnexoNaCasca("uploads/a.pdf").then(() => null, (e: unknown) => e);

    expect(erro).toBeInstanceOf(Error);
    expect((erro as Error).message).toContain("Instale um leitor de PDF");
    expect((erro as Error).message).not.toContain("sem_app");
  });

  it("entrega o caminho à casca e resolve quando ela abre", async () => {
    abrirAnexo.mockResolvedValue(undefined);

    await expect(abrirAnexoNaCasca("uploads/a.pdf")).resolves.toBeUndefined();
    expect(abrirAnexo).toHaveBeenCalledWith({ caminho: "uploads/a.pdf" });
  });
});

describe("mensagemDaAberturaDoAnexo", () => {
  it("cada código conhecido tem texto próprio", () => {
    const textos = ["sem_app", "caminho_invalido", "tipo_invalido"].map((c) => mensagemDaAberturaDoAnexo(recusa(c)));
    expect(new Set(textos).size).toBe(3);
  });

  it("lê o código também da mensagem, e cai no texto padrão para o resto", () => {
    expect(mensagemDaAberturaDoAnexo(new Error("sem_app"))).toBe(mensagemDaAberturaDoAnexo(recusa("sem_app")));
    expect(mensagemDaAberturaDoAnexo(recusa("sem_tela"))).toBe("Não foi possível abrir o anexo.");
    expect(mensagemDaAberturaDoAnexo(recusa("constructor"))).toBe("Não foi possível abrir o anexo.");
    expect(mensagemDaAberturaDoAnexo(undefined)).toBe("Não foi possível abrir o anexo.");
  });
});
