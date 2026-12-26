// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Login from "./Login";

const m = vi.hoisted(() => ({
  isDesktopLocal: vi.fn(() => false),
  isBackendLocal: vi.fn(() => false),
  contaConfigurada: vi.fn(async (): Promise<boolean | null> => true),
  entrarComPasskey: vi.fn(async (): Promise<void> => {}),
  cadastrarPasskey: vi.fn(async (): Promise<void> => {}),
  api: vi.fn(),
}));

vi.mock("../plataforma", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  isDesktopLocal: m.isDesktopLocal,
  isBackendLocal: m.isBackendLocal,
}));
vi.mock("../api", () => ({
  contaConfigurada: m.contaConfigurada,
  login: async () => {},
  cadastrar: async () => {},
  api: async (caminho: string, opcoes?: RequestInit) => {
    m.api(caminho, opcoes);
    return caminho === "/auth/mfa/iniciar" ? { secret: "SEGREDO", otpauth_uri: "otpauth://totp/FinControl?secret=SEGREDO" } : {};
  },
}));
vi.mock("../passkeys", () => ({ entrarComPasskey: m.entrarComPasskey, cadastrarPasskey: m.cadastrarPasskey }));
vi.mock("qrcode", () => ({ default: { toDataURL: async () => "data:image/png;base64," } }));

// Mesma fixture de main.test.tsx (convenção do repo: fixtures inline por arquivo).
const MARCA = "fincontrol.login_por_senha";

type Plataforma = "servidor" | "desktop" | "android";

/** Os predicados de `plataforma` como cada build responde: só o desktop é
 *  `isDesktopLocal`; desktop e APK Android `local` são `isBackendLocal` (boot pela
 *  TelaBackend, o `iniciarLocal` do main.tsx); web, iOS e APK `nuvem` falam com o servidor. */
// Cópia de `emPlataforma` de main.test.tsx.
function emPlataforma(p: Plataforma) {
  m.isDesktopLocal.mockReturnValue(p === "desktop");
  m.isBackendLocal.mockReturnValue(p !== "servidor");
}

/** As saídas do Login navegam com `window.location.href = "/"`: aqui isso só
 *  registra para onde foi e se a marca já estava gravada naquele instante. */
// Cópia de `capturarNavegacao` de main.test.tsx.
function capturarNavegacao() {
  const idas: { para: string; marca: string | null }[] = [];
  vi.stubGlobal("location", {
    set href(para: string) { idas.push({ para, marca: sessionStorage.getItem(MARCA) }); },
  });
  return idas;
}

async function criarConta() {
  fireEvent.change(await screen.findByLabelText("Nome"), { target: { value: "Eu" } });
  fireEvent.change(screen.getByLabelText("E-mail"), { target: { value: "eu@exemplo.com" } });
  fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "senha-forte-123!" } });
  fireEvent.change(screen.getByLabelText("Confirmar senha"), { target: { value: "senha-forte-123!" } });
  fireEvent.click(screen.getByRole("button", { name: "Criar conta" }));
  await screen.findByText("Proteja sua conta");
}

afterEach(() => {
  m.entrarComPasskey.mockReset();
  m.entrarComPasskey.mockResolvedValue(undefined);
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("saídas do Login por senha: a marca é gravada antes de navegar", () => {
  it("login", async () => {
    emPlataforma("desktop");
    m.contaConfigurada.mockResolvedValue(true);
    const idas = capturarNavegacao();
    render(<Login />);
    fireEvent.change(await screen.findByLabelText("E-mail"), { target: { value: "eu@exemplo.com" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "senha-certa" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => expect(idas).toEqual([{ para: "/", marca: expect.any(String) }]));
  });

  it("cadastro e confirmação do MFA", async () => {
    emPlataforma("desktop");
    m.contaConfigurada.mockResolvedValue(false);
    const idas = capturarNavegacao();
    render(<Login />);
    await criarConta();
    fireEvent.change(screen.getByLabelText("Código do app autenticador"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Ativar MFA e entrar" }));
    await waitFor(() => expect(idas).toEqual([{ para: "/", marca: expect.any(String) }]));
  });

  it("cadastro e \"Pular por enquanto\"", async () => {
    emPlataforma("desktop");
    m.contaConfigurada.mockResolvedValue(false);
    const idas = capturarNavegacao();
    render(<Login />);
    await criarConta();
    fireEvent.click(screen.getByRole("button", { name: "Pular por enquanto" }));
    expect(idas).toEqual([{ para: "/", marca: expect.any(String) }]);
  });
});

describe("login sem depender de booleanos de passkey", () => {
  it("servidor: formulário de senha e botão de passkey, sem consultar status", async () => {
    emPlataforma("servidor");
    m.contaConfigurada.mockResolvedValue(true);
    render(<Login />);
    expect(await screen.findByLabelText("Senha")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Entrar com passkey" })).toBeTruthy();
    expect(m.entrarComPasskey).not.toHaveBeenCalled();
  });

  it("clicar em Entrar com passkey chama entrarComPasskey; falha mostra o erro e mantém a senha", async () => {
    emPlataforma("servidor");
    m.contaConfigurada.mockResolvedValue(true);
    m.entrarComPasskey.mockRejectedValue(new Error("Passkey desconhecida"));
    render(<Login />);
    fireEvent.click(await screen.findByRole("button", { name: "Entrar com passkey" }));
    expect(await screen.findByText("Passkey desconhecida")).toBeTruthy();
    expect(m.entrarComPasskey).toHaveBeenCalledTimes(1);
    expect(screen.getByLabelText("Senha")).toBeTruthy();
  });

  it.each(["desktop", "android"] as const)("%s (modo local): senha, sem botão de passkey", async (plataforma) => {
    emPlataforma(plataforma);
    m.contaConfigurada.mockResolvedValue(true);
    render(<Login />);
    expect(await screen.findByLabelText("Senha")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Entrar com passkey" })).toBeNull();
  });

  it("conta indisponível (null) abre o login mantendo o link Criar conta; true o esconde", async () => {
    emPlataforma("servidor");
    m.contaConfigurada.mockResolvedValue(null);
    render(<Login />);
    expect(await screen.findByText("Criar conta")).toBeTruthy();
    cleanup();
    m.contaConfigurada.mockResolvedValue(true);
    render(<Login />);
    await screen.findByLabelText("Senha");
    expect(screen.queryByText("Criar conta")).toBeNull();
  });
});

describe.each([
  { plataforma: "servidor", onde: "no seu servidor", passkey: true },
  { plataforma: "desktop", onde: "neste computador", passkey: false },
  { plataforma: "android", onde: "neste aparelho", passkey: false },
] as const)("cadastro em $plataforma", ({ plataforma, onde, passkey }) => {
  it(`diz que os dados ficam ${onde} e só oferece passkey com servidor`, async () => {
    emPlataforma(plataforma);
    m.contaConfigurada.mockResolvedValue(false);
    render(<Login />);
    expect(await screen.findByText(`Primeiro acesso: os dados ficam só ${onde}.`)).toBeTruthy();
    await criarConta();
    expect(screen.queryByRole("button", { name: "Cadastrar passkey neste aparelho" }) !== null).toBe(passkey);
  });
});

describe("passkey logo após criar a conta", () => {
  it("manda a senha recém-criada como prova", async () => {
    emPlataforma("servidor");
    m.contaConfigurada.mockResolvedValueOnce(false);
    render(<Login />);
    await criarConta();
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar passkey neste aparelho" }));
    await waitFor(() => expect(m.cadastrarPasskey).toHaveBeenCalledWith("Este aparelho", { senha: "senha-forte-123!" }));
  });
});

describe("MFA logo após criar a conta", () => {
  it("manda a senha recém-criada em iniciar e confirmar", async () => {
    emPlataforma("servidor");
    capturarNavegacao();
    m.contaConfigurada.mockResolvedValueOnce(false);
    render(<Login />);
    await criarConta();
    expect(m.api).toHaveBeenCalledWith("/auth/mfa/iniciar", { method: "POST", body: JSON.stringify({ senha: "senha-forte-123!" }) });
    fireEvent.change(screen.getByLabelText("Código do app autenticador"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Ativar MFA e entrar" }));
    await waitFor(() => expect(m.api).toHaveBeenCalledWith("/auth/mfa/confirmar",
      { method: "POST", body: JSON.stringify({ codigo: "123456", senha: "senha-forte-123!" }) }));
  });
});
