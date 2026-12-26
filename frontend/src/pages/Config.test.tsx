// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Config from "./Config";

const m = vi.hoisted(() => ({
  mfa: vi.fn(async (): Promise<{ ativo: boolean }> => ({ ativo: true })),
  cadastrarPasskey: vi.fn(async (): Promise<void> => {}),
  mfaAlterar: vi.fn(async () => ({ ativo: true, sessoesEncerradas: false })),
  lista: vi.fn((): unknown[] => []),
  api: vi.fn(),
}));

vi.mock("../api", () => ({
  api: async (caminho: string, opcoes?: RequestInit) => {
    m.api(caminho, opcoes);
    if (caminho === "/auth/mfa/iniciar") return { secret: "SEGREDO", otpauth_uri: "otpauth://totp/x?secret=SEGREDO" };
    if (caminho === "/auth/mfa") return m.mfa();
    if (caminho === "/auth/webauthn/credenciais") return m.lista();
    if (caminho === "/ia/config") return { configurada: false, modelo: "modelo-teste" };
    return { habilitado: false, vapid_public: null, inscritos: 0, hora_lembrete: 8 };
  },
  mfaAlterar: m.mfaAlterar,
}));
vi.mock("../passkeys", () => ({ cadastrarPasskey: m.cadastrarPasskey }));
vi.mock("qrcode", () => ({ default: { toDataURL: async () => "data:image/png;base64," } }));
vi.mock("../components/AvisoSair", () => ({ useSairComAviso: () => ({ sair: () => {}, dialogo: null }) }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
  m.mfa.mockResolvedValue({ ativo: true });
  m.lista.mockReturnValue([]);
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

describe("ativar MFA em Configurações", () => {
  it("pede a senha atual, usa nas duas etapas e limpa depois", async () => {
    m.mfa.mockResolvedValue({ ativo: false });
    render(<Config />);
    const senha = (await screen.findByLabelText("Senha atual (para ativar)")) as HTMLInputElement;
    expect(senha.type).toBe("password");
    expect(senha.required).toBe(true);
    expect(senha.autocomplete).toBe("current-password");
    fireEvent.change(senha, { target: { value: "senha-de-teste" } });
    fireEvent.click(screen.getByRole("button", { name: "Ativar MFA" }));
    fireEvent.change(await screen.findByLabelText("Código do app"), { target: { value: "123456" } });
    expect(m.api).toHaveBeenCalledWith("/auth/mfa/iniciar", { method: "POST", body: JSON.stringify({ senha: "senha-de-teste" }) });
    fireEvent.click(screen.getByRole("button", { name: "Confirmar e ativar" }));
    await screen.findByText(/MFA ativado/);
    expect(m.mfaAlterar).toHaveBeenCalledWith("confirmar", "123456", "senha-de-teste");
    expect((screen.getByLabelText("Senha atual (para desativar)") as HTMLInputElement).value).toBe("");
  });
});

describe("remover passkey em Configurações", () => {
  const abrir = async () => {
    m.lista.mockReturnValue([{ id: "abc", nome: "Mac", criado_em: "2026-01-01", ultimo_uso_em: null }]);
    render(<Config />);
    fireEvent.click(await screen.findByRole("button", { name: "remover" }));
  };
  const senha = () => screen.getByLabelText("Senha atual (para remover)") as HTMLInputElement;
  const codigo = () => screen.getByLabelText("Código do app (para remover)") as HTMLInputElement;
  const remocoes = () => m.api.mock.calls.filter(([, o]) => (o as RequestInit | undefined)?.method === "DELETE");
  const preencher = () => {
    fireEvent.change(senha(), { target: { value: "senha-de-teste" } });
    fireEvent.change(codigo(), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Remover passkey" }));
  };

  it("pede senha e código, confirma e manda a prova no DELETE", async () => {
    const confirmar = vi.fn(() => true);
    vi.stubGlobal("confirm", confirmar);
    await abrir();
    await screen.findByText(/o login exige o código/);
    expect(codigo().required).toBe(true);
    preencher();
    await waitFor(() => expect(screen.queryByLabelText("Senha atual (para remover)")).toBeNull());
    expect(confirmar).toHaveBeenCalledOnce();
    expect(remocoes()).toEqual([["/auth/webauthn/credenciais/abc",
      { method: "DELETE", body: JSON.stringify({ senha: "senha-de-teste", codigo_totp: "123456" }) }]]);
  });

  it("sem a confirmação não apaga", async () => {
    vi.stubGlobal("confirm", () => false);
    await abrir();
    preencher();
    expect(remocoes()).toEqual([]);
  });

  it("na recusa mostra o motivo e limpa os segredos", async () => {
    vi.stubGlobal("confirm", () => true);
    await abrir();
    m.api.mockImplementationOnce(() => { throw new Error("Senha atual incorreta"); });
    preencher();
    await screen.findByText("Senha atual incorreta");
    expect(senha().value).toBe("");
    expect(codigo().value).toBe("");
  });
});
