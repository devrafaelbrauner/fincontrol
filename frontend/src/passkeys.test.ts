// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cadastrarPasskey } from "./passkeys";

const m = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("./api", () => ({ api: m.api, aplicarSessao: async () => {} }));

afterEach(() => vi.unstubAllGlobals());

describe("cadastrarPasskey", () => {
  it("envia a prova do dono no begin", async () => {
    vi.stubGlobal("navigator", { credentials: { create: async () => null, get: async () => null } });
    m.api.mockResolvedValue({ token: "t", opcoes: { challenge: "AA", user: { id: "AA" } } });
    await expect(cadastrarPasskey("Mac", { senha: "senha-de-teste", codigo_totp: "123456" })).rejects.toThrow("cancelado");
    expect(m.api).toHaveBeenCalledWith("/auth/webauthn/register/begin", {
      method: "POST", body: JSON.stringify({ nome: "Mac", senha: "senha-de-teste", codigo_totp: "123456" }),
    });
  });
});
