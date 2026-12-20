// @vitest-environment jsdom
import { act, cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import ReactDOM from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LIMITE_RESUME_MS, marcarLoginPorSenha } from "./bloqueio";

/** O boot de main.tsx roda ao importar o módulo: `bootar` reimporta do zero,
 *  num aparelho nativo com biometria e um App de mentira ("app"). */
const m = vi.hoisted(() => ({
  isDesktopLocal: vi.fn(() => false),
  isBackendLocal: vi.fn(() => false),
  temSessao: vi.fn(() => false),
  limparSessao: vi.fn(async (_opcoes?: { preservarFila?: boolean }) => {}),
  // O backend embutido já nasce `pronto`; o espião conta quem passou pelo boot local.
  observarBackend: vi.fn(async (aoMudar: (e: { estado: "pronto" }) => void) => {
    aoMudar({ estado: "pronto" });
    return () => {};
  }),
}));

vi.mock("./plataforma", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  isDesktopLocal: m.isDesktopLocal,
  isBackendLocal: m.isBackendLocal,
  isNativo: () => true,
}));
vi.mock("./sessao", () => ({ carregarSessao: async () => {}, limparSessao: m.limparSessao, temSessao: m.temSessao }));
vi.mock("./servidor", () => ({ carregarServidor: async () => {}, temApiBase: () => true }));
vi.mock("./nativo/biometria", () => ({
  biometriaDisponivel: async () => true,
  // O prompt fica pendente: a tela de bloqueio não sai do lugar.
  autenticarBiometrico: () => new Promise<boolean>(() => {}),
}));
vi.mock("./backendLocal", () => ({
  abrirPastaDeDados: async () => {},
  baseLocal: () => null,
  observarBackend: m.observarBackend,
  reiniciar: async () => {},
}));
vi.mock("./offline/estadoOffline", () => ({ atualizarContadores: async () => {}, definirOffline: () => {} }));
vi.mock("./estado", () => ({ EstadoProvider: ({ children }: { children: ReactNode }) => children }));
vi.mock("./api", () => ({ sincronizar: async () => {} }));
vi.mock("./App", () => ({ default: () => "app" }));

// Mesma fixture de pages/Login.test.tsx (convenção do repo: fixtures inline por arquivo).
const MARCA = "fincontrol.login_por_senha";

type Plataforma = "servidor" | "desktop" | "android";

/** Os predicados de `plataforma` como cada build responde: só o desktop é
 *  `isDesktopLocal`; desktop e APK Android `local` são `isBackendLocal` (boot pela
 *  TelaBackend, o `iniciarLocal` do main.tsx); web, iOS e APK `nuvem` falam com o servidor. */
// Cópia de `emPlataforma` de pages/Login.test.tsx.
function emPlataforma(p: Plataforma) {
  m.isDesktopLocal.mockReturnValue(p === "desktop");
  m.isBackendLocal.mockReturnValue(p !== "servidor");
}

// As raízes que main.tsx cria são desmontadas no afterEach: a Raiz (e os
// listeners dela) de um boot anterior não reage aos eventos do caso seguinte.
const criarRoot = vi.spyOn(ReactDOM, "createRoot");

// Import dinâmico de propósito: main.tsx inicia o app ao ser importado, e cada
// teste precisa de um boot novo (um import estático rodaria uma vez só).
async function bootar(p: Plataforma) {
  emPlataforma(p);
  document.body.innerHTML = '<div id="root"></div>';
  vi.resetModules();
  await act(async () => { await import("./main"); });
}

function visibilidade(estado: DocumentVisibilityState) {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => estado });
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
}

/** As saídas do Login navegam com `window.location.href = "/"`: aqui isso só
 *  registra para onde foi e se a marca já estava gravada naquele instante. */
// Cópia de `capturarNavegacao` de pages/Login.test.tsx.
function capturarNavegacao() {
  const idas: { para: string; marca: string | null }[] = [];
  vi.stubGlobal("location", {
    set href(para: string) { idas.push({ para, marca: sessionStorage.getItem(MARCA) }); },
  });
  return idas;
}

afterEach(() => {
  cleanup();
  act(() => { for (const r of criarRoot.mock.results) if (r.type === "return") r.value.unmount(); });
  criarRoot.mockClear();
  m.observarBackend.mockClear();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  Reflect.deleteProperty(document, "visibilityState");
  vi.useRealTimers();
});

describe.each([
  { plataforma: "servidor", local: false },
  { plataforma: "desktop", local: true },
  { plataforma: "android", local: true },
] as const)("boot $plataforma: a abertura passa pela decisão da carga", ({ plataforma, local }) => {
  it("com sessão e biometria, tranca", async () => {
    m.temSessao.mockReturnValue(true);
    await bootar(plataforma);
    expect(screen.getByText("FinControl bloqueado")).toBeTruthy();
    // Modo local: o boot passou pelo `iniciarLocal` (TelaBackend → `pronto`), não pelo do servidor.
    expect(m.observarBackend).toHaveBeenCalledTimes(local ? 1 : 0);
  });

  it("\"Entrar com senha\" na tela de bloqueio vai ao login e preserva a fila offline", async () => {
    m.temSessao.mockReturnValue(true);
    m.limparSessao.mockClear();
    const idas = capturarNavegacao();
    await bootar(plataforma);

    fireEvent.click(screen.getByRole("button", { name: "Entrar com senha" }));

    await waitFor(() => expect(idas).toEqual([{ para: "/login", marca: null }]));
    expect(m.limparSessao).toHaveBeenCalledWith({ preservarFila: true });
  });

  it("logo depois de um login por senha, abre sem trancar e consome a marca", async () => {
    m.temSessao.mockReturnValue(true);
    marcarLoginPorSenha();
    await bootar(plataforma);
    expect(screen.getByText("app")).toBeTruthy();
    expect(sessionStorage.getItem(MARCA)).toBeNull();
    expect(m.observarBackend).toHaveBeenCalledTimes(local ? 1 : 0);
  });
});

describe("resume depois do cadastro no Android local (sessão aberta com o app já montado)", () => {
  it("antes do cadastro (sem sessão), voltar depois de 5 min escondido não tranca", async () => {
    m.temSessao.mockReturnValue(false);
    await bootar("android");
    const t0 = Date.now();
    vi.setSystemTime(t0);
    visibilidade("hidden");
    vi.setSystemTime(t0 + LIMITE_RESUME_MS);
    visibilidade("visible");
    expect(screen.getByText("app")).toBeTruthy();
  });

  it("voltar depois de 5 min escondido pede a biometria; antes disso, não", async () => {
    m.temSessao.mockReturnValue(false); // abriu no cadastro, sem sessão
    await bootar("android");
    expect(screen.getByText("app")).toBeTruthy();

    m.temSessao.mockReturnValue(true); // o cadastro abriu a sessão: tela do MFA
    const t0 = Date.now();
    vi.setSystemTime(t0);
    visibilidade("hidden"); // foi ao app autenticador e voltou antes do limite
    vi.setSystemTime(t0 + LIMITE_RESUME_MS - 1);
    visibilidade("visible");
    expect(screen.getByText("app")).toBeTruthy();

    visibilidade("hidden"); // esquecido no fundo
    vi.setSystemTime(t0 + 2 * LIMITE_RESUME_MS);
    visibilidade("visible");
    expect(screen.getByText("FinControl bloqueado")).toBeTruthy();
  });
});
