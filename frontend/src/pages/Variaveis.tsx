import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, brl, ehConflito, paraCents } from "../api";
import AnexoCampo from "../components/AnexoCampo";
import ContaSelect, { useContasAtivas } from "../components/ContaSelect";
import { IcBusca, IcExcluirSerie, IcExpandir, IcExportar, IcExtrair, IcFechar, IcMais, IcReativar, IcVariaveis } from "../components/icones";
import Modal from "../components/Modal";
import { useToast } from "../components/Toast";
import { useAtualizacao, useCompetencia } from "../estado";
import ValorHero from "../components/ValorHero";

const ultimoDia = (comp: string) => new Date(Number(comp.slice(0, 4)), Number(comp.slice(5)), 0).getDate();

// Limite do backend (DesdobrarIn): 2..10 parcelas. Espelhado aqui para a tela
// não oferecer uma linha que o POST recusaria.
const LINHAS_MAX = 10;

type Variavel = {
  id: number;
  versao: number;
  descricao: string;
  valor_cents: number;
  data: string;
  forma_pagamento: string | null;
  anexo_id: number | null;
  categoria_id: number | null;
  conta_id: number | null;
  conta_nome: string | null;
  parcelamento_id: number | null;
  parcela_num: number | null;
  parcelas_total: number | null;
  parcelamento_versao: number | null;
  // Desdobramento (migration 022): filho aponta o pai; o PAI desdobrado some
  // das listagens, então a única porta visível para desfazer é um filho.
  pai_id: number | null;
  pai_descricao: string | null;
};
type Categoria = { id: number; nome: string; tipo: string };

type LinhaDesdobrar = { valor: string; categoria: number | null; descricao: string };

export default function Variaveis() {
  const toast = useToast();
  const { competencia } = useCompetencia();
  const { versao, atualizar } = useAtualizacao();
  const [itens, setItens] = useState<Variavel[]>([]);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  const contas = useContasAtivas();
  const [total, setTotal] = useState(0);
  const [busca, setBusca] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [categorizando, setCategorizando] = useState(false);
  const requisicao = useRef(0);

  const carregar = useCallback(() => {
    const id = ++requisicao.current;
    setCarregando(true);
    const ate = `${competencia}-${String(ultimoDia(competencia)).padStart(2, "0")}`;
    api<{ itens: Variavel[]; total_cents: number }>(`/variaveis?de=${competencia}-01&ate=${ate}`)
      .then((r) => { if (id !== requisicao.current) return; setItens(r.itens); setTotal(r.total_cents); })
      .catch((e) => { if (id === requisicao.current) setErro(e.message); })
      .finally(() => { if (id === requisicao.current) setCarregando(false); });
    api<Categoria[]>("/categorias").then((cs) => setCategorias(cs.filter((c) => c.tipo === "variavel"))).catch(() => {});
  }, [competencia]);

  useEffect(carregar, [carregar, versao]);

  const semCategoria = itens.filter((i) => i.categoria_id == null).length;

  /** 409 = outro aparelho editou; recarrega para mostrar a versão atual. */
  function aoFalhar(e: unknown) {
    toast((e as Error).message, ehConflito(e) ? undefined : "erro");
    if (ehConflito(e)) carregar();
  }

  function exportarCSV() {
    const nomeCat = new Map(categorias.map((c) => [c.id, c.nome] as const));
    const esc = (s: string) => `"${s.replace(/"/g, '""')}"`;
    const linhas = [
      ["Data", "Descrição", "Categoria", "Forma", "Valor (R$)"].join(";"),
      ...filtrados.map((i) => [
        i.data,
        esc(i.descricao),
        esc(i.categoria_id != null ? nomeCat.get(i.categoria_id) ?? "" : ""),
        i.forma_pagamento ?? "",
        (i.valor_cents / 100).toFixed(2).replace(".", ","),
      ].join(";")),
    ];
    const blob = new Blob(["﻿" + linhas.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `variaveis-${competencia}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function categorizarTudo() {
    setCategorizando(true);
    try {
      const r = await api<{ categorizados: number; total: number }>("/ia/categorizar-lote", { method: "POST", body: "{}" });
      toast(r.categorizados > 0 ? `${r.categorizados} gasto(s) categorizado(s) pela IA.` : "Nada para categorizar.");
      atualizar();
    } catch (e) { toast((e as Error).message, "erro"); }
    finally { setCategorizando(false); }
  }

  const filtrados = useMemo(
    () => itens.filter((i) => i.descricao.toLowerCase().includes(busca.toLowerCase())),
    [itens, busca]
  );

  async function excluir(i: Variavel) {
    const pergunta = i.parcelamento_id != null
      ? `Excluir só esta parcela (${i.parcela_num}/${i.parcelas_total})? As outras continuam lançadas.`
      : "Excluir este lançamento?";
    if (!confirm(pergunta)) return;
    try {
      await api(`/variaveis/${i.id}`, { method: "DELETE", headers: { "If-Match": String(i.versao) } });
      toast("Lançamento excluído.");
      atualizar();
    } catch (e) { aoFalhar(e); }
  }

  async function excluirParcelamento(i: Variavel) {
    if (!confirm(`Excluir a compra parcelada "${i.descricao}" INTEIRA — todas as ${i.parcelas_total} parcelas, incluindo as de meses passados e futuros?`)) return;
    try {
      const r = await api<{ parcelas_removidas: number }>(`/variaveis/parcelado/${i.parcelamento_id}`,
        { method: "DELETE", headers: { "If-Match": String(i.parcelamento_versao) } });
      toast(`Compra parcelada excluída (${r.parcelas_removidas} parcelas).`);
      atualizar();
    } catch (e) { aoFalhar(e); }
  }

  async function definirAnexo(id: number, anexoId: number | null, versao: number) {
    await api(`/variaveis/${id}`, { method: "PATCH", body: JSON.stringify({ anexo_id: anexoId }), headers: { "If-Match": String(versao) } });
    carregar();
  }

  async function definirCategoria(item: Variavel, categoriaId: number | null) {
    // Parcela: sem perguntar, mudar só um mês deixaria a MESMA compra com
    // categorias diferentes entre os meses — e as análises por categoria
    // ficariam inconsistentes sem ninguém perceber.
    const todas = item.parcelamento_id != null &&
      confirm(`Aplicar a nova categoria às ${item.parcelas_total} parcelas desta compra?\n\nOK = todas as parcelas · Cancelar = só esta (${item.parcela_num}/${item.parcelas_total})`);
    setItens((l) => l.map((i) => (
      i.id === item.id || (todas && i.parcelamento_id === item.parcelamento_id) ? { ...i, categoria_id: categoriaId } : i
    )));
    try {
      if (todas) {
        await api(`/variaveis/parcelado/${item.parcelamento_id}`,
          { method: "PATCH", body: JSON.stringify({ categoria_id: categoriaId }), headers: { "If-Match": String(item.parcelamento_versao) } });
      } else {
        await api(`/variaveis/${item.id}`,
          { method: "PATCH", body: JSON.stringify({ categoria_id: categoriaId }), headers: { "If-Match": String(item.versao) } });
      }
      atualizar();
    } catch (e) { aoFalhar(e); carregar(); }
  }

  /** Vínculo conta × lançamento (migration 021). Sem pergunta de grupo: ao
   *  contrário da categoria, conta é por parcela — cada mês sai de um
   *  instrumento possível, e trocar o cartão de um único mês é legítimo. */
  async function definirConta(item: Variavel, contaId: number | null) {
    const escolhida = contaId == null ? null : contas.find((c) => c.id === contaId) ?? null;
    setItens((l) => l.map((i) => (i.id === item.id
      ? { ...i, conta_id: contaId, conta_nome: escolhida?.nome ?? null }
      : i)));
    try {
      await api(`/variaveis/${item.id}`,
        { method: "PATCH", body: JSON.stringify({ conta_id: contaId }), headers: { "If-Match": String(item.versao) } });
      atualizar();
    } catch (e) { aoFalhar(e); carregar(); }
  }

  // ---------- desdobramento (migration 022) ----------
  const [desdobrando, setDesdobrando] = useState<Variavel | null>(null);
  const [linhas, setLinhas] = useState<LinhaDesdobrar[]>([]);

  function abrirDesdobrar(i: Variavel) {
    // Abre com duas metades iguais (o centavo ímpar fica na primeira): a soma
    // já fecha quando o modal abre, e o trabalho é só ajustar a divisão.
    const metade = Math.floor(i.valor_cents / 2);
    const resto = i.valor_cents - metade;
    const reais = (c: number) => (c / 100).toFixed(2).replace(".", ",");
    setLinhas([
      { valor: reais(resto), categoria: null, descricao: "" },
      { valor: reais(metade), categoria: null, descricao: "" },
    ]);
    setDesdobrando(i);
  }

  /** null = alguma linha ilegível (o botão fica desabilitado, sem mentira na soma). */
  const somaLinhas = useMemo(() => {
    let total = 0;
    for (const l of linhas) {
      if (!l.valor.trim()) return null;
      const c = paraCents(l.valor);
      if (Number.isNaN(c)) return null;
      total += c;
    }
    return total;
  }, [linhas]);

  function mudarLinha(idx: number, campo: Partial<LinhaDesdobrar>) {
    setLinhas((ls) => ls.map((l, k) => (k === idx ? { ...l, ...campo } : l)));
  }

  async function salvarDesdobrar() {
    if (!desdobrando || somaLinhas === null || somaLinhas !== desdobrando.valor_cents || linhas.length < 2) return;
    try {
      await api(`/variaveis/${desdobrando.id}/desdobrar`, {
        method: "POST",
        body: JSON.stringify({
          parcelas: linhas.map((l) => ({
            valor_cents: paraCents(l.valor),
            categoria_id: l.categoria,
            descricao: l.descricao.trim() || null,
          })),
        }),
        headers: { "If-Match": String(desdobrando.versao) },
      });
      toast(`Desdobrado em ${linhas.length} parcelas.`);
      setDesdobrando(null);
      atualizar();
    } catch (e) { aoFalhar(e); }
  }

  async function desfazerDesdobramento(i: Variavel) {
    if (i.pai_id == null) return;
    if (!confirm(`Desfazer o desdobramento de "${i.pai_descricao ?? "lançamento original"}"?\n\n`
      + "As parcelas (↳) desta divisão são apagadas e o lançamento original volta à lista "
      + "com o valor que tinha antes do desdobramento.")) return;
    try {
      const r = await api<{ filhos_removidos: number }>(`/variaveis/${i.pai_id}/desfazer-desdobramento`,
        { method: "POST" });
      toast(`Desdobramento desfeito: ${r.filhos_removidos} parcela(s) removida(s), original restaurado.`);
      atualizar();
    } catch (e) { aoFalhar(e); }
  }

  return (
    <>
      <div className="visao-hero" style={{ marginBottom: "26px" }}>
        <div className="eyebrow">Gasto variável no mês</div>
        <div className="hero-linha">
          <span className="hero-valor num" style={{ color: "var(--negative)" }}><ValorHero cents={total} /></span>
        </div>
        <p className="leitura">
          {itens.length} {itens.length === 1 ? "lançamento" : "lançamentos"} nesta competência. Troque o mês no topo,
          ou use “Transação” para lançar.
        </p>
      </div>

      <div style={{ display: "flex", gap: "0.6rem", marginBottom: "1rem", flexWrap: "wrap" }}>
        <div className="card" style={{ flex: 1, minWidth: 180, padding: "0.4rem 0.6rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <IcBusca /><input placeholder="Buscar por descrição…" value={busca} onChange={(e) => setBusca(e.target.value)}
            aria-label="Buscar" style={{ border: "none", background: "transparent", padding: "0.35rem 0" }} />
        </div>
        {semCategoria > 0 && categorias.length > 0 && (
          <button className="btn" onClick={categorizarTudo} disabled={categorizando} title="Categorizar com IA os gastos sem categoria">
            <IcExtrair />{categorizando ? "Categorizando…" : `Categorizar ${semCategoria} com IA`}
          </button>
        )}
        {filtrados.length > 0 && (
          <button className="btn" onClick={exportarCSV} title="Exportar para CSV"><IcExportar />CSV</button>
        )}
      </div>
      {erro && <p className="erro">{erro}</p>}

      {carregando ? (
        <div className="skeleton" style={{ height: 220 }} />
      ) : filtrados.length === 0 ? (
        <p className="sub">Nenhum gasto {busca ? "encontrado" : "lançado ainda"}.</p>
      ) : (
        <div className="tabela-lisa">
          <table>
            <thead><tr><th>Data</th><th>Descrição</th><th>Categoria</th><th>Conta</th><th>Forma</th><th>Valor</th><th>Comprovante</th><th></th></tr></thead>
            <tbody>
              {filtrados.map((i) => {
                const pendente = i.id < 0;
                return (
                <tr key={i.id}>
                  <td>{new Date(i.data + "T00:00").toLocaleDateString("pt-BR")}</td>
                  <td>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                      {i.pai_id != null && (
                        <span aria-hidden title="Parcela de um desdobramento" style={{ opacity: 0.7 }}>↳</span>
                      )}
                      <IcVariaveis /> {i.descricao}
                      {i.parcela_num != null && (
                        <span className="chip" title={`Parcela ${i.parcela_num} de ${i.parcelas_total}`}>{i.parcela_num}/{i.parcelas_total}</span>
                      )}
                      {i.pai_id != null && i.pai_descricao && (
                        <span className="chip" title={`Desdobramento de: ${i.pai_descricao}`}>
                          {i.pai_descricao.length > 22 ? `${i.pai_descricao.slice(0, 22)}…` : i.pai_descricao}
                        </span>
                      )}
                      {pendente && <span className="chip">pendente</span>}
                    </span>
                  </td>
                  <td>
                    <select value={i.categoria_id ?? ""} onChange={(e) => definirCategoria(i, e.target.value ? Number(e.target.value) : null)}
                      aria-label={`Categoria de ${i.descricao}`} style={{ padding: "0.3rem 0.5rem", fontSize: "0.82rem" }}
                      disabled={pendente}>
                      <option value="">—</option>
                      {categorias.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                    </select>
                  </td>
                  <td>
                    {i.conta_id != null && !contas.some((c) => c.id === i.conta_id) ? (
                      // Conta arquivada: o nome veio na listagem, e some do
                      // seletor (que oferece só as ativas). Mostra em texto —
                      // desvincular às cegas seria pior que não mostrar nada.
                      <span className="chip" title="Conta arquivada">{i.conta_nome ?? "arquivada"}</span>
                    ) : (
                      <ContaSelect contas={contas} value={i.conta_id} disabled={pendente}
                        onChange={(c) => definirConta(i, c)} ariaLabel={`Conta de ${i.descricao}`} />
                    )}
                  </td>
                  <td>{i.forma_pagamento && <span className="chip">{i.forma_pagamento}</span>}</td>
                  <td className="num negativo">{brl(i.valor_cents)}</td>
                  <td>{pendente ? null : <AnexoCampo anexoId={i.anexo_id} onChange={(a) => definirAnexo(i.id, a, i.versao)} />}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {!pendente && i.pai_id == null && i.valor_cents > 0 && (
                      <button className="btn btn-icone" onClick={() => abrirDesdobrar(i)}
                        aria-label="Desdobrar em parcelas"
                        title="Desdobrar em parcelas (a soma tem de bater com o valor original)"><IcExpandir /></button>
                    )}
                    {!pendente && i.pai_id != null && (
                      <button className="btn btn-icone" onClick={() => desfazerDesdobramento(i)}
                        aria-label="Desfazer desdobramento"
                        title="Desfazer desdobramento — apaga as parcelas e restaura o lançamento original"><IcReativar /></button>
                    )}
                    {!pendente && (
                      <button className="btn btn-icone btn-perigo" onClick={() => excluir(i)}
                        aria-label={i.parcelamento_id != null ? "Excluir esta parcela" : "Excluir"}
                        title={i.parcelamento_id != null ? "Excluir só esta parcela" : "Excluir"}><IcFechar /></button>
                    )}
                    {!pendente && i.parcelamento_id != null && (
                      <button className="btn btn-icone btn-perigo" onClick={() => excluirParcelamento(i)}
                        aria-label="Excluir a compra parcelada inteira" title="Excluir a compra parcelada inteira (todas as parcelas)"><IcExcluirSerie /></button>
                    )}
                  </td>
                </tr>
              );})}
            </tbody>
          </table>
        </div>
      )}

      <Modal aberto={!!desdobrando} aoFechar={() => setDesdobrando(null)}
        titulo={desdobrando ? `Desdobrar — ${desdobrando.descricao}` : ""}>
        {desdobrando && (
          <div className="form">
            <p className="sub" style={{ fontSize: "0.82rem" }}>
              Divide este gasto em parcelas que somam exatamente {brl(desdobrando.valor_cents)}. Cada
              parcela entra como lançamento normal (↳ na lista), editável e recategorizável. Categoria
              em “Herdar” mantém a do original.
            </p>
            {linhas.map((l, idx) => (
              <div key={idx} className="linha-form" style={{ gap: "0.5rem", alignItems: "center" }}>
                <input aria-label={`Valor da parcela ${idx + 1}`} value={l.valor}
                  onChange={(e) => mudarLinha(idx, { valor: e.target.value })}
                  inputMode="decimal" placeholder="0,00" style={{ width: "7rem", flex: "0 0 auto" }} />
                <select aria-label={`Categoria da parcela ${idx + 1}`} value={l.categoria ?? ""}
                  onChange={(e) => mudarLinha(idx, { categoria: e.target.value ? Number(e.target.value) : null })}
                  style={{ flex: "0 0 auto", padding: "0.35rem 0.5rem", fontSize: "0.82rem" }}>
                  <option value="">Herdar categoria</option>
                  {categorias.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                </select>
                <input aria-label={`Descrição da parcela ${idx + 1}`} value={l.descricao}
                  onChange={(e) => mudarLinha(idx, { descricao: e.target.value })}
                  placeholder="Descrição (opcional)" style={{ flex: 1, minWidth: 0 }} />
                <button type="button" className="btn btn-icone btn-perigo"
                  aria-label={`Remover parcela ${idx + 1}`} title="Remover esta linha"
                  disabled={linhas.length <= 2}
                  onClick={() => setLinhas((ls) => ls.filter((_, k) => k !== idx))}><IcFechar /></button>
              </div>
            ))}
            {linhas.length < LINHAS_MAX && (
              <button type="button" className="btn" style={{ alignSelf: "flex-start" }}
                onClick={() => setLinhas((ls) => [...ls, { valor: "0,00", categoria: null, descricao: "" }])}>
                <IcMais /> Adicionar parcela
              </button>
            )}
            <div className="num" style={{ fontSize: "1.05rem" }}>
              Soma: {somaLinhas === null ? "—" : brl(somaLinhas)} · original {brl(desdobrando.valor_cents)}
              {somaLinhas !== null && somaLinhas !== desdobrando.valor_cents && (
                <span className="sub" style={{ fontSize: "0.8rem", marginLeft: "0.4rem" }}>
                  {somaLinhas < desdobrando.valor_cents
                    ? `faltam ${brl(desdobrando.valor_cents - somaLinhas)}`
                    : `sobram ${brl(somaLinhas - desdobrando.valor_cents)}`}
                </span>
              )}
            </div>
            <button className="btn btn-primario" onClick={salvarDesdobrar}
              disabled={somaLinhas === null || somaLinhas !== desdobrando.valor_cents || linhas.length < 2}
              title={somaLinhas !== desdobrando.valor_cents
                ? "A soma das parcelas precisa bater exatamente com o valor original" : undefined}>
              Desdobrar em {linhas.length} parcelas
            </button>
          </div>
        )}
      </Modal>
    </>
  );
}
