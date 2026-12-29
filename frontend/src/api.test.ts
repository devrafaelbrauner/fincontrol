import { afterEach, beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import { invoke } from "@tauri-apps/api/core";
import { _reiniciarSincronizacaoParaTeste, abreviarBRL, abrirAnexo, api, cadastrar, competenciaAtual, contaConfigurada, hojeISO, isNativo, mensagemDeErro, mfaAlterar, paraCents, sincronizar } from "./api";
import { _definirBackendParaTeste } from "./backendLocal";
import { _definirCofreParaTeste } from "./nativo/cofre";
import { _definirArmazemParaTeste, armazemMemoria } from "./offline/banco";
import { enfileirar, listarFila } from "./offline/fila";
import { getRefresh, getToken, guardarRefresh, guardarToken } from "./sessao";

// Só o `invoke` é trocado; o `isTauri` real lê o global, que os testes do
// desktop ligam com `vi.stubGlobal("isTauri", true)`.
vi.mock("@tauri-apps/api/core", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  invoke: vi.fn(),
}));

describe("paraCents", () => {
  it("converte formatos brasileiros para centavos", () => {
    expect(paraCents("12,34")).toBe(1234);
    expect(paraCents("R$ 12,34")).toBe(1234);
    expect(paraCents("10")).toBe(1000);
    expect(paraCents("0,50")).toBe(50);
  });

  it("ponto em grupos de 3 é milhar, não decimal", () => {
    // Num campo de limite mensal, "1.500" é mil e quinhentos — tratá-lo como
    // R$ 1,50 criava um orçamento minúsculo que estourava (e notificava) na hora.
    expect(paraCents("1.500")).toBe(150_000);
    expect(paraCents("12.345")).toBe(1_234_500);
    expect(paraCents("R$ 1.234,56")).toBe(123_456);
    // Ponto fora do padrão de milhar continua decimal:
    expect(paraCents("1.50")).toBe(150);
  });

  it("aceita ponto como separador decimal", () => {
    expect(paraCents("12.34")).toBe(1234);
  });

  it("retorna NaN para entrada vazia ou sem número", () => {
    expect(paraCents("")).toBeNaN();
    expect(paraCents("abc")).toBeNaN();
  });
});

describe("datas locais", () => {
  it("hojeISO usa a data local, não UTC", () => {
    const d = new Date();
    const esperado = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    expect(hojeISO()).toBe(esperado);
  });

  it("competenciaAtual é o prefixo YYYY-MM de hojeISO", () => {
    expect(competenciaAtual()).toBe(hojeISO().slice(0, 7));
    expect(competenciaAtual()).toMatch(/^\d{4}-\d{2}$/);
  });
});

describe("contaConfigurada", () => {
  afterEach(() => vi.unstubAllGlobals());

  const respondeCom = (corpo: unknown, ok = true, status = 200) =>
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok, status, json: async () => corpo, statusText: "",
    }));

  it("devolve o que o servidor afirmou", async () => {
    respondeCom({ configurado: true });
    expect(await contaConfigurada()).toBe(true);
    respondeCom({ configurado: false });
    expect(await contaConfigurada()).toBe(false);
  });

  it("devolve null quando não deu para saber, e não `true`", async () => {
    // `true` esconderia o link de cadastro: primeiro acesso com o backend ainda
    // subindo (502 do Caddy) ficaria sem conta para entrar e sem como criar.
    respondeCom(null, false, 502);
    expect(await contaConfigurada()).toBeNull();

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("rede fora")));
    expect(await contaConfigurada()).toBeNull();
  });
});

describe("erros de auth", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("carregam o status HTTP, não só a mensagem", async () => {
    // O tratamento do 409 no cadastro depende disto: casar substring do `detail`
    // em português quebraria em silêncio se o texto do backend mudasse.
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 409, statusText: "Conflict",
      json: async () => ({ detail: "Conta já configurada — use a tela de login" }),
    }));

    const erro = await cadastrar({ nome: "R", telefone: "", email: "a@b.c", senha: "Abc12@" })
      .then(() => null, (e) => e as Error & { status?: number });

    expect(erro?.status).toBe(409);
  });
});

describe("troca/desativação do 2FA reemite a sessão deste aparelho", () => {
  afterEach(async () => { vi.unstubAllGlobals(); await guardarToken(null); });

  it("web: aplica o token novo da resposta e não vai ao login nem renova", async () => {
    await guardarToken("access-velho");
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ ativo: false, token: "access-novo", sessoes_encerradas: true }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);

    const r = await mfaAlterar("desativar", "123456");

    expect(r).toEqual({ ativo: false, sessoesEncerradas: true });
    expect(getToken()).toBe("access-novo");
    expect(fetchMock).toHaveBeenCalledTimes(1); // sem /refresh: a sessão nova já veio na resposta
    expect(fetchMock.mock.calls[0][0]).toContain("/api/auth/mfa/desativar");
  });

  it("desativar com senha envia {codigo, senha}; sem senha envia só {codigo}", async () => {
    await guardarToken("access-velho");
    const fetchMock = vi.fn().mockImplementation(async () => new Response(
      JSON.stringify({ ativo: false, token: "access-novo", sessoes_encerradas: true }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);

    await mfaAlterar("desativar", "123456", "minha-senha");
    expect(JSON.parse(String(fetchMock.mock.calls[0][1].body))).toEqual({ codigo: "123456", senha: "minha-senha" });

    await mfaAlterar("confirmar", "654321");
    expect(JSON.parse(String(fetchMock.mock.calls[1][1].body))).toEqual({ codigo: "654321" });
  });

  it("primeira ativação (resposta sem token) mantém o token e não avisa de sessões encerradas", async () => {
    await guardarToken("access-atual");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ ativo: true }), { status: 200, headers: { "Content-Type": "application/json" } },
    )));

    expect(await mfaAlterar("confirmar", "123456")).toEqual({ ativo: true, sessoesEncerradas: false });
    expect(getToken()).toBe("access-atual");
  });

  it("resposta sem token (servidor não reconheceu a sessão): limpa a sessão e vai ao login", async () => {
    await guardarToken("access-roubado");
    const janela = { location: { href: "/config" } };
    vi.stubGlobal("window", janela);
    vi.stubGlobal("localStorage", { removeItem: () => {}, setItem: () => {}, getItem: () => null });
    _definirArmazemParaTeste(armazemMemoria());
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ ativo: false, sessoes_encerradas: true }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    )));

    await mfaAlterar("desativar", "123456");

    expect(getToken()).toBeNull();
    expect(janela.location.href).toBe("/login");
    _definirArmazemParaTeste(null);
  });
});

describe("mensagemDeErro", () => {
  it("transforma a lista de erros de um 422 em texto legível", () => {
    // O FastAPI manda uma lista de campos num 422; jogá-la em `new Error`
    // rendia o toast "[object Object]", sem dizer qual campo foi recusado.
    const detail = [
      { type: "value_error", loc: ["body", "data"], msg: "Value error, Data deve estar no formato YYYY-MM-DD" },
    ];
    expect(mensagemDeErro(detail, "Erro")).toBe("data: Data deve estar no formato YYYY-MM-DD");
  });

  it("junta vários campos e ignora o prefixo 'body'", () => {
    const detail = [
      { loc: ["body", "prazo"], msg: "Value error, Data inválida" },
      { loc: ["body", "valor_cents"], msg: "Input should be greater than 0" },
    ];
    expect(mensagemDeErro(detail, "Erro")).toBe("prazo: Data inválida · valor_cents: Input should be greater than 0");
  });

  it("ignora também o prefixo 'query', dos filtros de data validados no schema", () => {
    // `GET /variaveis?de=15/08/2026` responde 422 com loc ["query", "de"];
    // sem tirar o prefixo, o toast diria "query.de: ..." — o "query" não
    // significa nada para quem está olhando o filtro na tela.
    const detail = [
      { loc: ["query", "de"], msg: "Value error, Data deve estar no formato YYYY-MM-DD (recebido: '15/08/2026')" },
    ];
    expect(mensagemDeErro(detail, "Erro")).toBe(
      "de: Data deve estar no formato YYYY-MM-DD (recebido: '15/08/2026')",
    );
  });

  it("deixa passar o `detail` string dos HTTPException e cai no fallback quando não dá para ler", () => {
    expect(mensagemDeErro("Lançamento não encontrado", "Erro")).toBe("Lançamento não encontrado");
    expect(mensagemDeErro(undefined, "Bad Request")).toBe("Bad Request");
    expect(mensagemDeErro([], "Bad Request")).toBe("Bad Request");
  });
});

describe("abreviarBRL", () => {
  it("abrevia milhar e milhão em pt-BR", () => {
    expect(abreviarBRL(120_000)).toBe("R$ 1,2 mil");
    expect(abreviarBRL(1_250_000)).toBe("R$ 12,5 mil");
    expect(abreviarBRL(150_000_000)).toBe("R$ 1,5 mi");
  });

  it("acima de 100 unidades, corta a casa decimal", () => {
    // "R$ 125,4 mil" não cabe melhor que "R$ 125 mil" e não informa mais nada:
    // num eixo, a ordem de grandeza é o que se lê.
    expect(abreviarBRL(12_540_000)).toBe("R$ 125 mil");
  });

  it("abaixo de mil, sai por extenso e sem centavos", () => {
    expect(abreviarBRL(95_000)).toBe("R$ 950");
    expect(abreviarBRL(0)).toBe("R$ 0");
  });

  it("sem moeda, para o eixo, onde ela já foi dita na linha de leitura", () => {
    // Medido na tela: com "R$", o rótulo "R$ 7,5 mil" não cabia na calha e
    // saía cortado pela borda do viewBox.
    expect(abreviarBRL(750_000, false)).toBe("7,5 mil");
    expect(abreviarBRL(0, false)).toBe("0");
    expect(abreviarBRL(-120_000, false)).toBe("-1,2 mil");
  });

  it("preserva o sinal", () => {
    // O eixo do fluxo desce abaixo do zero quando o saldo é negativo.
    expect(abreviarBRL(-120_000)).toBe("-R$ 1,2 mil");
    expect(abreviarBRL(-95_000)).toBe("-R$ 950");
  });
});

describe("isNativo", () => {
  // Este arquivo roda em node (sem DOM). O ramo Tauri (global `isTauri`) é
  // coberto em plataforma.test.ts; aqui vale o ramo Capacitor.
  afterEach(() => vi.unstubAllGlobals());

  it("Capacitor nativo dispara o caminho nativo (etapa 1 do plano)", async () => {
    // O throw de VITE_API_BASE ausente usa isNativo(): o cheque aqui é da
    // FUNÇÃO (o throw roda no import, com cache — reimportar não re-executa).
    const { Capacitor } = await import("@capacitor/core");
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(true);
    expect(isNativo()).toBe(true);
    vi.restoreAllMocks();
  });

  it("no web (sem Capacitor) não é nativo", async () => {
    const { Capacitor } = await import("@capacitor/core");
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(false);
    expect(isNativo()).toBe(false);
    vi.restoreAllMocks();
  });

  it("app nativo nunca pede credenciais: o backend não as concede às origens dos apps", async () => {
    const { Capacitor } = await import("@capacitor/core");
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(true);
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ configurado: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await contaConfigurada();

    expect((fetchMock.mock.calls[0] as [string, RequestInit])[1].credentials).toBe("omit");
    vi.restoreAllMocks();
  });
});

describe("desktop: backend local", () => {
  const TOKEN_A = "a".repeat(64);
  const TOKEN_B = "b".repeat(64);
  const JWT = "jwt-da-sessao";

  const cofreMemoria = () => {
    const mapa = new Map<string, string>();
    return {
      ler: async (k: string) => mapa.get(k) ?? null,
      gravar: async (k: string, v: string) => { mapa.set(k, v); },
      apagar: async (k: string) => { mapa.delete(k); },
    };
  };

  const json = (corpo: unknown, status = 200) =>
    new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

  /** Cabeçalhos e opções de cada fetch, como o navegador os receberia. */
  const chamadas = (fetchMock: Mock) =>
    (fetchMock.mock.calls as [string, RequestInit][]).map(([url, init]) => ({
      url,
      credentials: init.credentials,
      token: new Headers(init.headers).get("X-FinControl-Token"),
      auth: new Headers(init.headers).get("Authorization"),
    }));

  beforeEach(async () => {
    vi.stubGlobal("isTauri", true);
    _definirCofreParaTeste(cofreMemoria());
    _definirArmazemParaTeste(armazemMemoria());
    await guardarToken(JWT);
    _definirBackendParaTeste({ base: "http://127.0.0.1:5123", token: TOKEN_A });
  });

  afterEach(async () => {
    await guardarToken(null);
    vi.unstubAllGlobals();
    vi.mocked(invoke).mockReset();
    _definirBackendParaTeste(null);
    _definirCofreParaTeste(null);
    _definirArmazemParaTeste(null);
  });

  it("manda o token local, sem cookies, para a base local", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: 1 }));
    vi.stubGlobal("fetch", fetchMock);

    await api("/dashboard");
    await cadastrar({ nome: "R", telefone: "", email: "a@b.c", senha: "Abc12@" }).catch(() => {});

    expect(chamadas(fetchMock)).toEqual([
      { url: "http://127.0.0.1:5123/api/dashboard", credentials: "omit", token: TOKEN_A, auth: `Bearer ${JWT}` },
      { url: "http://127.0.0.1:5123/api/auth/cadastro", credentials: "omit", token: TOKEN_A, auth: null },
    ]);
  });

  it("troca de 2FA: manda o refresh atual e troca token e refresh pelos da resposta, sem logout", async () => {
    await guardarRefresh("refresh-atual");
    const fetchMock = vi.fn().mockResolvedValue(json({
      ativo: false, token: "jwt-novo", refresh_token: "refresh-novo", sessoes_encerradas: true,
    }));
    vi.stubGlobal("fetch", fetchMock);

    await mfaAlterar("desativar", "123456");

    // Sem o refresh da sessão atual o servidor não reemite nada.
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("X-Refresh-Token")).toBe("refresh-atual");
    expect(getToken()).toBe("jwt-novo");
    expect(getRefresh()).toBe("refresh-novo");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("sem backend pronto a requisição nem sai, e falha como falta de rede", async () => {
    _definirBackendParaTeste(null);
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const erro = await cadastrar({ nome: "R", telefone: "", email: "a@b.c", senha: "Abc12@" })
      .then(() => null, (e: unknown) => e);
    // GET sem cache: o caminho offline de sempre assume.
    const offline = await api("/dashboard").then(() => null, (e: Error) => e.message);

    expect(erro).toBeInstanceOf(TypeError);
    expect(offline).toBe("Sem conexão e sem dados salvos para esta tela.");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("escrita enfileirável sem backend pronto vai para a fila sem fetch, e o replay também espera", async () => {
    _definirBackendParaTeste(null);
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const corpo = JSON.stringify({ nome: "Mercado", valor_cents: 1234 });

    const resposta = await api<{ id: number }>("/variaveis", { method: "POST", body: corpo });
    await sincronizar();

    const fila = await listarFila();
    expect(fila).toHaveLength(1);
    expect(fila[0]).toMatchObject({ method: "POST", path: "/variaveis", body: corpo, status: "pendente" });
    expect(resposta).toEqual({ id: -fila[0].id });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("401 `token_local` relê o backend_info e repete uma vez, sem refresh e sem deslogar", async () => {
    vi.mocked(invoke).mockResolvedValue({ base: "http://127.0.0.1:6000", token: TOKEN_B });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(json({ detail: "token_local" }, 401))
      .mockResolvedValueOnce(json({ saldo: 10 }));
    vi.stubGlobal("fetch", fetchMock);

    expect(await api("/dashboard")).toEqual({ saldo: 10 });

    expect(vi.mocked(invoke).mock.calls).toEqual([["backend_info"]]);
    expect(chamadas(fetchMock)).toEqual([
      { url: "http://127.0.0.1:5123/api/dashboard", credentials: "omit", token: TOKEN_A, auth: `Bearer ${JWT}` },
      { url: "http://127.0.0.1:6000/api/dashboard", credentials: "omit", token: TOKEN_B, auth: `Bearer ${JWT}` },
    ]);
    expect(getToken()).toBe(JWT);
  });

  it("dois 401 `token_local` seguidos viram falta de rede (TypeError), sem refresh e sem deslogar", async () => {
    vi.mocked(invoke).mockResolvedValue({ base: "http://127.0.0.1:6000", token: TOKEN_B });
    const fetchMock = vi.fn().mockImplementation(async () => json({ detail: "token_local" }, 401));
    vi.stubGlobal("fetch", fetchMock);

    const erro = await api("/ia/config", { method: "PUT", body: "{}" }).then(() => null, (e: unknown) => e);

    expect(erro).toBeInstanceOf(TypeError);
    expect(chamadas(fetchMock).map((c) => c.url)).toEqual([
      "http://127.0.0.1:5123/api/ia/config",
      "http://127.0.0.1:6000/api/ia/config",
    ]);
    expect(getToken()).toBe(JWT);
  });

  describe("401 em rotas autenticadas de /auth/webauthn", () => {
    let local: { href: string };
    beforeEach(() => {
      local = { href: "/config" };
      vi.stubGlobal("window", { location: local });
      // O ambiente é Node puro: sem `window` nem `localStorage` utilizável, que o
      // caminho do login (irParaLogin → limparSessao) usa.
      vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {} });
    });

    const urls = (fetchMock: Mock) => chamadas(fetchMock).map((c) => c.url.replace("http://127.0.0.1:5123", ""));

    it.each([
      ["GET", "/auth/webauthn/credenciais", undefined],
      ["DELETE", "/auth/webauthn/credenciais/3", undefined],
      ["POST", "/auth/webauthn/register/begin", "{}"],
      ["POST", "/auth/webauthn/register/finish", "{}"],
    ])("%s %s: renova o access uma vez e repete com o token novo", async (method, path, body) => {
      const fetchMock = vi.fn()
        .mockResolvedValueOnce(json({ detail: "Não autenticado" }, 401))
        .mockResolvedValueOnce(json({ token: "jwt-novo" }))
        .mockResolvedValueOnce(json({ ok: true }));
      vi.stubGlobal("fetch", fetchMock);

      expect(await api(path, { method, body })).toEqual({ ok: true });

      expect(urls(fetchMock)).toEqual([`/api${path}`, "/api/auth/refresh", `/api${path}`]);
      expect(chamadas(fetchMock).map((c) => c.auth)).toEqual([`Bearer ${JWT}`, null, "Bearer jwt-novo"]);
      expect(local.href).toBe("/config");
    });

    it.each([
      ["DELETE", "/auth/webauthn/credenciais/abc"],
      ["POST", "/auth/webauthn/register/begin"],
      ["POST", "/auth/mfa/iniciar"],
      ["POST", "/auth/mfa/confirmar"],
    ])("%s %s sem rede falha e não guarda a senha na fila", async (method, path) => {
      vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
      // Entrar na fila daria uma resposta sintética em vez de erro.
      await expect(api(path, { method, body: JSON.stringify({ senha: "senha-de-teste" }) })).rejects.toThrow("Failed to fetch");
    });

    it("segundo 401 depois da renovação vai ao login, sem laço", async () => {
      const fetchMock = vi.fn()
        .mockResolvedValueOnce(json({ detail: "Não autenticado" }, 401))
        .mockResolvedValueOnce(json({ token: "jwt-novo" }))
        .mockResolvedValueOnce(json({ detail: "Não autenticado" }, 401));
      vi.stubGlobal("fetch", fetchMock);

      const erro = await api("/auth/webauthn/register/begin", { method: "POST", body: "{}" }).then(() => null, (e: unknown) => e);

      expect((erro as Error).message).toBe("Não autenticado");
      expect(urls(fetchMock)).toEqual(["/api/auth/webauthn/register/begin", "/api/auth/refresh", "/api/auth/webauthn/register/begin"]);
      expect(local.href).toBe("/login");
    });

    it("rota pública (login/begin) não renova: o 401 é do próprio login", async () => {
      const fetchMock = vi.fn().mockResolvedValue(json({ detail: "Credencial não reconhecida" }, 401));
      vi.stubGlobal("fetch", fetchMock);

      const erro = await api("/auth/webauthn/login/finish", { method: "POST", body: "{}" }).then(() => null, (e: unknown) => e);

      expect((erro as Error).message).toBe("Credencial não reconhecida");
      expect(urls(fetchMock)).toEqual(["/api/auth/webauthn/login/finish"]);
      expect(local.href).toBe("/config");
    });
  });

  it("abre o anexo pelo POST /abrir e aceita o 204 sem corpo", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await abrirAnexo(7);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:5123/api/anexos/7/abrir");
    expect(init.method).toBe("POST");
  });

  it("no web segue igual: cookies incluídos e nenhum token local", async () => {
    vi.stubGlobal("isTauri", false);
    const fetchMock = vi.fn().mockResolvedValue(json({ configurado: true }));
    vi.stubGlobal("fetch", fetchMock);

    await contaConfigurada();

    expect(fetchMock.mock.calls).toEqual([["/api/auth/status", { credentials: "include" }]]);
  });

  describe("sincronizar: 429 e Retry-After (BUG-02)", () => {
    const limitada = (retryAfter?: string) =>
      new Response("{}", {
        status: 429,
        headers: { "Content-Type": "application/json", ...(retryAfter ? { "Retry-After": retryAfter } : {}) },
      });

    beforeEach(() => {
      vi.useFakeTimers();
    });

    afterEach(() => {
      _reiniciarSincronizacaoParaTeste();
      vi.useRealTimers();
      Reflect.deleteProperty(navigator, "locks");
    });

    it("trava entre abas ocupada: resultado neutro, sem fetch, fila intacta e sem timer; livre, drena", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const fetchMock = vi.fn().mockImplementation(async () => json({ ok: 1 }));
      vi.stubGlobal("fetch", fetchMock);
      let ocupada = true;
      Object.defineProperty(navigator, "locks", {
        configurable: true,
        value: { request: async (_n: string, _o: unknown, cb: (t: unknown) => unknown) => cb(ocupada ? null : {}) },
      });

      const r1 = await sincronizar();
      expect(r1).toEqual({ aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false });
      expect(fetchMock).not.toHaveBeenCalled();
      expect((await listarFila()).map((i) => i.status)).toEqual(["pendente"]);
      expect(vi.getTimerCount()).toBe(0);

      ocupada = false;
      expect(await sincronizar()).toMatchObject({ aplicados: 1, erros: 0 });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(await listarFila()).toHaveLength(0);
    });

    it("lê Retry-After do Response, não reenvia antes do prazo e retoma sozinha depois dele", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const fetchMock = vi.fn()
        .mockResolvedValueOnce(limitada("30"))
        .mockImplementation(async () => json({ ok: 1 }));
      vi.stubGlobal("fetch", fetchMock);

      const r1 = await sincronizar();
      expect(r1).toMatchObject({ erros: 1, retryAfterMs: 30_000, parouPorRede: false });
      expect((await listarFila())[0].status).toBe("erro");

      await vi.advanceTimersByTimeAsync(29_000);
      expect(fetchMock).toHaveBeenCalledTimes(1);

      // Gatilho manual (botão, online, foreground) dentro do prazo: nem toca o servidor.
      const r2 = await sincronizar();
      expect(r2).toMatchObject({ aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false });
      expect(r2.retryAfterMs).toBeGreaterThanOrEqual(1);
      expect(r2.retryAfterMs).toBeLessThanOrEqual(1_000);
      expect(fetchMock).toHaveBeenCalledTimes(1);

      await vi.advanceTimersByTimeAsync(1_000);
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(await listarFila()).toHaveLength(0);
      expect(vi.getTimerCount()).toBe(0);
    });

    it("drain sem 429 zera o guarda: o próximo sincronizar() roda normalmente", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const fetchMock = vi.fn()
        .mockResolvedValueOnce(limitada("30"))
        .mockImplementation(async () => json({ ok: 1 }));
      vi.stubGlobal("fetch", fetchMock);

      await sincronizar();
      await vi.advanceTimersByTimeAsync(30_000);
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const r = await sincronizar();

      expect(r).toMatchObject({ aplicados: 1, erros: 0 });
      expect(r.retryAfterMs).toBeUndefined();
      expect(fetchMock).toHaveBeenCalledTimes(3);
      expect(vi.getTimerCount()).toBe(0);
    });

    it("429 repetido nunca acumula timers", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const fetchMock = vi.fn().mockImplementation(async () => limitada("30"));
      vi.stubGlobal("fetch", fetchMock);

      await sincronizar();
      expect(vi.getTimerCount()).toBe(1);

      await vi.advanceTimersByTimeAsync(30_000);
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(vi.getTimerCount()).toBe(1);
    });

    it("429 sem o header espera o padrão de 60 s", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      vi.stubGlobal("fetch", vi.fn().mockImplementation(async () => limitada()));

      expect((await sincronizar()).retryAfterMs).toBe(60_000);
    });

    it("o item recusado com 429 fica como erro (nunca permanente) e é reenviado no prazo", async () => {
      await enfileirar({ method: "POST", path: "/variaveis", body: "{}" });
      const fetchMock = vi.fn()
        .mockResolvedValueOnce(limitada("2"))
        .mockImplementation(async () => json({ ok: 1 }));
      vi.stubGlobal("fetch", fetchMock);

      await sincronizar();
      expect((await listarFila()).map((i) => i.status)).toEqual(["erro"]);

      await vi.advanceTimersByTimeAsync(2_000);
      expect(await listarFila()).toHaveLength(0);
    });
  });
});
