// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Config from "./Config";

const m = vi.hoisted(() => ({
  mfa: vi.fn(async (): Promise<{ ativo: boolean }> => ({ ativo: true })),
  cadastrarPasskey: vi.fn(async (): Promise<void> => {}),
}));

vi.mock("../api", () => ({
  api: async (caminho: string) => {
    if (caminho === "/auth/mfa") return m.mfa();
    if (caminho === "/auth/webauthn/credenciais") return [];
    if (caminho === "/ia/config") return { configurada: false, modelo: "modelo-teste" };
    return { habilitado: false, vapid_public: null, inscritos: 0, hora_lembrete: 8 };
  },
  mfaAlterar: async () => ({}),
}));
vi.mock("../passkeys", () => ({ cadastrarPasskey: m.cadastrarPasskey }));
vi.mock("../components/AvisoSair", () => ({ useSairComAviso: () => ({ sair: () => {}, dialogo: null }) }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const campoSenha = () => screen.getByLabelText("Senha atual") as HTMLInputElement;
const campoCodigo = () => screen.getByLabelText("Código do app autenticador") as HTMLInputElement;
const enviar = () => fireEvent.click(screen.getByRole("button", { name: "Cadastrar passkey aqui" }));

describe("cadastro de passkey em Configurações", () => {
  it("manda senha e código e limpa os dois no sucesso", async () => {
    render(<Config />);
    await screen.findByText(/o login exige o código/);
    expect(campoSenha().autocomplete).toBe("current-password");
    expect(campoCodigo().autocomplete).toBe("one-time-code");
    expect(campoCodigo().required).toBe(true);
    fireEvent.change(campoSenha(), { target: { value: "senha-de-teste" } });
    fireEvent.change(campoCodigo(), { target: { value: "123456" } });
    enviar();
    await screen.findByText("Passkey cadastrada neste aparelho.");
    expect(m.cadastrarPasskey).toHaveBeenCalledWith(undefined, { senha: "senha-de-teste", codigo_totp: "123456" });
    expect(campoSenha().value).toBe("");
    expect(campoCodigo().value).toBe("");
  });

  it("limpa os segredos também na falha", async () => {
    m.cadastrarPasskey.mockRejectedValueOnce(new Error("Senha atual incorreta"));
    render(<Config />);
    await screen.findByText(/o login exige o código/);
    fireEvent.change(campoSenha(), { target: { value: "errada" } });
    fireEvent.change(campoCodigo(), { target: { value: "123456" } });
    enviar();
    await screen.findByText("Senha atual incorreta");
    expect(campoSenha().value).toBe("");
    expect(campoCodigo().value).toBe("");
  });

  it("sem MFA não pede código", async () => {
    m.mfa.mockResolvedValue({ ativo: false });
    render(<Config />);
    await screen.findByRole("button", { name: "Ativar MFA" });
    expect(screen.queryByLabelText("Código do app autenticador")).toBeNull();
    fireEvent.change(campoSenha(), { target: { value: "senha-de-teste" } });
    enviar();
    await waitFor(() => expect(m.cadastrarPasskey).toHaveBeenCalledWith(undefined, { senha: "senha-de-teste" }));
  });
});
