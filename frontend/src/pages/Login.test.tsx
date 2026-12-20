// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Login from "./Login";

const m = vi.hoisted(() => ({
  isDesktopLocal: vi.fn(() => false),
  isBackendLocal: vi.fn(() => false),
  contaConfigurada: vi.fn(async (): Promise<boolean | null> => true),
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
  api: async (caminho: string) =>
    caminho === "/auth/mfa/iniciar" ? { secret: "SEGREDO", otpauth_uri: "otpauth://totp/FinControl?secret=SEGREDO" } : {},
}));
vi.mock("../passkeys", () => ({ entrarComPasskey: async () => {}, cadastrarPasskey: async () => {}, temPasskey: async () => false }));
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
