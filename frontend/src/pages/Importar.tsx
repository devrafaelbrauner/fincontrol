import { ChangeEvent, DragEvent, useEffect, useRef, useState } from "react";
import { api, apiUpload, brl, abrirAnexo, hojeISO, paraCents } from "../api";
import { IcAnexo, IcExtrair, IcFechar, IcImportar, IcOk } from "../components/icones";
import ContaSelect, { useContasAtivas } from "../components/ContaSelect";
import { useToast } from "../components/Toast";
import { useAtualizacao } from "../estado";

type Tipo = "variavel" | "entrada" | "fixa";
type Categoria = { id: number; nome: string; tipo: string };
type Extraido = {
  tipo?: Tipo | null; descricao?: string | null; fornecedor?: string | null;
  valor_cents?: number | null; data?: string | null; vencimento?: string | null;
  forma_pagamento?: string | null; categoria?: string | null; confianca?: number | null;
};

type Status = "enviando" | "extraindo" | "pronto" | "salvando" | "confirmado" | "erro";
type Linha = { sel: boolean; descricao: string; valor: string; data: string; categoriaId: string };
type ItensExtraidos = {
  fornecedor?: string | null;
  total_cents?: number | null;
  itens: { descricao?: string | null; valor_cents?: number | null; data?: string | null; categoria?: string | null }[];
  confianca?: number | null;
};
type Item = {
  key: number;
  nomeArquivo: string;
  anexoId: number | null;
  status: Status;
  erro?: string;
  confianca?: number | null;
  // campos editáveis do cartão
  tipo: Tipo;
  descricao: string;
  valor: string;
  data: string;
  dia: string;
  forma: string;
  categoriaId: string;
  // extração itemizada (fatura/extrato → tabela)
  linhas?: Linha[];
  lendoItens?: boolean;
  lancandoItens?: boolean;
  itensLancados?: number;
};

const FORMAS = [
  ["pix", "Pix"], ["credito", "Crédito"], ["debito", "Débito"], ["dinheiro", "Dinheiro"], ["boleto", "Boleto"],
] as const;
const TIPOS: [Tipo, string][] = [["variavel", "Despesa"], ["entrada", "Receita"], ["fixa", "Conta fixa"]];

let proximaKey = 1;

/** Importação tem dois caminhos que se completam: a IA lê DOCUMENTOS (PDF/foto,
 *  resultado probabilístico, precisa de chave), o importador lê PLANILHA/OFX de
 *  banco — parsing determinístico, dedupe por hash, offline. A aba escolhe o
 *  caminho; o fluxo de IA em si é exatamente o de sempre (FluxoIA). */
export default function Importar() {
  const [aba, setAba] = useState<"ia" | "planilha">("ia");
  return (
    <>
      <div className="abas" role="tablist" aria-label="Formato de importação">
        <button role="tab" aria-selected={aba === "ia"} className={aba === "ia" ? "ativa" : ""} onClick={() => setAba("ia")}>
          Documentos com IA
        </button>
        <button role="tab" aria-selected={aba === "planilha"} className={aba === "planilha" ? "ativa" : ""} onClick={() => setAba("planilha")}>
          Planilha / OFX
        </button>
      </div>
      {aba === "ia" ? <FluxoIA /> : <FluxoPlanilha />}
    </>
  );
}

/** Zona de importação por IA: solte PDFs/fotos, a IA lê cada um e preenche
 *  valor, data, descrição e categoria para você só conferir e confirmar. */
function FluxoIA() {
  const toast = useToast();
  const { versao, atualizar } = useAtualizacao();
  const [itens, setItens] = useState<Item[]>([]);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  const [sobre, setSobre] = useState(false);
  const [iaConfigurada, setIaConfigurada] = useState<boolean | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<Categoria[]>("/categorias").then(setCategorias).catch(() => {});
    api<{ configurada: boolean }>("/ia/config").then((c) => setIaConfigurada(c.configurada)).catch(() => {});
  }, [versao]);

  function mudar(key: number, mudancas: Partial<Item>) {
    setItens((l) => l.map((i) => (i.key === key ? { ...i, ...mudancas } : i)));
  }

  async function processar(arquivo: File) {
    const key = proximaKey++;
    const novo: Item = {
      key, nomeArquivo: arquivo.name, anexoId: null, status: "enviando",
      tipo: "variavel", descricao: "", valor: "", data: hojeISO(), dia: "10", forma: "pix", categoriaId: "",
    };
    setItens((l) => [...l, novo]);
    try {
      const { id } = await apiUpload<{ id: number }>("/anexos", arquivo);
      mudar(key, { anexoId: id, status: "extraindo" });
      const d = await api<Extraido>(`/ia/extrair/${id}`, { method: "POST", body: "{}" });
      const cat = d.categoria ? categorias.find((c) => c.nome === d.categoria) : undefined;
      const venc = d.vencimento ?? null;
      mudar(key, {
        status: "pronto",
        confianca: d.confianca,
        tipo: d.tipo === "entrada" || d.tipo === "fixa" ? d.tipo : "variavel",
        descricao: d.descricao || d.fornecedor || "",
        valor: d.valor_cents != null ? (d.valor_cents / 100).toFixed(2).replace(".", ",") : "",
        data: d.data || venc || hojeISO(),
        dia: venc ? String(Number(venc.slice(8, 10)) || 10) : "10",
        forma: d.forma_pagamento || "pix",
        categoriaId: cat ? String(cat.id) : "",
      });
    } catch (err) {
      mudar(key, { status: "erro", erro: (err as Error).message });
    }
  }

  function receberArquivos(lista: FileList | File[]) {
    const arquivos = Array.from(lista).filter(
      (a) => a.type === "application/pdf" || a.type.startsWith("image/")
    );
    if (arquivos.length === 0) {
      toast("Solte PDFs ou fotos.", "erro");
      return;
    }
    arquivos.forEach(processar);
  }

  function soltar(e: DragEvent) {
    e.preventDefault();
    setSobre(false);
    receberArquivos(e.dataTransfer.files);
  }

  function selecionar(e: ChangeEvent<HTMLInputElement>) {
    if (e.target.files) receberArquivos(e.target.files);
    e.target.value = "";
  }

  async function confirmar(item: Item) {
    const cents = paraCents(item.valor);
    if (!item.descricao.trim() || isNaN(cents) || cents <= 0) {
      mudar(item.key, { erro: "Confira descrição e valor antes de confirmar." });
      return;
    }
    mudar(item.key, { status: "salvando", erro: undefined });
    const cat = item.categoriaId ? Number(item.categoriaId) : null;
    try {
      if (item.tipo === "variavel") {
        await api("/variaveis", {
          method: "POST",
          body: JSON.stringify({
            descricao: item.descricao, valor_cents: cents, data: item.data,
            forma_pagamento: item.forma, categoria_id: cat, anexo_id: item.anexoId,
          }),
        });
      } else if (item.tipo === "entrada") {
        await api("/entradas", {
          method: "POST",
          body: JSON.stringify({ descricao: item.descricao, valor_cents: cents, data: item.data, recorrente: false, categoria_id: cat }),
        });
      } else {
        await api("/contas-fixas", {
          method: "POST",
          body: JSON.stringify({ nome: item.descricao, dia_vencimento: Number(item.dia) || 10, valor_estimado_cents: cents }),
        });
      }
      mudar(item.key, { status: "confirmado" });
      atualizar();
    } catch (err) {
      mudar(item.key, { status: "pronto", erro: (err as Error).message });
    }
  }

  async function confirmarTodos() {
    for (const i of itens.filter((i) => i.status === "pronto")) await confirmar(i);
  }

  /** Extração itemizada: lê os lançamentos individuais do documento e monta a tabela. */
  async function lerItens(item: Item) {
    if (!item.anexoId) return;
    mudar(item.key, { lendoItens: true, erro: undefined });
    try {
      const d = await api<ItensExtraidos>(`/ia/extrair-itens/${item.anexoId}`, { method: "POST", body: "{}" });
      const linhas: Linha[] = d.itens
        .filter((l) => l.valor_cents != null && l.valor_cents > 0)
        .map((l) => {
          const cat = l.categoria ? categorias.find((c) => c.nome === l.categoria && c.tipo === "variavel") : undefined;
          return {
            sel: true,
            descricao: l.descricao || "(sem descrição)",
            valor: ((l.valor_cents as number) / 100).toFixed(2).replace(".", ","),
            data: l.data || item.data,
            categoriaId: cat ? String(cat.id) : "",
          };
        });
      if (linhas.length === 0) {
        mudar(item.key, { lendoItens: false, erro: "A IA não encontrou lançamentos individuais neste documento." });
        return;
      }
      mudar(item.key, { lendoItens: false, linhas, confianca: d.confianca ?? item.confianca });
    } catch (err) {
      mudar(item.key, { lendoItens: false, erro: (err as Error).message });
    }
  }

  function mudarLinha(item: Item, idx: number, mudancas: Partial<Linha>) {
    mudar(item.key, { linhas: item.linhas?.map((l, i) => (i === idx ? { ...l, ...mudancas } : l)) });
  }

  /** Lança cada linha selecionada como gasto variável, todas vinculadas ao mesmo anexo. */
  async function lancarItens(item: Item) {
    const selecionadas = (item.linhas ?? []).filter((l) => l.sel);
    if (selecionadas.length === 0) return;
    mudar(item.key, { lancandoItens: true, erro: undefined });
    let lancados = 0;
    try {
      for (const l of selecionadas) {
        const cents = paraCents(l.valor);
        if (!l.descricao.trim() || isNaN(cents) || cents <= 0) continue;
        await api("/variaveis", {
          method: "POST",
          body: JSON.stringify({
            descricao: l.descricao, valor_cents: cents, data: l.data,
            forma_pagamento: item.forma, categoria_id: l.categoriaId ? Number(l.categoriaId) : null,
            anexo_id: item.anexoId,
          }),
        });
        lancados++;
      }
      mudar(item.key, { lancandoItens: false, status: "confirmado", itensLancados: lancados });
      toast(`${lancados} lançamento(s) criado(s) a partir do documento.`);
      atualizar();
    } catch (err) {
      mudar(item.key, { lancandoItens: false, erro: `Lançados ${lancados} de ${selecionadas.length}: ${(err as Error).message}` });
    }
  }

  const prontos = itens.filter((i) => i.status === "pronto").length;
  const catsDoTipo = (t: Tipo) => categorias.filter((c) => c.tipo === (t === "fixa" ? "fixa" : t));

  return (
    <>
      <p className="sub">
        Solte boletos, notas, recibos ou fotos de comprovantes — a IA lê cada um e preenche
        valor, data, descrição e categoria para você só conferir e confirmar.
      </p>
      {iaConfigurada === false && (
        <p className="erro">Configure a chave do OpenRouter em Configurações para a extração por IA funcionar.</p>
      )}

      <div
        className={`dropzone${sobre ? " ativo" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
        onDragLeave={() => setSobre(false)}
        onDrop={soltar}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); inputRef.current?.click(); } }}
        aria-label="Enviar documentos (PDF ou foto)"
      >
        <IcImportar />
        <strong>Arraste arquivos aqui ou toque para escolher</strong>
        <span className="sub">PDF, JPEG, PNG, HEIC ou WEBP · até 15 MB cada · vários de uma vez</span>
        <input ref={inputRef} type="file" accept="application/pdf,image/*" multiple hidden onChange={selecionar} />
      </div>

      {prontos > 1 && (
        <div style={{ margin: "1rem 0" }}>
          <button className="btn btn-primario" onClick={confirmarTodos}>Confirmar todos ({prontos})</button>
        </div>
      )}

      <div className="importar-lista">
        {itens.map((i) => (
          <div key={i.key} className={`card importar-item${i.status === "confirmado" ? " confirmado" : ""}`}>
            <div className="importar-topo">
              <span className="sub" style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", minWidth: 0 }}>
                <IcAnexo />
                {i.anexoId ? (
                  <button
                    type="button"
                    className="anexo-link"
                    onClick={() => { abrirAnexo(i.anexoId!).catch((err: unknown) => mudar(i.key, { erro: (err as Error).message })); }}
                  >{i.nomeArquivo}</button>
                ) : (
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{i.nomeArquivo}</span>
                )}
              </span>
              {i.status === "enviando" && <span className="chip">Enviando…</span>}
              {i.status === "extraindo" && <span className="chip"><IcExtrair /> Lendo com IA…</span>}
              {i.status === "pronto" && i.confianca != null && (
                <span className="chip" title="Confiança da IA na extração">IA {Math.round(i.confianca * 100)}%</span>
              )}
              {i.status === "confirmado" && <span className="chip"><IcOk width={14} height={14} /> Lançado</span>}
              <button className="btn btn-icone" style={{ marginLeft: "auto" }} aria-label="Remover da lista"
                onClick={() => setItens((l) => l.filter((x) => x.key !== i.key))}><IcFechar /></button>
            </div>

            {(i.status === "enviando" || i.status === "extraindo") && <div className="skeleton" style={{ height: 56 }} />}

            {(i.status === "pronto" || i.status === "salvando") && (
              <>
                <div className="linha-form" style={{ flexWrap: "wrap" }}>
                  <select value={i.tipo} onChange={(e) => mudar(i.key, { tipo: e.target.value as Tipo })} aria-label="Tipo">
                    {TIPOS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                  </select>
                  <input style={{ flex: 2, minWidth: 140 }} placeholder={i.tipo === "fixa" ? "Nome da conta" : "Descrição"}
                    value={i.descricao} onChange={(e) => mudar(i.key, { descricao: e.target.value })} aria-label="Descrição" />
                  <input style={{ width: 110 }} inputMode="decimal" placeholder="0,00"
                    value={i.valor} onChange={(e) => mudar(i.key, { valor: e.target.value })} aria-label="Valor (R$)" />
                  {i.tipo === "fixa" ? (
                    <input style={{ width: 90 }} type="number" min={1} max={31} title="Dia de vencimento"
                      value={i.dia} onChange={(e) => mudar(i.key, { dia: e.target.value })} aria-label="Dia de vencimento" />
                  ) : (
                    <input type="date" value={i.data} onChange={(e) => mudar(i.key, { data: e.target.value })} aria-label="Data" />
                  )}
                  {i.tipo === "variavel" && (
                    <select value={i.forma} onChange={(e) => mudar(i.key, { forma: e.target.value })} aria-label="Forma de pagamento">
                      {FORMAS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                    </select>
                  )}
                  {i.tipo !== "fixa" && catsDoTipo(i.tipo).length > 0 && (
                    <select value={i.categoriaId} onChange={(e) => mudar(i.key, { categoriaId: e.target.value })} aria-label="Categoria">
                      <option value="">— categoria —</option>
                      {catsDoTipo(i.tipo).map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                    </select>
                  )}
                  <button className="btn btn-primario" onClick={() => confirmar(i)} disabled={i.status === "salvando"}>
                    {i.status === "salvando" ? "Salvando…" : "Confirmar"}
                  </button>
                  {!i.linhas && (
                    <button className="btn" onClick={() => lerItens(i)} disabled={i.lendoItens}
                      title="Ler os lançamentos individuais do documento (fatura, extrato, nota com vários itens)">
                      <IcExtrair />{i.lendoItens ? "Lendo itens…" : "Ler itens (tabela)"}
                    </button>
                  )}
                </div>

                {i.lendoItens && <div className="skeleton" style={{ height: 120, marginTop: "0.8rem" }} />}

                {i.linhas && i.linhas.length > 0 && (
                  <div style={{ marginTop: "0.8rem", overflowX: "auto" }}>
                    <table>
                      <thead>
                        <tr>
                          <th>
                            <input type="checkbox" style={{ width: "auto" }}
                              checked={i.linhas.every((l) => l.sel)}
                              onChange={(e) => mudar(i.key, { linhas: i.linhas!.map((l) => ({ ...l, sel: e.target.checked })) })}
                              aria-label="Selecionar todos" />
                          </th>
                          <th>Descrição</th><th>Data</th><th>Categoria</th><th>Valor</th>
                        </tr>
                      </thead>
                      <tbody>
                        {i.linhas.map((l, idx) => (
                          <tr key={idx} style={{ opacity: l.sel ? 1 : 0.45 }}>
                            <td>
                              <input type="checkbox" style={{ width: "auto" }} checked={l.sel}
                                onChange={(e) => mudarLinha(i, idx, { sel: e.target.checked })} aria-label="Incluir" />
                            </td>
                            <td>
                              <input value={l.descricao} onChange={(e) => mudarLinha(i, idx, { descricao: e.target.value })}
                                style={{ minWidth: 160 }} aria-label="Descrição do item" />
                            </td>
                            <td>
                              <input type="date" value={l.data} onChange={(e) => mudarLinha(i, idx, { data: e.target.value })}
                                aria-label="Data do item" />
                            </td>
                            <td>
                              <select value={l.categoriaId} onChange={(e) => mudarLinha(i, idx, { categoriaId: e.target.value })}
                                aria-label="Categoria do item">
                                <option value="">—</option>
                                {catsDoTipo("variavel").map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                              </select>
                            </td>
                            <td>
                              <input inputMode="decimal" value={l.valor} onChange={(e) => mudarLinha(i, idx, { valor: e.target.value })}
                                style={{ width: 100 }} className="num" aria-label="Valor do item" />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <div className="linha-form" style={{ marginTop: "0.6rem", alignItems: "center" }}>
                      <strong className="num">
                        Selecionados: {brl(i.linhas.filter((l) => l.sel).reduce((s, l) => s + (paraCents(l.valor) || 0), 0))}
                        {" "}({i.linhas.filter((l) => l.sel).length} de {i.linhas.length})
                      </strong>
                      <button className="btn btn-primario" onClick={() => lancarItens(i)}
                        disabled={i.lancandoItens || i.linhas.filter((l) => l.sel).length === 0}>
                        {i.lancandoItens ? "Lançando…" : `Lançar ${i.linhas.filter((l) => l.sel).length} selecionado(s)`}
                      </button>
                      <span className="sub">Cada linha vira um gasto variável ({i.forma}) com o documento anexado.</span>
                    </div>
                  </div>
                )}
                {i.tipo !== "variavel" && i.anexoId && (
                  <p className="sub" style={{ margin: "0.4rem 0 0" }}>
                    O arquivo fica guardado em Anexos; o vínculo direto ao lançamento existe só para despesas.
                  </p>
                )}
              </>
            )}

            {i.status === "confirmado" && (
              <p className="sub" style={{ margin: 0 }}>
                {i.itensLancados
                  ? `${i.itensLancados} lançamento(s) criado(s) a partir do documento`
                  : `${TIPOS.find(([v]) => v === i.tipo)?.[1]} · ${i.descricao} · ${brl(paraCents(i.valor))}`}
              </p>
            )}

            {i.erro && <p className="erro" style={{ margin: "0.4rem 0 0" }}>{i.erro}</p>}
          </div>
        ))}
      </div>
    </>
  );
}

/* ---------- aba Planilha/OFX: importador determinístico (router /importar) ---------- */

type LinhaPlanilha = {
  data: string | null; valor_cents: number | null; descricao: string;
  sinal: "despesa" | "receita" | null; forma: string | null; categoria_id: number | null;
  regra: number[]; duplicada: boolean; motivo_dup: "banco" | "arquivo" | null;
  conta_id: number | null; erro: string | null;
};
type AnalisePlanilha = {
  formato: "ofx" | "csv";
  linhas: LinhaPlanilha[];
  resumo: { total: number; duplicadas: number; despesas: number; receitas: number };
};
type ImportacaoAnterior = {
  id: number; arquivo: string; formato: string; itens_inseridos: number;
  itens_pulados: number; criado_em: string; conta_nome: string | null;
};

// Data em qualquer um dos formatos que o backend reconhece — só para a
// TELA decidir "a 1ª linha é cabeçalho?"; a palavra final sobre o arquivo é
// sempre do parser do servidor (esta regex nunca toca parsing de valor).
const RE_DATA_PREVIEW = /^\d{4}-\d{2}-\d{2}$|^\d{1,2}[/\-]\d{1,2}[/\-]\d{4}$/;
const SEPARADORES: [string, string][] = [[",", ", vírgula"], [";", "; ponto e vírgula"], ["\t", "tab"], ["|", "| pipe"]];

/** Divide UMA linha para o preview de colunas (com aspas, sem parser: a
 *  verdade sobre o CSV inteiro é do servidor — isto só desenha selects). */
function celulasPreview(linha: string, sep: string): string[] {
  const celulas: string[] = [];
  let atual = "";
  let dentro = false;
  for (let i = 0; i < linha.length; i++) {
    const ch = linha[i];
    if (ch === '"') {
      if (dentro && linha[i + 1] === '"') { atual += '"'; i++; } else dentro = !dentro;
    } else if (ch === sep && !dentro) { celulas.push(atual); atual = ""; }
    else atual += ch;
  }
  celulas.push(atual);
  return celulas;
}

const semAcento = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function FluxoPlanilha() {
  const toast = useToast();
  const { atualizar } = useAtualizacao();
  const contas = useContasAtivas();
  const inputRef = useRef<HTMLInputElement>(null);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  const [sobre, setSobre] = useState(false);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [ehCsv, setEhCsv] = useState(false);
  const [colunasCabecalho, setColunasCabecalho] = useState<string[]>([]);
  const [nColunas, setNColunas] = useState(0);
  const [separador, setSeparador] = useState(",");
  const [mapa, setMapa] = useState({ data: "", valor: "", descricao: "" });
  const [contaId, setContaId] = useState<number | null>(null);
  const [analise, setAnalise] = useState<AnalisePlanilha | null>(null);
  const [sel, setSel] = useState<boolean[]>([]);
  const [carregando, setCarregando] = useState(false);
  const [gravando, setGravando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [resultado, setResultado] = useState<{ inseridos: number; pulados: number } | null>(null);
  const [historico, setHistorico] = useState<ImportacaoAnterior[] | null>(null);

  useEffect(() => {
    api<Categoria[]>("/categorias").then(setCategorias).catch(() => {});
  }, []);

  /** Lê o começo do CSV para desenhar o mapeamento; OFX não precisa de nada. */
  async function abrir(f: File) {
    setArquivo(f); setAnalise(null); setResultado(null); setErro(null); setHistorico(null);
    const csv = !/\.ofx$/i.test(f.name);
    setEhCsv(csv);
    setColunasCabecalho([]); setNColunas(0);
    setMapa({ data: "", valor: "", descricao: "" });
    if (!csv) return;
    try {
      const texto = await f.text();
      const primeira = texto.split(/\r?\n/).find((l) => l.trim()) ?? "";
      const celulas = primeira ? celulasPreview(primeira, separador) : [];
      setNColunas(celulas.length);
      const temCabecalho = celulas.length > 0 && !celulas.some((c) => RE_DATA_PREVIEW.test(c.trim()));
      if (temCabecalho) {
        setColunasCabecalho(celulas.map((c) => c.trim()));
        // Mesmos alias do servidor: a tela já nasce preenchida no óbvio.
        const acha = (prefixos: string[]) => celulas.find((c) => prefixos.some((p) => semAcento(c).startsWith(p))) ?? "";
        setMapa({
          data: acha(["data", "date"]),
          valor: acha(["valor", "amount", "value", "montante"]),
          descricao: acha(["descr", "name", "hist", "memo"]),
        });
      } else {
        setMapa({ data: "0", valor: "1", descricao: "2" });
      }
    } catch {
      setErro("Não deu para ler o começo do CSV.");
    }
  }

  function soltar(e: DragEvent) {
    e.preventDefault(); setSobre(false);
    const f = e.dataTransfer.files[0];
    if (f) abrir(f);
  }

  function selecionarArquivo(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) abrir(f);
    e.target.value = "";
  }

  function mudarSeparador(sep: string) {
    setSeparador(sep);
    if (arquivo && ehCsv) abrir(arquivo); // o preview muda inteiro com o separador
  }

  const opcoesColuna = colunasCabecalho.length > 0
    ? colunasCabecalho.map((c, i) => [c, c] as [string, string])
    : Array.from({ length: nColunas }, (_, i) => [String(i), `Coluna ${i + 1}`] as [string, string]);

  async function analisar() {
    if (!arquivo) return;
    if (ehCsv && (!mapa.data || !mapa.valor || !mapa.descricao)) {
      setErro("Escolha as colunas de data, valor e descrição antes de analisar.");
      return;
    }
    setCarregando(true); setErro(null); setResultado(null); setHistorico(null);
    try {
      const campos: Record<string, string> = {};
      if (contaId != null) campos.conta_id = String(contaId);
      if (ehCsv) {
        campos.separador = separador;
        const valorColuna = (v: string) => (/^\d+$/.test(v) ? Number(v) : v);
        campos.mapeamento = JSON.stringify({ data: valorColuna(mapa.data), valor: valorColuna(mapa.valor), descricao: valorColuna(mapa.descricao) });
      }
      const a = await apiUpload<AnalisePlanilha>("/importar/analisar", arquivo, campos);
      setAnalise(a);
      setSel(a.linhas.map((l) => !l.duplicada && !l.erro));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setCarregando(false);
    }
  }

  const escolhidas = (analise?.linhas ?? [])
    .map((l, i) => ({ l, i }))
    .filter(({ l, i }) => sel[i] && !l.erro && !l.duplicada && l.data && l.valor_cents != null && l.sinal);
  const somaDespesas = escolhidas.reduce((s, { l }) => s + (l.sinal === "despesa" ? (l.valor_cents ?? 0) : 0), 0);

  async function confirmar() {
    if (!arquivo || !analise || escolhidas.length === 0) return;
    setGravando(true); setErro(null);
    try {
      const r = await api<{ inseridos: number; pulados_duplicados: number }>("/importar/confirmar", {
        method: "POST",
        body: JSON.stringify({
          arquivo: arquivo.name,
          formato: analise.formato,
          // As linhas voltam no formato do analisar; o servidor RE-CHECA o dedupe
          // e RE-aplica as regras — o que a tela mostra é intenção, nunca verdade.
          linhas: escolhidas.map(({ l }) => ({
            data: l.data, valor_cents: l.valor_cents, descricao: l.descricao,
            sinal: l.sinal, conta_id: l.conta_id,
          })),
        }),
      });
      setResultado({ inseridos: r.inseridos, pulados: r.pulados_duplicados });
      toast(`${r.inseridos} lançamento(s) importado(s)` + (r.pulados_duplicados ? ` · ${r.pulados_duplicados} duplicado(s) pulado(s)` : "") + ".");
      atualizar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setGravando(false);
    }
  }

  async function verHistorico() {
    setErro(null);
    try {
      const r = await api<{ itens: ImportacaoAnterior[] }>("/importar/historico");
      setHistorico(r.itens);
    } catch (e) {
      setErro((e as Error).message);
    }
  }

  const nomeCategoria = (id: number | null) => categorias.find((c) => c.id === id)?.nome ?? null;

  return (
    <>
      <p className="sub">
        Solte um extrato OFX ou CSV do banco. O parsing é determinístico (sem IA, sem chave):
        linhas repetidas são deduplicadas contra o que já existe no app e contra o próprio
        arquivo, e as regras de automação categorizam cada linha antes de você marcar.
      </p>

      <div
        className={`dropzone${sobre ? " ativo" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
        onDragLeave={() => setSobre(false)}
        onDrop={soltar}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); inputRef.current?.click(); } }}
        aria-label="Enviar extrato (OFX ou CSV)"
      >
        <IcImportar />
        <strong>{arquivo ? arquivo.name : "Arraste o extrato aqui ou toque para escolher"}</strong>
        <span className="sub">.ofx ou .csv · até 10 MB · um arquivo por vez</span>
        <input ref={inputRef} type="file" accept=".ofx,.csv,text/csv" hidden onChange={selecionarArquivo} />
      </div>

      {arquivo && !analise && (
        <div className="card" style={{ marginTop: "0.8rem" }}>
          <div className="linha-form" style={{ flexWrap: "wrap", alignItems: "center" }}>
            <label className="sub">Conta
              <ContaSelect contas={contas} value={contaId} onChange={setContaId} ariaLabel="Conta do extrato" />
            </label>
            {ehCsv && (
              <>
                <label className="sub">Separador
                  <select value={separador} onChange={(e) => mudarSeparador(e.target.value)} aria-label="Separador do CSV">
                    {SEPARADORES.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                  </select>
                </label>
                {opcoesColuna.length > 0 && ([["data", "Data"], ["valor", "Valor"], ["descricao", "Descrição"]] as const).map(([campo, rotulo]) => (
                  <label className="sub" key={campo}>{rotulo}
                    <select value={mapa[campo]} onChange={(e) => setMapa((m) => ({ ...m, [campo]: e.target.value }))}
                      aria-label={`Coluna de ${rotulo.toLowerCase()} no CSV`}>
                      <option value="">— coluna —</option>
                      {opcoesColuna.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                    </select>
                  </label>
                ))}
              </>
            )}
            <button className="btn btn-primario" onClick={analisar} disabled={carregando || (ehCsv && opcoesColuna.length === 0)}>
              {carregando ? "Analisando…" : "Analisar"}
            </button>
          </div>
          {ehCsv && colunasCabecalho.length > 0 && (
            <p className="sub" style={{ margin: "0.5rem 0 0" }}>Cabeçalho detectado: {colunasCabecalho.join(" · ")}</p>
          )}
          {ehCsv && colunasCabecalho.length === 0 && nColunas > 0 && (
            <p className="sub" style={{ margin: "0.5rem 0 0" }}>Sem cabeçalho — mapeie pela posição das {nColunas} colunas.</p>
          )}
          {carregando && <div className="skeleton" style={{ height: 80, marginTop: "0.8rem" }} />}
        </div>
      )}

      {erro && <p className="erro" style={{ marginTop: "0.6rem" }}>{erro}</p>}

      {analise && resultado === null && (
        <div className="card" style={{ marginTop: "0.8rem" }}>
          <div className="importar-topo">
            <strong>{arquivo?.name}</strong>
            <span className="chip">{analise.formato.toUpperCase()}</span>
            {contaId != null && <span className="chip">{contas.find((c) => c.id === contaId)?.nome ?? "conta"}</span>}
            <button className="btn btn-icone" style={{ marginLeft: "auto" }} aria-label="Trocar arquivo"
              onClick={() => { setAnalise(null); setArquivo(null); setSel([]); }}><IcFechar /></button>
          </div>
          <p className="sub" style={{ margin: "0 0 0.6rem" }}>
            {analise.resumo.despesas} despesas · {analise.resumo.receitas} receitas · {analise.resumo.duplicadas} duplicada(s)
            {analise.linhas.some((l) => l.erro) && ` · ${analise.linhas.filter((l) => l.erro).length} linha(s) ilegível(is), marcar depois`}
          </p>
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>
                    <input type="checkbox" style={{ width: "auto" }} aria-label="Selecionar tudo"
                      checked={escolhidas.length > 0 && escolhidas.length === analise.linhas.filter((l) => !l.erro && !l.duplicada).length}
                      onChange={(e) => setSel(analise.linhas.map((l) => e.target.checked && !l.erro && !l.duplicada))} />
                  </th>
                  <th>Data</th><th>Descrição</th><th>Valor</th><th>Categoria</th><th>Situação</th>
                </tr>
              </thead>
              <tbody>
                {analise.linhas.map((l, i) => (
                  <tr key={i} style={{ opacity: sel[i] ? 1 : 0.45 }}>
                    <td>
                      <input type="checkbox" style={{ width: "auto" }} checked={!!sel[i]}
                        disabled={!!l.erro || l.duplicada} aria-label={`Incluir linha ${i + 1}`}
                        onChange={(e) => setSel((s) => s.map((v, j) => (j === i ? e.target.checked : v)))} />
                    </td>
                    <td className="num">{l.data ?? "—"}</td>
                    <td>{l.descricao || "—"}</td>
                    <td className="num">
                      {l.valor_cents != null ? `${l.sinal === "despesa" ? "−" : "+"}${brl(l.valor_cents)}` : "—"}
                    </td>
                    <td>
                      {l.regra.length > 0 ? (
                        <span title={`Categoria definida pela regra${l.regra.length > 1 ? "s" : ""} nº ${l.regra.join(", ")}`}>
                          {nomeCategoria(l.categoria_id) ?? "—"}
                        </span>
                      ) : (nomeCategoria(l.categoria_id) ?? "—")}
                    </td>
                    <td>
                      {l.erro ? <span className="chip" title="Sem data ou valor reconhecidos; não entra na importação">ignorar</span>
                        : l.duplicada ? <span className="chip" title={`Já existe — repetida no ${l.motivo_dup === "arquivo" ? "próprio arquivo" : "banco"}`}>duplicada: {l.motivo_dup}</span>
                        : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="linha-form" style={{ marginTop: "0.8rem", alignItems: "center" }}>
            <strong className="num">{escolhidas.length} selecionada(s) · despesas {brl(somaDespesas)}</strong>
            <button className="btn btn-primario" onClick={confirmar} disabled={gravando || escolhidas.length === 0}>
              {gravando ? "Importando…" : `Confirmar ${escolhidas.length}`}
            </button>
          </div>
        </div>
      )}

      {resultado && (
        <div className="card" style={{ marginTop: "0.8rem" }}>
          <div className="linha-form" style={{ alignItems: "center" }}>
            <span className="chip"><IcOk width={14} height={14} /> {resultado.inseridos} importado(s)</span>
            {resultado.pulados > 0 && <span className="chip">{resultado.pulados} duplicado(s) pulado(s)</span>}
            <button className="btn" onClick={verHistorico}>histórico</button>
          </div>
        </div>
      )}

      {historico && (
        <div className="card" style={{ marginTop: "0.8rem" }}>
          <strong>Importações recentes</strong>
          {historico.length === 0 && <p className="sub" style={{ margin: "0.4rem 0 0" }}>Nenhuma importação ainda.</p>}
          <table>
            <tbody>
              {historico.map((h) => (
                <tr key={h.id}>
                  <td>{h.arquivo} <span className="sub">({h.formato})</span></td>
                  <td className="sub">{h.criado_em}</td>
                  <td className="num">{h.itens_inseridos} lançado(s){h.itens_pulados > 0 ? ` · ${h.itens_pulados} pulado(s)` : ""}</td>
                  <td className="sub">{h.conta_nome ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
