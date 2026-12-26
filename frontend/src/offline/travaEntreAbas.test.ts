import { beforeEach, describe, expect, it } from "vitest";
import { _definirArmazemParaTeste, armazemMemoria } from "./banco";
import { enfileirar, listarFila } from "./fila";
import { drenarFila, type Executor, type Resultado } from "./sincronizador";
import { drenarEntreAbas, type GerenteDeTravas, RESULTADO_OUTRA_ABA } from "./travaEntreAbas";

/** LockManager em memória com a semântica de `ifAvailable`: ocupado → callback(null). */
function gerenteFalso(): GerenteDeTravas & { pedidos: number } {
  const seguradas = new Set<string>();
  return {
    pedidos: 0,
    async request<T>(nome: string, _opcoes: { ifAvailable: true }, cb: (t: unknown | null) => Promise<T> | T) {
      this.pedidos += 1;
      if (seguradas.has(nome)) return cb(null);
      seguradas.add(nome);
      try {
        return await cb({ name: nome });
      } finally {
        seguradas.delete(nome);
      }
    },
  };
}

/** Cede a vez algumas vezes: faz as "abas" se intercalarem sem relógio real. */
async function ceder(): Promise<void> {
  for (let i = 0; i < 10; i += 1) await Promise.resolve();
}

/** Remetente falso: conta cada escrita enviada, com latência para as abas se intercalarem. */
function remetenteFalso() {
  const enviados: string[] = [];
  const executor: Executor = async (item) => {
    await ceder();
    enviados.push(item.path);
    return { status: 200 };
  };
  return { enviados, executor };
}

beforeEach(() => {
  // Uma única fila compartilhada por todas as "abas" do teste (como o IndexedDB da origem).
  _definirArmazemParaTeste(armazemMemoria());
});

describe("drenarEntreAbas (trava entre abas)", () => {
  it("duas abas drenando juntas enviam cada item da fila exatamente uma vez", async () => {
    for (const n of [1, 2, 3]) await enfileirar({ method: "POST", path: `/variaveis/${n}`, body: "{}" });
    const { enviados, executor } = remetenteFalso();
    const gerente = gerenteFalso();

    const abaA = drenarEntreAbas(() => drenarFila(executor), gerente);
    const abaB = drenarEntreAbas(() => drenarFila(executor), gerente);
    const [a, b] = await Promise.all([abaA, abaB]);

    expect([...enviados].sort()).toEqual(["/variaveis/1", "/variaveis/2", "/variaveis/3"]);
    expect(await listarFila()).toEqual([]);
    expect(a).toMatchObject({ aplicados: 3, erros: 0 });
    expect(b).toEqual({ aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false });
    expect(b).not.toHaveProperty("retryAfterMs");
    expect(b).toBe(RESULTADO_OUTRA_ABA);
    expect(gerente.pedidos).toBe(2);
  });

  it("a aba que pula não toca na fila (nem marca erro) e a que pega a trava depois encontra a fila vazia", async () => {
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    const { enviados, executor } = remetenteFalso();
    const gerente = gerenteFalso();

    let leituras = 0;
    const abaOcupada = drenarEntreAbas(() => drenarFila(executor), gerente);
    const abaPulada = await drenarEntreAbas(async () => { leituras += 1; return drenarFila(executor); }, gerente);
    expect(abaPulada).toBe(RESULTADO_OUTRA_ABA);
    expect(leituras).toBe(0);
    await abaOcupada;

    // Trava livre de novo: a segunda aba roda, vê a fila drenada e não envia nada.
    const depois = await drenarEntreAbas(() => drenarFila(executor), gerente);
    expect(depois).toMatchObject({ aplicados: 0, erros: 0 });
    expect(enviados).toEqual(["/variaveis/1"]);
  });

  it("libera a trava quando o drain lança: o próximo drain funciona", async () => {
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    const { enviados, executor } = remetenteFalso();
    const gerente = gerenteFalso();

    await expect(drenarEntreAbas(async () => { throw new Error("falha inesperada"); }, gerente))
      .rejects.toThrow("falha inesperada");

    const r = await drenarEntreAbas(() => drenarFila(executor), gerente);
    expect(r).toMatchObject({ aplicados: 1 });
    expect(enviados).toEqual(["/variaveis/1"]);
  });

  it("sem gerente de travas (jsdom, WebView antigo) drena como antes, sem trava", async () => {
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    const { enviados, executor } = remetenteFalso();

    expect(await drenarEntreAbas(() => drenarFila(executor), null)).toMatchObject({ aplicados: 1 });
    // Sem argumento: usa navigator.locks, que não existe no jsdom → mesmo caminho.
    expect("locks" in globalThis.navigator).toBe(false);
    await enfileirar({ method: "POST", path: "/variaveis/2", body: "{}" });
    expect(await drenarEntreAbas(() => drenarFila(executor))).toMatchObject({ aplicados: 1 });
    expect(enviados).toEqual(["/variaveis/1", "/variaveis/2"]);
  });

  it("repassa o resultado do drain com 429 (retryAfterMs) sem alterá-lo", async () => {
    await enfileirar({ method: "POST", path: "/variaveis/1", body: "{}" });
    const gerente = gerenteFalso();
    const r: Resultado = await drenarEntreAbas(
      () => drenarFila(async () => ({ status: 429, retryAfter: "30" })),
      gerente,
    );
    expect(r).toMatchObject({ erros: 1, retryAfterMs: 30_000, parouPorRede: false });
  });
});
