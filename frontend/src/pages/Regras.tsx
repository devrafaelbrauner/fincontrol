import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, brl, hojeISO, paraCents } from "../api";
import { IcDesceu, IcEditar, IcFechar, IcMais, IcReativar, IcArquivar, IcSubiu } from "../components/icones";
import Modal from "../components/Modal";
import { useToast } from "../components/Toast";
import { useAtualizacao } from "../estado";

/** Motor de regras — espelho TS de app/regras.py. Se a matriz de operadores
 *  mudar lá, muda aqui (a API rejeita o resto com 422 legível de qualquer jeito). */
type Campo = "descricao" | "valor_cents" | "data" | "forma_pagamento";
type Op = "contem" | "igual" | "comeca_com" | "maior_igual" | "menor_igual";
type Condicao = { campo: Campo; op: Op; valor: string | number };
type Acoes = { categoria_id?: number; forma_pagamento?: string; descricao?: string };
type Regra = {
  id: number; nome: string; ativa: boolean; ordem: number;
  quando: Condicao[]; acoes: Acoes;
};
type Categoria = { id: number; nome: string; tipo: string; ativa: number };
type TesteResultado = {
  regras: { id: number; nome: string }[];
  candidato: {
    descricao: string; categoria_id: number | null; valor_cents: number | null;
    data: string | null; forma_pagamento: string | null;
  };
};

const OPS: Record<Campo, Op[]> = {
  descricao: ["contem", "igual", "comeca_com"],
  data: ["igual", "comeca_com"],
  forma_pagamento: ["igual"],
  valor_cents: ["igual", "maior_igual", "menor_igual"],
};
const ROTULO_CAMPO: Record<Campo, string> = {
  descricao: "descrição", valor_cents: "valor", data: "data", forma_pagamento: "forma de pagamento",
};
const ROTULO_OP: Record<Op, string> = {
  contem: "contém", igual: "é", comeca_com: "começa com", maior_igual: "≥", menor_igual: "≤",
};
const FORMAS = ["pix", "credito", "debito", "dinheiro", "boleto"] as const;

function textoCondicao(c: Condicao): string {
  if (c.campo === "valor_cents") return brl(Number(c.valor));
  return `“${c.valor}”`;
}

/** Resumo legível: "se descrição contém “mercado” e valor ≥ R$ 100,00 → categoria Mercado". */
function resumoRegra(r: Regra, nomeCategoria: (id: number) => string): string {
  const q = r.quando.map((c) => `${ROTULO_CAMPO[c.campo]} ${ROTULO_OP[c.op]} ${textoCondicao(c)}`).join(" e ");
  const a: string[] = [];
  if (r.acoes.categoria_id != null) a.push(`categoria ${nomeCategoria(r.acoes.categoria_id)}`);
  if (r.acoes.forma_pagamento) a.push(`forma ${r.acoes.forma_pagamento}`);
  if (r.acoes.descricao) a.push(`descrição “${r.acoes.descricao}”`);
  return `se ${q} → ${a.join(", ")}`;
}

/** Linha do construtor: `valor` mora como texto e vira o tipo do campo no submit. */
type LinhaForm = { campo: Campo; op: Op; valor: string };

type FormRegra = {
  id: number | null;
  nome: string;
  linhas: LinhaForm[];
  usarCategoria: boolean; categoriaId: string;
  usarForma: boolean; forma: string;
  usarDescricao: boolean; novaDescricao: string;
};

const FORM_VAZIO = (): FormRegra => ({
  id: null, nome: "", linhas: [{ campo: "descricao", op: "contem", valor: "" }],
  usarCategoria: true, categoriaId: "", usarForma: false, forma: "pix",
  usarDescricao: false, novaDescricao: "",
});

function regraParaForm(r: Regra): FormRegra {
  return {
    id: r.id,
    nome: r.nome,
    linhas: r.quando.map((c) => ({
      campo: c.campo, op: c.op,
      valor: c.campo === "valor_cents"
        ? (Number(c.valor) / 100).toFixed(2).replace(".", ",")
        : String(c.valor),
    })),
    usarCategoria: r.acoes.categoria_id != null,
    categoriaId: r.acoes.categoria_id != null ? String(r.acoes.categoria_id) : "",
    usarForma: r.acoes.forma_pagamento != null,
    forma: r.acoes.forma_pagamento ?? "pix",
    usarDescricao: r.acoes.descricao != null,
    novaDescricao: r.acoes.descricao ?? "",
  };
}

/** Form → payload da API. Erro = mensagem legível (a API ainda revalida). */
function formParaPayload(f: FormRegra): { nome: string; quando: Condicao[]; acoes: Acoes } | string {
  if (!f.nome.trim()) return "Dê um nome para a regra.";
  if (f.linhas.length === 0) return "A regra precisa de pelo menos uma condição.";
  const quando: Condicao[] = [];
  for (const l of f.linhas) {
    if (l.campo === "valor_cents") {
      if (!l.valor.trim()) return "Toda condição precisa de valor.";
      quando.push({ campo: l.campo, op: l.op, valor: paraCents(l.valor) });
    } else {
      if (!l.valor.trim()) return "Toda condição precisa de valor.";
      quando.push({ campo: l.campo, op: l.op, valor: l.valor.trim() });
    }
  }
  const acoes: Acoes = {};
  if (f.usarCategoria) {
    if (!f.categoriaId) return "Escolha a categoria da ação (ou desmarque a categoria).";
    acoes.categoria_id = Number(f.categoriaId);
  }
  if (f.usarForma) acoes.forma_pagamento = f.forma;
  if (f.usarDescricao) {
    if (!f.novaDescricao.trim()) return "Preencha a nova descrição (ou desmarque a ação).";
    acoes.descricao = f.novaDescricao.trim();
  }
  if (Object.keys(acoes).length === 0) return "A regra precisa de pelo menos uma ação.";
  return { nome: f.nome.trim(), quando, acoes };
}

export default function Regras() {
  const toast = useToast();
  const { versao } = useAtualizacao();
  const [regras, setRegras] = useState<Regra[]>([]);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [form, setForm] = useState<FormRegra | null>(null);
  const [testando, setTestando] = useState(false);
  const [resultado, setResultado] = useState<TesteResultado | null>(null);
  const [teste, setTeste] = useState({ descricao: "", valor: "", data: hojeISO(), forma: "" });

  const carregar = useCallback(() => {
    setCarregando(true);
    api<Regra[]>("/regras")
      .then(setRegras)
      .catch((e) => setErro(e.message))
      .finally(() => setCarregando(false));
  }, []);

  useEffect(carregar, [carregar, versao]);
  useEffect(() => {
    // Todas as categorias ativas (fixa, variável e entrada): a regra vale para
    // qualquer lançamento novo, e a ação só pode apontar para o que existe.
    api<Categoria[]>("/categorias").then((cs) => setCategorias(cs.filter((c) => c.ativa))).catch(() => {});
  }, [versao]);

  const nomeCategoria = (id: number) => categorias.find((c) => c.id === id)?.nome ?? `#${id}`;

  function aoFalhar(e: unknown) { toast((e as Error).message, "erro"); }

  async function salvar(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    const payload = formParaPayload(form);
    if (typeof payload === "string") { toast(payload, "erro"); return; }
    try {
      await api(form.id ? `/regras/${form.id}` : "/regras", {
        method: form.id ? "PATCH" : "POST",
        body: JSON.stringify(payload),
      });
      toast(form.id ? "Regra atualizada." : "Regra criada.");
      setForm(null);
      carregar();
    } catch (err) { aoFalhar(err); }
  }

  async function alternarAtiva(r: Regra) {
    try {
      await api(`/regras/${r.id}`, { method: "PATCH", body: JSON.stringify({ ativa: !r.ativa }) });
      toast(r.ativa ? "Regra desativada." : "Regra ativada.");
      carregar();
    } catch (e) { aoFalhar(e); }
  }

  /** Subir/descer: troca a posição na fila e devolve `ordem` 0..n-1 para a
   *  listagem toda — só os itens que mudaram são enviados. */
  async function mover(i: number, delta: number) {
    const nova = [...regras];
    const j = i + delta;
    if (j < 0 || j >= nova.length) return;
    [nova[i], nova[j]] = [nova[j], nova[i]];
    try {
      await Promise.all(
        nova.map((r, k) => (r.ordem !== k
          ? api(`/regras/${r.id}`, { method: "PATCH", body: JSON.stringify({ ordem: k }) })
          : Promise.resolve(null)))
      );
      carregar();
    } catch (e) { aoFalhar(e); }
  }

  async function excluir(r: Regra) {
    if (!confirm(`Excluir a regra “${r.nome}”? Lançamentos já criados não mudam.`)) return;
    try {
      await api(`/regras/${r.id}`, { method: "DELETE" });
      toast("Regra excluída.");
      carregar();
    } catch (e) { aoFalhar(e); }
  }

  async function rodarTeste(e: FormEvent) {
    e.preventDefault();
    setTestando(true);
    try {
      setResultado(await api<TesteResultado>("/regras/testar", {
        method: "POST",
        body: JSON.stringify({
          descricao: teste.descricao,
          valor_cents: teste.valor.trim() ? paraCents(teste.valor) : null,
          data: teste.data || null,
          forma_pagamento: teste.forma || null,
        }),
      }));
    } catch (err) { aoFalhar(err); }
    finally { setTestando(false); }
  }

  return (
    <>
      <p className="sub">
        Regras rodam sozinhas quando um gasto variável ou uma entrada é criado, e{" "}
        <strong>vencem a categoria escolhida na hora do lançamento</strong>. Editar um
        lançamento depois é ato seu — regra nenhuma reescreve a correção.
      </p>
      {erro && <p className="erro">{erro}</p>}

      <div className="secao-regua">
        <h3 className="secao-titulo">{regras.length} {regras.length === 1 ? "regra" : "regras"} · aplicadas nesta ordem</h3>
        <button className="btn btn-primario" onClick={() => setForm(FORM_VAZIO())}><IcMais /> Nova regra</button>
      </div>

      {carregando ? (
        <div className="skeleton" style={{ height: 180 }} />
      ) : regras.length === 0 ? (
        <p className="sub">Nenhuma regra ainda. Crie a primeira, por exemplo: “se descrição contém mercado → categoria Mercado”.</p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          {regras.map((r, i) => (
            <article key={r.id} className="ficha" style={{ display: "flex", flexDirection: "column", gap: "0.4rem", opacity: r.ativa ? 1 : 0.55 }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                <strong>{r.nome}</strong>
                {!r.ativa && <span className="badge pendente">inativa</span>}
                <span className="espaco" style={{ flex: 1 }} />
                <button className="btn btn-icone" onClick={() => mover(i, -1)} disabled={i === 0} aria-label={`Subir ${r.nome}`} title="Subir"><IcSubiu width={14} height={14} /></button>
                <button className="btn btn-icone" onClick={() => mover(i, +1)} disabled={i === regras.length - 1} aria-label={`Descer ${r.nome}`} title="Descer"><IcDesceu width={14} height={14} /></button>
                <button className="btn btn-icone" onClick={() => alternarAtiva(r)} aria-label={r.ativa ? `Desativar ${r.nome}` : `Ativar ${r.nome}`} title={r.ativa ? "Desativar" : "Ativar"}>
                  {r.ativa ? <IcArquivar /> : <IcReativar />}
                </button>
                <button className="btn btn-icone" onClick={() => setForm(regraParaForm(r))} aria-label={`Editar ${r.nome}`} title="Editar"><IcEditar /></button>
                <button className="btn btn-icone btn-perigo" onClick={() => excluir(r)} aria-label={`Excluir ${r.nome}`} title="Excluir"><IcFechar /></button>
              </div>
              <p className="sub" style={{ fontSize: "0.85rem" }}>{resumoRegra(r, nomeCategoria)}</p>
            </article>
          ))}
        </div>
      )}

      <section className="ficha" style={{ marginTop: "1.2rem", display: "flex", flexDirection: "column", gap: "0.6rem" }}>
        <h3 className="secao-titulo">Testar</h3>
        <p className="sub" style={{ fontSize: "0.85rem" }}>
          Simule um lançamento e veja o que as regras ativas fariam com ele — sem criar nada.
        </p>
        <form onSubmit={rodarTeste} className="campos">
          <div className="campo"><label htmlFor="t-descricao">Descrição</label>
            <input id="t-descricao" value={teste.descricao} placeholder="Supermercado X" onChange={(e) => setTeste({ ...teste, descricao: e.target.value })} /></div>
          <div className="grid-2">
            <div className="campo"><label htmlFor="t-valor">Valor (R$)</label>
              <input id="t-valor" inputMode="decimal" value={teste.valor} placeholder="85,90" onChange={(e) => setTeste({ ...teste, valor: e.target.value })} /></div>
            <div className="campo"><label htmlFor="t-data">Data</label>
              <input id="t-data" type="date" value={teste.data} onChange={(e) => setTeste({ ...teste, data: e.target.value })} /></div>
          </div>
          <div className="campo"><label htmlFor="t-forma">Forma de pagamento</label>
            <select id="t-forma" value={teste.forma} onChange={(e) => setTeste({ ...teste, forma: e.target.value })}>
              <option value="">sem forma</option>
              {FORMAS.map((f) => <option key={f} value={f}>{f}</option>)}
            </select></div>
          <button className="btn btn-primario" type="submit" disabled={testando}>{testando ? "Testando…" : "Rodar regras"}</button>
        </form>
        {resultado && (
          <div>
            {resultado.regras.length === 0 ? (
              <p className="sub">Nenhuma regra casaria — o lançamento entra como está.</p>
            ) : (
              <p className="sub">
                Casariam: {resultado.regras.map((r) => <span key={r.id} className="chip" style={{ marginRight: "0.3rem" }}>{r.nome}</span>)}
              </p>
            )}
            <p className="sub" style={{ fontSize: "0.85rem" }}>
              Resultado: “{resultado.candidato.descricao}”
              {resultado.candidato.categoria_id != null ? ` · categoria ${nomeCategoria(resultado.candidato.categoria_id)}` : " · sem categoria"}
              {resultado.candidato.forma_pagamento ? ` · ${resultado.candidato.forma_pagamento}` : ""}
            </p>
          </div>
        )}
      </section>

      <Modal titulo={form?.id ? "Editar regra" : "Nova regra"} aberto={!!form} aoFechar={() => setForm(null)}>
        {form && (
          <form onSubmit={salvar} className="campos">
            <div className="campo"><label htmlFor="rg-nome">Nome</label>
              <input id="rg-nome" value={form.nome} placeholder="Mercado pela descrição" autoFocus
                onChange={(e) => setForm({ ...form, nome: e.target.value })} required /></div>

            <h4 style={{ margin: "0.2rem 0 0" }}>Se todas as condições valerem</h4>
            {form.linhas.map((l, i) => (
              <div key={i} className="linha-form" style={{ display: "flex", gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
                <div className="campo" style={{ flex: 1, minWidth: 130 }}>
                  <label htmlFor={`rg-campo-${i}`}>Campo</label>
                  <select id={`rg-campo-${i}`} value={l.campo} onChange={(e) => {
                    const campo = e.target.value as Campo;
                    setForm({ ...form, linhas: form.linhas.map((x, k) => (k === i ? { ...x, campo, op: OPS[campo][0], valor: "" } : x)) });
                  }}>
                    {(Object.keys(ROTULO_CAMPO) as Campo[]).map((c) => <option key={c} value={c}>{ROTULO_CAMPO[c]}</option>)}
                  </select>
                </div>
                <div className="campo" style={{ flex: 1, minWidth: 120 }}>
                  <label htmlFor={`rg-op-${i}`}>Operador</label>
                  <select id={`rg-op-${i}`} value={l.op} onChange={(e) =>
                    setForm({ ...form, linhas: form.linhas.map((x, k) => (k === i ? { ...x, op: e.target.value as Op } : x)) })}>
                    {OPS[l.campo].map((o) => <option key={o} value={o}>{ROTULO_OP[o]}</option>)}
                  </select>
                </div>
                <div className="campo" style={{ flex: 2, minWidth: 150 }}>
                  <label htmlFor={`rg-valor-${i}`}>Valor</label>
                  {l.campo === "forma_pagamento" ? (
                    <select id={`rg-valor-${i}`} value={l.valor} onChange={(e) =>
                      setForm({ ...form, linhas: form.linhas.map((x, k) => (k === i ? { ...x, valor: e.target.value } : x)) })}>
                      {FORMAS.map((f) => <option key={f} value={f}>{f}</option>)}
                    </select>
                  ) : l.campo === "data" && l.op === "igual" ? (
                    <input id={`rg-valor-${i}`} type="date" value={l.valor} onChange={(e) =>
                      setForm({ ...form, linhas: form.linhas.map((x, k) => (k === i ? { ...x, valor: e.target.value } : x)) })} />
                  ) : (
                    <input id={`rg-valor-${i}`}
                      inputMode={l.campo === "valor_cents" ? "decimal" : undefined}
                      placeholder={l.campo === "valor_cents" ? "100,00" : l.campo === "data" ? "2026 ou 2026-11" : "palavra ou trecho"}
                      value={l.valor} onChange={(e) =>
                        setForm({ ...form, linhas: form.linhas.map((x, k) => (k === i ? { ...x, valor: e.target.value } : x)) })} required />
                  )}
                </div>
                <button type="button" className="btn btn-icone btn-perigo" aria-label="Remover condição" title="Remover condição"
                  onClick={() => setForm({ ...form, linhas: form.linhas.filter((_, k) => k !== i) })}
                  disabled={form.linhas.length === 1}><IcFechar width={15} height={15} /></button>
              </div>
            ))}
            <button type="button" className="btn" style={{ alignSelf: "flex-start" }}
              onClick={() => setForm({ ...form, linhas: [...form.linhas, { campo: "descricao", op: "contem", valor: "" }] })}>
              <IcMais /> Adicionar condição
            </button>

            <h4 style={{ margin: "0.2rem 0 0" }}>Então</h4>
            <label className="campo" style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexDirection: "row" }}>
              <input type="checkbox" checked={form.usarCategoria} onChange={(e) => setForm({ ...form, usarCategoria: e.target.checked })} />
              <span>Definir categoria</span>
              <select value={form.categoriaId} disabled={!form.usarCategoria} style={{ flex: 1 }}
                onChange={(e) => setForm({ ...form, categoriaId: e.target.value })}>
                <option value="">escolher…</option>
                {categorias.map((c) => <option key={c.id} value={c.id}>{c.nome} ({c.tipo})</option>)}
              </select>
            </label>
            <label className="campo" style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexDirection: "row" }}>
              <input type="checkbox" checked={form.usarForma} onChange={(e) => setForm({ ...form, usarForma: e.target.checked })} />
              <span>Definir forma</span>
              <select value={form.forma} disabled={!form.usarForma} style={{ flex: 1 }}
                onChange={(e) => setForm({ ...form, forma: e.target.value })}>
                {FORMAS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
            <label className="campo" style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexDirection: "row" }}>
              <input type="checkbox" checked={form.usarDescricao} onChange={(e) => setForm({ ...form, usarDescricao: e.target.checked })} />
              <span>Reescrever descrição</span>
              <input value={form.novaDescricao} disabled={!form.usarDescricao} style={{ flex: 2 }} placeholder="Transporte — app"
                onChange={(e) => setForm({ ...form, novaDescricao: e.target.value })} />
            </label>
            {form.usarDescricao && (
              <p className="sub" style={{ fontSize: "0.8rem" }}>Atenção: quem vier depois na fila lê a descrição nova — é assim que encadeia.</p>
            )}

            <div className="acoes-modal">
              <button className="btn btn-primario" type="submit">Salvar</button>
              <button className="btn" type="button" onClick={() => setForm(null)}>Cancelar</button>
            </div>
          </form>
        )}
      </Modal>
    </>
  );
}
