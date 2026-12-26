import { FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, brl, ehConflito, paraCents } from "../api";
import { useAtualizacao, useCompetencia } from "../estado";
import { IcBusca } from "./icones";
import Modal from "./Modal";

type Resultado = {
  tipo: "variavel" | "entrada" | "fixa" | "lembrete";
  id: number;
  descricao: string;
  valor_cents: number | null; // lembrete não tem valor
  data: string | null;        // lembrete pode não ter data
  categoria?: string | null;
  pago?: boolean;
  concluido?: boolean;
  // O lote devolve a versão junto (migration 018): a tela lê, o POST /lote
  // confere — o mesmo contrato do If-Match nos PATCH individuais.
  versao?: number | null;
};

const GRUPOS: { tipo: Resultado["tipo"]; rotulo: string; destino: string }[] = [
  { tipo: "variavel", rotulo: "Gastos variáveis", destino: "/variaveis" },
  { tipo: "entrada", rotulo: "Entradas", destino: "/entradas" },
  { tipo: "fixa", rotulo: "Contas fixas", destino: "/fixas" },
  { tipo: "lembrete", rotulo: "Lembretes", destino: "/lembretes" },
];

// O lote do backend aceita só estas duas tabelas (`fixa` tem outra tabela e
// outras regras — fica de fora da seleção).
const SELECIONAVEIS: Resultado["tipo"][] = ["variavel", "entrada"];

type Categoria = { id: number; nome: string; tipo: string };

// Mesmas opções do select de cadastro (AddTransacaoModal) e do CHECK do schema.
const FORMAS: readonly (readonly [string, string])[] = [
  ["pix", "Pix"], ["credito", "Crédito"], ["debito", "Débito"], ["dinheiro", "Dinheiro"], ["boleto", "Boleto"],
];

const chave = (i: Resultado) => `${i.tipo}-${i.id}`;

/** Busca global (Ctrl/Cmd+K): texto, período e/ou faixa de valor sobre tudo.
 *  Clicar num resultado leva à página dele já no mês certo (lembretes não têm mês).
 *  Com a seleção ativa, a barra de baixo aplica categoria/data/forma de
 *  pagamento a N lançamentos de uma vez via POST /lote (tudo-ou-nada). */
export default function BuscaGlobal({ aberto, aoFechar }: { aberto: boolean; aoFechar: () => void }) {
  const navigate = useNavigate();
  const { setCompetencia } = useCompetencia();
  const { atualizar } = useAtualizacao();

  const [q, setQ] = useState("");
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");
  const [valorMin, setValorMin] = useState("");
  const [valorMax, setValorMax] = useState("");
  const [itens, setItens] = useState<Resultado[]>([]);
  const [truncado, setTruncado] = useState(false);
  const [buscando, setBuscando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [recarga, setRecarga] = useState(0); // muda depois do lote para refazer a busca
  const requisicao = useRef(0);

  // ---- seleção para edição em lote ------------------------------------------
  const [selecao, setSelecao] = useState<Map<string, Resultado>>(new Map());
  const [aplicando, setAplicando] = useState(false);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [novaData, setNovaData] = useState("");
  const [novaForma, setNovaForma] = useState("");

  // Modal de categoria (empilhado sobre a busca — Modal mantém a pilha de Esc).
  const [catAberta, setCatAberta] = useState(false);
  const [categorias, setCategorias] = useState<Categoria[]>([]);

  // NaN (campo vazio/ilegível) vira 0: NaN !== NaN e, como dependência do
  // efeito, dispararia uma busca por render, para sempre. Declaração ANTES do
  // useEffect: as deps (`min`, `max`) são avaliadas no ato da chamada.
  const cents = (texto: string) => { const n = paraCents(texto); return Number.isFinite(n) && n > 0 ? n : 0; };
  const min = cents(valorMin);
  const max = cents(valorMax);
  const temCriterio = !!(q.trim() || de || ate || min > 0 || max > 0);

  const selecionaveis = itens.filter((i) => SELECIONAVEIS.includes(i.tipo));
  const nSel = selecao.size;
  const selLista = [...selecao.values()];
  const temEntrada = selLista.some((i) => i.tipo === "entrada");
  const temVariavel = selLista.some((i) => i.tipo === "variavel");
  // Categoria sugerida pela escolha do tipo: homogênea filtra, mista mostra todas.
  const tipoAlvo = temEntrada && temVariavel ? null : temEntrada ? "entrada" : "variavel";

  function limparSelecao() {
    setSelecao(new Map());
  }

  function alternar(item: Resultado) {
    setSelecao((atual) => {
      const novo = new Map(atual);
      const k = chave(item);
      if (novo.has(k)) novo.delete(k);
      else novo.set(k, item);
      return novo;
    });
  }

  function alternarGrupo(tipo: Resultado["tipo"]) {
    const doTipo = selecionaveis.filter((i) => i.tipo === tipo);
    setSelecao((atual) => {
      const novo = new Map(atual);
      const todosMarcados = doTipo.length > 0 && doTipo.every((i) => novo.has(chave(i)));
      for (const i of doTipo) {
        if (todosMarcados) novo.delete(chave(i));
        else novo.set(chave(i), i);
      }
      return novo;
    });
  }

  /** O caminho de sempre do erro: `detail` legível no <p className="erro">.
   *  O backend já lista na mensagem QUAIS itens falharam (404/409/422). */
  async function aplicarLote(alteracoes: Record<string, unknown>, aoConcluir?: () => void) {
    if (nSel === 0 || aplicando) return;
    setAplicando(true);
    setErro(null);
    setOkMsg(null);
    try {
      const corpo = {
        itens: selLista.map((i) => ({ tabela: i.tipo, id: i.id, ...(i.versao != null ? { versao: i.versao } : {}) })),
        alteracoes,
      };
      const r = await api<{ alterados: number }>("/lote", { method: "POST", body: JSON.stringify(corpo) });
      limparSelecao();
      setOkMsg(`${r.alterados} lançamento${r.alterados === 1 ? "" : "s"} atualizado${r.alterados === 1 ? "" : "s"}.`);
      setRecarga((v) => v + 1); // refaz a busca para mostrar os valores novos
      atualizar();              // e as telas de lançamentos por baixo
      aoConcluir?.();
    } catch (e) {
      setErro((e as Error).message);
      // Conflito de versão (409): a cópia selecionada está vencida — limpar a
      // seleção e recarregar, em vez de insistir no mesmo If-Match gasto.
      if (ehConflito(e)) {
        limparSelecao();
        setRecarga((v) => v + 1);
      }
    } finally {
      setAplicando(false);
    }
  }

  function escolherCategoria(id: number | null) {
    setCatAberta(false);
    void aplicarLote({ categoria_id: id });
  }

  function aoAplicarData(e: FormEvent) {
    e.preventDefault();
    if (!novaData) return;
    void aplicarLote({ data: novaData }, () => setNovaData(""));
  }

  useEffect(() => {
    if (!aberto) return;
    const id = ++requisicao.current;
    if (!temCriterio) {
      setItens([]); setTruncado(false); setErro(null); setBuscando(false);
      return;
    }
    setBuscando(true);
    // Debounce: espera o usuário parar de digitar antes de ir à rede.
    const timer = setTimeout(async () => {
      const p = new URLSearchParams();
      if (q.trim()) p.set("q", q.trim());
      if (de) p.set("de", de);
      if (ate) p.set("ate", ate);
      if (min > 0) p.set("valor_min", String(min));
      if (max > 0) p.set("valor_max", String(max));
      try {
        const r = await api<{ itens: Resultado[]; truncado: boolean }>(`/busca?${p}`);
        if (id !== requisicao.current) return; // resposta obsoleta
        setItens(r.itens); setTruncado(r.truncado); setErro(null);
        // Itens selecionados que sumiram da nova listagem saem da seleção:
        // editar o que não está mais na tela é justamente o que o fail-closed
        // do lote recusa — melhor nem levar.
        setSelecao((atual) => {
          const vivos = new Map(r.itens.map((i) => [chave(i), i]));
          const novo = new Map<string, Resultado>();
          for (const k of atual.keys()) {
            const achado = vivos.get(k);
            if (achado) novo.set(k, achado); // versão mais recente, se mudou
          }
          return novo;
        });
      } catch (e) {
        if (id !== requisicao.current) return;
        setErro((e as Error).message);
      } finally {
        if (id === requisicao.current) setBuscando(false);
      }
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aberto, q, de, ate, min, max, recarga]);

  // Categorias só quando o modal abre (mesma regra do AddTransacaoModal).
  useEffect(() => {
    if (catAberta) api<Categoria[]>("/categorias").then(setCategorias).catch(() => setCategorias([]));
  }, [catAberta]);

  // Fechar a busca zera o estado de lote: reabrir com 30 itens marcados de uma
  // sessão anterior não é o que ninguém espera de um Ctrl+K.
  useEffect(() => {
    if (!aberto) { setSelecao(new Map()); setCatAberta(false); setOkMsg(null); setErro(null); }
  }, [aberto]);

  function abrir(item: Resultado, destino: string) {
    // A página abre já no mês do item. /lembretes não é por mês: não mexe nele.
    if (item.tipo !== "lembrete" && item.data) setCompetencia(item.data.slice(0, 7));
    navigate(destino);
    aoFechar();
  }

  return (
    <>
      <Modal titulo="Buscar em tudo" aberto={aberto} aoFechar={aoFechar}>
        <div className="campos">
          <div className="campo">
            <div className="linha-form" style={{ alignItems: "center" }}>
              <IcBusca />
              <input placeholder="Descrição ou nome da conta…" value={q} onChange={(e) => setQ(e.target.value)}
                aria-label="Texto da busca" autoFocus style={{ flex: 1 }} />
            </div>
          </div>
          <div className="linha-form">
            <div className="campo" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="busca-de">De</label>
              <input id="busca-de" type="date" value={de} onChange={(e) => setDe(e.target.value)} />
            </div>
            <div className="campo" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="busca-ate">Até</label>
              <input id="busca-ate" type="date" value={ate} onChange={(e) => setAte(e.target.value)} />
            </div>
          </div>
          <div className="linha-form">
            <div className="campo" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="busca-min">Valor mínimo (R$)</label>
              <input id="busca-min" inputMode="decimal" placeholder="0,00" value={valorMin} onChange={(e) => setValorMin(e.target.value)} />
            </div>
            <div className="campo" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="busca-max">Valor máximo (R$)</label>
              <input id="busca-max" inputMode="decimal" placeholder="0,00" value={valorMax} onChange={(e) => setValorMax(e.target.value)} />
            </div>
          </div>

          {erro && <p className="erro">{erro}</p>}
          {okMsg && !erro && <p className="sub positivo">{okMsg}</p>}
          {!temCriterio ? (
            <p className="sub">Digite um texto, escolha um período ou uma faixa de valor.</p>
          ) : buscando ? (
            <div className="skeleton" style={{ height: 120 }} />
          ) : itens.length === 0 ? (
            <p className="sub">Nada encontrado com esses critérios.</p>
          ) : (
            <div style={{ maxHeight: "45dvh", overflowY: "auto", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {GRUPOS.map(({ tipo, rotulo, destino }) => {
                const doTipo = itens.filter((i) => i.tipo === tipo);
                if (doTipo.length === 0) return null;
                const marcaveis = SELECIONAVEIS.includes(tipo);
                const doTipoSel = doTipo.filter((i) => selecao.has(chave(i)));
                return (
                  <div key={tipo}>
                    <div className="eyebrow" style={{ marginBottom: "0.35rem", display: "flex", alignItems: "center", gap: "0.4rem" }}>
                      {marcaveis && (
                        <input type="checkbox" aria-label={`Selecionar todos: ${rotulo}`}
                          checked={doTipo.length > 0 && doTipoSel.length === doTipo.length}
                          ref={(el) => { if (el) el.indeterminate = doTipoSel.length > 0 && doTipoSel.length < doTipo.length; }}
                          onChange={() => alternarGrupo(tipo)} />
                      )}
                      <span>{rotulo} ({doTipo.length})</span>
                    </div>
                    <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "0.15rem" }}>
                      {doTipo.map((i) => (
                        <li key={chave(i)} style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                          {marcaveis && (
                            <input type="checkbox" aria-label={`Selecionar ${i.descricao}`}
                              checked={selecao.has(chave(i))} onChange={() => alternar(i)} />
                          )}
                          <button type="button" className="item legenda-item" style={{ flex: 1, minWidth: 0 }} onClick={() => abrir(i, destino)}>
                            <span className="pct num" style={{ marginLeft: 0, minWidth: 74 }}>
                              {i.data ? new Date(i.data + "T00:00").toLocaleDateString("pt-BR") : "sem data"}
                            </span>
                            <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left" }}>
                              {i.descricao}
                              {i.categoria && <span className="pct" style={{ marginLeft: "0.4rem" }}>{i.categoria}</span>}
                              {i.tipo === "fixa" && !i.pago && <span className="pct" style={{ marginLeft: "0.4rem" }}>em aberto</span>}
                              {i.concluido && <span className="pct" style={{ marginLeft: "0.4rem" }}>concluído</span>}
                            </span>
                            {i.valor_cents !== null && (
                              <span className={`num ${i.tipo === "entrada" ? "positivo" : "negativo"}`}>{brl(i.valor_cents)}</span>
                            )}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
              {truncado && <p className="sub">Mostrando os 50 mais recentes — refine a busca para ver o resto.</p>}
            </div>
          )}

          {/* Barra de edição em lote: só com seleção ativa. */}
          {nSel > 0 && (
            <div className="linha-form" style={{ alignItems: "center", flexWrap: "wrap", gap: "0.4rem", borderTop: "1px solid var(--borda, rgba(128,128,128,0.25))", paddingTop: "0.6rem" }}>
              <strong style={{ marginRight: "0.2rem" }}>{nSel} selecionado{nSel === 1 ? "" : "s"}</strong>
              <button type="button" className="btn btn-secundario" disabled={aplicando} onClick={() => setCatAberta(true)}>
                Categoria…
              </button>
              <form onSubmit={aoAplicarData} style={{ display: "contents" }}>
                <input type="date" aria-label="Nova data para os selecionados" value={novaData}
                  onChange={(e) => setNovaData(e.target.value)} disabled={aplicando} />
                <button type="submit" className="btn btn-secundario" disabled={!novaData || aplicando}>Aplicar data</button>
              </form>
              {temVariavel && (
                <select aria-label="Nova forma de pagamento" value={novaForma} disabled={aplicando}
                  onChange={(e) => {
                    setNovaForma(e.target.value);
                    if (e.target.value) void aplicarLote({ forma_pagamento: e.target.value }, () => setNovaForma(""));
                  }}>
                  <option value="">Forma de pagamento…</option>
                  {FORMAS.map(([v, r]) => (
                    <option key={v} value={v} disabled={temEntrada}>{r}</option>
                  ))}
                </select>
              )}
              {temEntrada && (
                <span className="sub">Forma de pagamento vale só para gastos variáveis.</span>
              )}
              <button type="button" className="btn btn-secundario" onClick={limparSelecao} disabled={aplicando}>
                Limpar seleção
              </button>
            </div>
          )}
        </div>
      </Modal>

      <Modal titulo={`Categoria para ${nSel} lançamento${nSel === 1 ? "" : "s"}`} aberto={catAberta} aoFechar={() => setCatAberta(false)}>
        <div className="campos">
          <button type="button" className="item legenda-item" style={{ width: "100%" }} onClick={() => escolherCategoria(null)}>
            <span style={{ flex: 1, textAlign: "left" }}>Sem categoria</span>
          </button>
          {categorias
            .filter((c) => !tipoAlvo || c.tipo === tipoAlvo)
            .map((c) => (
              <button key={c.id} type="button" className="item legenda-item" style={{ width: "100%" }} onClick={() => escolherCategoria(c.id)}>
                <span style={{ flex: 1, textAlign: "left" }}>{c.nome}</span>
                {tipoAlvo === null && <span className="pct">{c.tipo}</span>}
              </button>
            ))}
          {categorias.length === 0 && <p className="sub">Carregando…</p>}
        </div>
      </Modal>
    </>
  );
}
