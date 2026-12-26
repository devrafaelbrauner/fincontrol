import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, brl, competenciaAtual, hojeISO, paraCents } from "../api";
import { IcArquivar, IcEditar, IcFechar, IcMais, IcReativar, IcRecursos } from "../components/icones";
import Modal from "../components/Modal";
import { useToast } from "../components/Toast";
import { useAtualizacao, useCompetencia } from "../estado";

type Conta = {
  id: number;
  banco: string;
  nome: string;
  ativa: boolean;
  tipo: string;
  fechamento_dia: number | null;
  vencimento_dia: number | null;
  saldo_cents: number | null;
  saldo_anterior_cents: number | null;
  variacao_cents: number | null;
  variacao_pct: number | null;
  pct_do_total: number | null;
  atualizado_em: string | null;
  versao: number;
};

// Rótulos dos tipos da migration 021. Os VALORES são os do CHECK do schema —
// trocar aqui sem trocar lá quebra na escrita, e é por isso que a lista vive
// junto do resto do schema em vez de espiada de uma UI isolada.
const TIPOS: [string, string][] = [
  ["corrente", "Conta corrente"],
  ["poupanca", "Poupança"],
  ["cartao", "Cartão de crédito"],
  ["dinheiro", "Dinheiro"],
  ["outro", "Outro"],
];
const rotuloTipo = (t: string) => TIPOS.find(([v]) => v === t)?.[1] ?? t;

type CompraFatura = {
  id: number;
  descricao: string;
  valor_cents: number;
  data: string;
  forma_pagamento: string | null;
  categoria_nome: string | null;
};

type Fatura = {
  conta_id: number;
  conta_nome: string;
  competencia: string;
  fechamento_dia: number;
  janela: { inicio: string; fim: string };
  compras: CompraFatura[];
  subtotal_cents: number;
  // Quitações (migration 022): transferências com destino neste cartão na
  // mesma janela. Aditivo — o subtotal continua sendo só compras.
  pagamentos: PagamentoFatura[];
  pagamentos_cents: number;
  vencimento: string | null;
};

type PagamentoFatura = {
  id: number;
  valor_cents: number;
  data: string;
  descricao: string | null;
  origem_nome: string;
};

type Transferencia = {
  id: number;
  data: string;
  valor_cents: number;
  conta_origem_id: number;
  conta_destino_id: number;
  descricao: string | null;
  origem_nome: string;
  destino_nome: string;
  destino_tipo: string;
  versao: number;
};

type Resumo = {
  itens: Conta[];
  total_cents: number;
  variacao_total_cents: number | null;
  variacao_total_pct: number | null;
  contas_sem_saldo: number;
};

type Reconciliacao = {
  competencia: string;
  variacao_saldos_cents: number;
  explicado_lancamentos_cents: number;
  diferenca_cents: number;
  contas_medidas: number;
};

type Leitura = {
  id: number;
  valor_cents: number;
  registrado_em: string;
  observacao: string | null;
  variacao_cents: number | null;
  variacao_pct: number | null;
};

/** 'YYYY-MM-DD HH:MM:SS' (fuso do app) → '05/08/2026 16:42'. Sem `new Date()`:
 *  a string não tem fuso, e o Date a interpretaria como local/UTC conforme o
 *  navegador, deslocando a hora que o próprio servidor carimbou. */
function dataHora(iso: string): string {
  const [d, h] = iso.split(" ");
  const [a, m, dia] = d.split("-");
  return `${dia}/${m}/${a}${h ? ` ${h.slice(0, 5)}` : ""}`;
}

/** 'YYYY-MM-DD' → 'DD/MM/AAAA' por recorte de string: datas sem hora não têm
 *  fuso, e `new Date` reinventaria o problema que `dataHora` acima já documenta. */
function diaMes(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;
}

/** Variação com sinal explícito — "+" não sai do brl() e é o que diferencia
 *  ganho de perda numa lista lida de relance. */
function Variacao({ cents, pct }: { cents: number | null; pct: number | null }) {
  if (cents === null) return <span className="sub">primeira leitura</span>;
  if (cents === 0) return <span className="sub">sem variação</span>;
  const sobe = cents > 0;
  return (
    <span style={{ color: sobe ? "var(--positive)" : "var(--negative)", fontWeight: 500 }}>
      {sobe ? "+" : "−"}{brl(Math.abs(cents))}
      {pct !== null && ` (${sobe ? "+" : "−"}${Math.abs(pct).toFixed(1)}%)`}
    </span>
  );
}

export default function Recursos() {
  const toast = useToast();
  const { versao } = useAtualizacao();
  const { competencia } = useCompetencia();
  const [recon, setRecon] = useState<Reconciliacao | null>(null);
  const [dados, setDados] = useState<Resumo | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [verArquivadas, setVerArquivadas] = useState(false);

  const [novaAberta, setNovaAberta] = useState(false);
  const [banco, setBanco] = useState("");
  const [nome, setNome] = useState("");
  const [saldoInicial, setSaldoInicial] = useState("");
  const [tipo, setTipo] = useState("corrente");
  const [fechamento, setFechamento] = useState("");
  const [vencimento, setVencimento] = useState("");

  // Fatura do cartão: modal com mês próprio — a fatura que se consulta é a do
  // ciclo do cartão, não a competência do topo do app (elas coincidem hoje e
  // vão divergir na cabeça de quem olha a fatura de julho em agosto).
  const [faturaConta, setFaturaConta] = useState<Conta | null>(null);
  const [faturaComp, setFaturaComp] = useState(competenciaAtual());
  const [fatura, setFatura] = useState<Fatura | null>(null);

  // Transferências (migration 022): o modal abre COM a conta de origem — o
  // botão vive na conta que "tem" a transferência. `transfEditando` é a
  // linha em edição (PATCH com a versão lida na listagem); null = nova.
  const [transferencias, setTransferencias] = useState<Transferencia[]>([]);
  const [transfAberta, setTransfAberta] = useState(false);
  const [transfOrigem, setTransfOrigem] = useState<Conta | null>(null);
  const [transfEditando, setTransfEditando] = useState<Transferencia | null>(null);
  const [tfValor, setTfValor] = useState("");
  const [tfData, setTfData] = useState(hojeISO());
  const [tfDestino, setTfDestino] = useState<number | null>(null);
  const [tfDesc, setTfDesc] = useState("");

  const [atualizando, setAtualizando] = useState<Conta | null>(null);
  const [modo, setModo] = useState<"total" | "delta">("total");
  const [valor, setValor] = useState("");
  const [sentido, setSentido] = useState<"mais" | "menos">("mais");
  const [obs, setObs] = useState("");

  const [expandida, setExpandida] = useState<number | null>(null);
  const [historico, setHistorico] = useState<Leitura[]>([]);

  const carregar = useCallback(async () => {
    setCarregando(true);
    try {
      // Transferências vêm junto: o botão "Transferir" por conta e a seção de
      // últimas precisam das mesmas contas já carregadas, e uma segunda
      // ida ao servidor por tela é desperdício que ninguém vê.
      const [resumo, transf] = await Promise.all([
        api<Resumo>(`/contas-bancarias?incluir_arquivadas=${verArquivadas}`),
        api<{ itens: Transferencia[] }>("/transferencias"),
      ]);
      setDados(resumo);
      setTransferencias(transf.itens);
      setErro(null);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setCarregando(false);
    }
    // `versao` (de useAtualizacao) só serve de gatilho para recarregar; o corpo não a lê.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [verArquivadas, versao]);

  useEffect(() => { carregar(); }, [carregar]);

  async function criarConta(e: FormEvent) {
    e.preventDefault();
    const corpo: Record<string, unknown> = { banco, nome, tipo };
    if (saldoInicial.trim()) {
      const c = paraCents(saldoInicial);
      if (Number.isNaN(c)) { toast("Saldo inicial inválido.", "erro"); return; }
      corpo.saldo_inicial_cents = c;
    }
    // Os dias só viajam com o cartão: mandar número solto em conta corrente é
    // o 422 pronto do servidor — a tela nem oferece o campo fora do contexto.
    if (tipo === "cartao") {
      corpo.fechamento_dia = fechamento.trim() ? Number(fechamento) : null;
      corpo.vencimento_dia = vencimento.trim() ? Number(vencimento) : null;
    }
    try {
      await api("/contas-bancarias", { method: "POST", body: JSON.stringify(corpo) });
      toast("Conta cadastrada.");
      setBanco(""); setNome(""); setSaldoInicial(""); setNovaAberta(false);
      setTipo("corrente"); setFechamento(""); setVencimento("");
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  // ---------- fatura do cartão ----------
  function abrirFatura(c: Conta) {
    setFatura(null);
    setFaturaComp(competenciaAtual());
    setFaturaConta(c);
  }

  function fecharFatura() {
    setFaturaConta(null);
    setFatura(null);
  }

  useEffect(() => {
    if (!faturaConta) return;
    let vivo = true;
    // A busca refaz em cada troca de mês; `vivo` ignora a resposta que chegar
    // depois de o modal fechar ou o mês mudar — a última tela ganha.
    api<Fatura>(`/contas-bancarias/${faturaConta.id}/fatura?competencia=${faturaComp}`)
      .then((r) => { if (vivo) setFatura(r); })
      .catch((e) => { if (vivo) toast((e as Error).message, "erro"); });
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [faturaConta, faturaComp]);

  // ---------- transferências entre contas ----------
  function abrirTransferencia(c: Conta) {
    setTransfOrigem(c);
    setTransfEditando(null);
    setTfValor(""); setTfData(hojeISO()); setTfDestino(null); setTfDesc("");
    setTransfAberta(true);
  }

  function editarTransferencia(t: Transferencia) {
    // A origem pode ter sido arquivada e sumir da lista ativa — o modal só
    // precisa do id (que está na própria linha) e do nome para exibir.
    const origem = (dados?.itens ?? []).find((c) => c.id === t.conta_origem_id) ?? null;
    setTransfOrigem(origem);
    setTransfEditando(t);
    setTfValor((t.valor_cents / 100).toFixed(2).replace(".", ","));
    setTfData(t.data);
    setTfDestino(t.conta_destino_id);
    setTfDesc(t.descricao ?? "");
    setTransfAberta(true);
  }

  async function salvarTransferencia(e: FormEvent) {
    e.preventDefault();
    const origemId = transfEditando?.conta_origem_id ?? transfOrigem?.id;
    if (origemId == null) return;
    if (tfDestino == null) { toast("Escolha a conta de destino.", "erro"); return; }
    if (tfDestino === origemId) { toast("Destino e origem não podem ser a mesma conta.", "erro"); return; }
    const cents = paraCents(tfValor);
    if (Number.isNaN(cents) || cents <= 0) { toast("Informe um valor maior que zero.", "erro"); return; }
    const corpo = {
      data: tfData, valor_cents: cents,
      conta_origem_id: origemId, conta_destino_id: tfDestino,
      descricao: tfDesc.trim() || null,
    };
    try {
      if (transfEditando) {
        await api(`/transferencias/${transfEditando.id}`, {
          method: "PATCH", body: JSON.stringify(corpo),
          headers: { "If-Match": String(transfEditando.versao) },
        });
        toast("Transferência atualizada.");
      } else {
        await api("/transferencias", { method: "POST", body: JSON.stringify(corpo) });
        toast("Transferência registrada.");
      }
      setTransfAberta(false); setTransfEditando(null);
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  async function excluirTransferencia(t: Transferencia) {
    if (!confirm("Excluir esta transferência? Ela não lança despesa nem receita — apagar não muda seus gastos, só o registro de que o dinheiro mudou de conta.")) return;
    try {
      await api(`/transferencias/${t.id}`, { method: "DELETE", headers: { "If-Match": String(t.versao) } });
      toast("Transferência excluída.");
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  function abrirAtualizacao(c: Conta) {
    setAtualizando(c);
    // Sem saldo ainda, só faz sentido informar o total — não há do que variar.
    setModo(c.saldo_cents === null ? "total" : "total");
    setValor(""); setSentido("mais"); setObs("");
  }

  async function salvarSaldo(e: FormEvent) {
    e.preventDefault();
    if (!atualizando) return;
    const c = paraCents(valor);
    if (Number.isNaN(c)) { toast("Valor inválido.", "erro"); return; }
    const corpo = modo === "total"
      ? { valor_cents: c, observacao: obs.trim() || null }
      : { delta_cents: sentido === "mais" ? c : -c, observacao: obs.trim() || null };
    try {
      await api(`/contas-bancarias/${atualizando.id}/saldos`, { method: "POST", body: JSON.stringify(corpo) });
      toast("Saldo atualizado.");
      if (expandida === atualizando.id) verHistorico(atualizando.id, true);
      setAtualizando(null);
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  async function verHistorico(id: number, forcar = false) {
    if (expandida === id && !forcar) { setExpandida(null); return; }
    setExpandida(id);
    try {
      setHistorico(await api<Leitura[]>(`/contas-bancarias/${id}/saldos`));
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  async function apagarLeitura(conta: number, leitura: number) {
    if (!confirm("Apagar esta leitura? O saldo volta a ser o da leitura anterior.")) return;
    try {
      await api(`/contas-bancarias/${conta}/saldos/${leitura}`, { method: "DELETE" });
      toast("Leitura removida.");
      verHistorico(conta, true);
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  async function arquivar(c: Conta) {
    try {
      await api(`/contas-bancarias/${c.id}`, {
        method: "PATCH", body: JSON.stringify({ ativa: !c.ativa }),
        headers: { "If-Match": String(c.versao) },
      });
      toast(c.ativa ? "Conta arquivada." : "Conta reativada.");
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  async function excluir(c: Conta) {
    if (!confirm(`Excluir "${c.banco} — ${c.nome}"? O histórico de saldos vai junto.`)) return;
    try {
      await api(`/contas-bancarias/${c.id}`, { method: "DELETE", headers: { "If-Match": String(c.versao) } });
      toast("Conta excluída.");
      carregar();
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  const itens = dados?.itens ?? [];

  async function verReconciliacao() {
    setRecon(null);
    try {
      setRecon(await api<Reconciliacao>(`/contas-bancarias/reconciliacao/${competencia}`));
    } catch (err) { toast((err as Error).message, "erro"); }
  }

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
        <div>
          <p className="sub">Onde seu dinheiro está hoje, e como cada conta variou.</p>
        </div>
        <button className="btn btn-primario" onClick={() => setNovaAberta(true)}><IcMais />Nova conta</button>
      </div>

      {dados && itens.length > 0 && (
        <div className="card" style={{ marginTop: "1rem" }}>
          <div className="sub">Total em contas</div>
          <div className="num" style={{ fontSize: "1.6rem" }}>{brl(dados.total_cents)}</div>
          <div style={{ marginTop: "0.3rem" }}>
            <Variacao cents={dados.variacao_total_cents} pct={dados.variacao_total_pct} />
            <span className="sub"> desde a leitura anterior</span>
          </div>
          {dados.contas_sem_saldo > 0 && (
            <div className="sub" style={{ marginTop: "0.4rem", fontSize: "0.8rem" }}>
              {dados.contas_sem_saldo} conta(s) ainda sem saldo registrado — não entram no total.
            </div>
          )}
          {/* Distribuição: uma barra só, uma fatia por conta com saldo positivo. */}
          {dados.total_cents > 0 && (
            <div className="progresso" style={{ marginTop: "0.7rem", display: "flex", overflow: "hidden" }}>
              {itens.filter((c) => (c.saldo_cents ?? 0) > 0).map((c, i) => (
                <i key={c.id}
                   title={`${c.banco} — ${c.nome}: ${c.pct_do_total?.toFixed(1)}%`}
                   style={{
                     width: `${c.pct_do_total ?? 0}%`,
                     position: "relative",
                     background: `var(--accent)`,
                     opacity: 1 - (i % 4) * 0.18,
                   }} />
              ))}
            </div>
          )}
        </div>
      )}

      {dados && itens.length > 0 && (
        <div style={{ marginTop: "0.6rem" }}>
          <button className="btn" onClick={verReconciliacao}>
            Conferir com os lançamentos de {competencia.slice(5, 7)}/{competencia.slice(0, 4)}
          </button>
        </div>
      )}

      {recon && (
        <div className="card insights-sugestao" style={{ marginTop: "0.6rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem" }}>
            <strong>Saldos × lançamentos</strong>
            <button className="btn btn-icone" onClick={() => setRecon(null)} aria-label="Fechar"><IcFechar /></button>
          </div>
          {recon.contas_medidas === 0 ? (
            <p className="sub">
              Nenhuma conta tem leitura de saldo neste mês E no anterior — sem os dois pontos não
              há variação a comparar.
            </p>
          ) : (
            <>
              <p className="sub" style={{ marginBottom: "0.3rem" }}>
                Seus saldos variaram <strong>{brl(recon.variacao_saldos_cents)}</strong>;
                os lançamentos explicam <strong>{brl(recon.explicado_lancamentos_cents)}</strong>.
              </p>
              {recon.diferenca_cents === 0 ? (
                <p style={{ color: "var(--positive)" }}>Bate exatamente — nada ficou de fora.</p>
              ) : (
                <p>
                  <strong style={{ color: "var(--warning)" }}>
                    {brl(Math.abs(recon.diferenca_cents))} {recon.diferenca_cents > 0 ? "a mais" : "a menos"}
                  </strong>{" "}
                  do que os lançamentos explicam — dinheiro que se moveu sem passar por nenhum
                  registro: rendimento, tarifa, transferência entre contas ou um gasto esquecido.
                </p>
              )}
              <p className="sub" style={{ fontSize: "0.78rem" }}>
                Considera {recon.contas_medidas} conta(s) com leitura antes e dentro do mês. Conta fixa
                não paga não entra: ela ainda não saiu do banco.
              </p>
            </>
          )}
        </div>
      )}

      <label style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginTop: "0.75rem" }} className="sub">
        <input type="checkbox" checked={verArquivadas} onChange={(e) => setVerArquivadas(e.target.checked)} />
        Mostrar arquivadas
      </label>

      {erro && <p className="erro">{erro}</p>}

      {carregando ? (
        <div className="grid-metas">{[0, 1].map((i) => <div key={i} className="skeleton" style={{ height: 140 }} />)}</div>
      ) : itens.length === 0 ? (
        <p className="sub">Nenhuma conta cadastrada. Comece pelo banco onde está a maior parte do seu dinheiro.</p>
      ) : (
        <div className="grid-metas">
          {itens.map((c) => (
            <article key={c.id} className="ficha surgir" style={{ display: "flex", flexDirection: "column", gap: "0.6rem", opacity: c.ativa ? 1 : 0.6 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem" }}>
                <div style={{ minWidth: 0 }}>
                  <strong style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                    <IcRecursos /> {c.banco}
                  </strong>
                  <div className="sub" style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: "0.4rem", flexWrap: "wrap" }}>
                    {c.nome}
                    <span className="chip" title="Tipo de conta">{rotuloTipo(c.tipo)}</span>
                    {c.tipo === "cartao" && c.fechamento_dia != null && (
                      <span className="sub" style={{ fontSize: "0.75rem" }}>
                        fecha dia {c.fechamento_dia} · vence dia {c.vencimento_dia ?? "?"}
                      </span>
                    )}
                  </div>
                </div>
                <div style={{ display: "flex", gap: "0.25rem", flexShrink: 0 }}>
                  <button className="btn btn-icone" onClick={() => arquivar(c)} title={c.ativa ? "Arquivar" : "Reativar"}
                    aria-label={c.ativa ? `Arquivar ${c.banco}` : `Reativar ${c.banco}`}>{c.ativa ? <IcArquivar /> : <IcReativar />}</button>
                  <button className="btn btn-icone btn-perigo" onClick={() => excluir(c)}
                    aria-label={`Excluir ${c.banco}`} title="Excluir"><IcFechar /></button>
                </div>
              </div>

              <div>
                <div className="num" style={{ fontSize: "1.3rem" }}>
                  {c.saldo_cents === null ? <span className="sub">sem saldo registrado</span> : brl(c.saldo_cents)}
                </div>
                <div style={{ marginTop: "0.2rem" }}>
                  <Variacao cents={c.variacao_cents} pct={c.variacao_pct} />
                </div>
                {c.atualizado_em && (
                  <div className="sub" style={{ fontSize: "0.78rem", marginTop: "0.2rem" }}>
                    atualizado em {dataHora(c.atualizado_em)}
                    {c.pct_do_total !== null && ` · ${c.pct_do_total.toFixed(1)}% do total`}
                  </div>
                )}
              </div>

              <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                <button className="btn btn-primario" onClick={() => abrirAtualizacao(c)}>Atualizar saldo</button>
                <button className="btn" onClick={() => verHistorico(c.id)}>
                  {expandida === c.id ? "Ocultar" : "Histórico"}
                </button>
                {c.tipo === "cartao" && (
                  <button className="btn" onClick={() => abrirFatura(c)} title="Compras da fatura do mês">
                    Fatura
                  </button>
                )}
                <button className="btn" onClick={() => abrirTransferencia(c)}
                  title="Mover dinheiro desta conta para outra">
                  Transferir
                </button>
              </div>

              {expandida === c.id && (
                <div className="plano">
                  {historico.length === 0 ? (
                    <span className="sub" style={{ fontSize: "0.8rem" }}>Nenhuma leitura ainda.</span>
                  ) : historico.map((l) => (
                    <div key={l.id} className="plano-item">
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="plano-item-linha">
                          <span className="sub">{dataHora(l.registrado_em)}</span>
                          <span className="num">{brl(l.valor_cents)}</span>
                        </div>
                        <div style={{ fontSize: "0.8rem" }}>
                          <Variacao cents={l.variacao_cents} pct={l.variacao_pct} />
                          {l.observacao && <span className="sub"> · {l.observacao}</span>}
                        </div>
                      </div>
                      <button className="btn btn-icone btn-perigo" onClick={() => apagarLeitura(c.id, l.id)}
                        aria-label="Apagar leitura" title="Apagar leitura"><IcFechar /></button>
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      {transferencias.length > 0 && (
        <div className="card" style={{ marginTop: "1.2rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "0.5rem", flexWrap: "wrap" }}>
            <strong>Últimas transferências</strong>
            <span className="sub" style={{ fontSize: "0.78rem" }}>não contam como despesa nem receita</span>
          </div>
          <div className="plano" style={{ marginTop: "0.5rem" }}>
            {transferencias.slice(0, 10).map((t) => (
              <div key={t.id} className="plano-item">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div className="plano-item-linha">
                    <span className="sub">{diaMes(t.data)}</span>
                    <span className="num">{brl(t.valor_cents)}</span>
                  </div>
                  <div style={{ fontSize: "0.8rem" }}>
                    {t.origem_nome} <span aria-hidden>→</span> {t.destino_nome}
                    {t.destino_tipo === "cartao" && <span className="chip" title="Transferência para cartão: quitação da fatura">quitação</span>}
                    {t.descricao && <span className="sub"> · {t.descricao}</span>}
                  </div>
                </div>
                <button className="btn btn-icone" onClick={() => editarTransferencia(t)}
                  aria-label="Editar transferência" title="Editar"><IcEditar /></button>
                <button className="btn btn-icone btn-perigo" onClick={() => excluirTransferencia(t)}
                  aria-label="Excluir transferência" title="Excluir"><IcFechar /></button>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal aberto={novaAberta} aoFechar={() => setNovaAberta(false)} titulo="Nova conta">
        <form onSubmit={criarConta} className="form">
          <label>Banco
            <input value={banco} onChange={(e) => setBanco(e.target.value)} required placeholder="Nubank" />
          </label>
          <label>Nome da conta
            <input value={nome} onChange={(e) => setNome(e.target.value)} required placeholder="Conta corrente" />
          </label>
          <label>Tipo
            <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
              {TIPOS.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </label>
          {tipo === "cartao" && (
            <div className="linha-form" style={{ gap: "0.6rem" }}>
              <label style={{ flex: 1 }}>Dia de fechamento
                <input value={fechamento} onChange={(e) => setFechamento(e.target.value)}
                  type="number" min={1} max={31} required placeholder="15" />
              </label>
              <label style={{ flex: 1 }}>Dia de vencimento
                <input value={vencimento} onChange={(e) => setVencimento(e.target.value)}
                  type="number" min={1} max={31} required placeholder="5" />
              </label>
            </div>
          )}
          <label>Saldo atual (opcional)
            <input value={saldoInicial} onChange={(e) => setSaldoInicial(e.target.value)}
              inputMode="decimal" placeholder="1.500,00" />
          </label>
          <p className="sub" style={{ fontSize: "0.78rem" }}>
            Sem saldo, a conta entra como "sem saldo registrado" e fica fora do total até a primeira leitura.
          </p>
          <button className="btn btn-primario" type="submit">Cadastrar</button>
        </form>
      </Modal>

      <Modal aberto={!!atualizando} aoFechar={() => setAtualizando(null)}
        titulo={atualizando ? `${atualizando.banco} — ${atualizando.nome}` : ""}>
        <form onSubmit={salvarSaldo} className="form">
          {atualizando?.saldo_cents !== null && atualizando && (
            <p className="sub">Saldo atual: {brl(atualizando.saldo_cents!)}</p>
          )}

          {atualizando?.saldo_cents !== null && (
            <div role="group" aria-label="Como informar" style={{ display: "flex", gap: "0.4rem" }}>
              <button type="button" className={`btn${modo === "total" ? " btn-primario" : ""}`}
                onClick={() => setModo("total")}>Novo saldo</button>
              <button type="button" className={`btn${modo === "delta" ? " btn-primario" : ""}`}
                onClick={() => setModo("delta")}>Quanto mudou</button>
            </div>
          )}

          {modo === "delta" && (
            <div role="group" aria-label="Sentido" style={{ display: "flex", gap: "0.4rem" }}>
              <button type="button" className={`btn${sentido === "mais" ? " btn-primario" : ""}`}
                onClick={() => setSentido("mais")}>Entrou (+)</button>
              <button type="button" className={`btn${sentido === "menos" ? " btn-primario" : ""}`}
                onClick={() => setSentido("menos")}>Saiu (−)</button>
            </div>
          )}

          <label>{modo === "total" ? "Novo saldo" : "Valor da variação"}
            <input value={valor} onChange={(e) => setValor(e.target.value)} required inputMode="decimal"
              placeholder={modo === "total" ? "1.750,00" : "250,00"} autoFocus />
          </label>
          <label>Observação (opcional)
            <input value={obs} onChange={(e) => setObs(e.target.value)} placeholder="rendimento, transferência…" />
          </label>
          <p className="sub" style={{ fontSize: "0.78rem" }}>
            Isto não lança nada nas suas despesas ou entradas — é só o retrato de onde o dinheiro está.
          </p>
          <button className="btn btn-primario" type="submit">Registrar</button>
        </form>
      </Modal>
      <Modal aberto={!!faturaConta} aoFechar={fecharFatura}
        titulo={faturaConta ? `Fatura — ${faturaConta.banco} · ${faturaConta.nome}` : ""}>
        <div className="form">
          <label>Mês da fatura
            <input type="month" value={faturaComp}
              onChange={(e) => { if (e.target.value) setFaturaComp(e.target.value); }} />
          </label>
          {!fatura ? (
            <div className="skeleton" style={{ height: 120 }} />
          ) : (
            <>
              <p className="sub" style={{ fontSize: "0.82rem" }}>
                Janela de {diaMes(fatura.janela.inicio)} a {diaMes(fatura.janela.fim)} (fecha dia {fatura.fechamento_dia}).
                {fatura.vencimento && <> Vencimento desta competência: <strong>{diaMes(fatura.vencimento)}</strong>.</>}
              </p>
              {fatura.compras.length === 0 ? (
                <p className="sub">Nenhuma compra vinculada a este cartão nesta janela —
                  {" "}você pode estar olhando um mês antes do primeiro vínculo.</p>
              ) : (
                <div className="tabela-lisa">
                  <table>
                    <thead><tr><th>Data</th><th>Descrição</th><th>Categoria</th><th>Valor</th></tr></thead>
                    <tbody>
                      {fatura.compras.map((x) => (
                        <tr key={x.id}>
                          <td>{diaMes(x.data)}</td>
                          <td>{x.descricao}</td>
                          <td>{x.categoria_nome ?? <span className="sub">—</span>}</td>
                          <td className="num negativo">{brl(x.valor_cents)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="num" style={{ fontSize: "1.15rem" }}>Subtotal: {brl(fatura.subtotal_cents)}</div>
              {fatura.pagamentos && fatura.pagamentos.length > 0 && (
                <div style={{ marginTop: "0.7rem" }}>
                  <strong style={{ fontSize: "0.9rem" }}>Pagamentos</strong>
                  <div className="plano" style={{ marginTop: "0.4rem" }}>
                    {fatura.pagamentos.map((p) => (
                      <div key={p.id} className="plano-item">
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div className="plano-item-linha">
                            <span className="sub">{diaMes(p.data)} · {p.origem_nome}</span>
                            <span className="num" style={{ color: "var(--positive)" }}>{brl(p.valor_cents)}</span>
                          </div>
                          {p.descricao && <div className="sub" style={{ fontSize: "0.78rem" }}>{p.descricao}</div>}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="num" style={{ fontSize: "1rem", marginTop: "0.4rem" }}>
                    Total pago: {brl(fatura.pagamentos_cents)}
                    {fatura.pagamentos_cents >= fatura.subtotal_cents && (
                      <span className="sub" style={{ fontSize: "0.78rem" }}> — fatura quitada</span>
                    )}
                  </div>
                  <p className="sub" style={{ fontSize: "0.78rem" }}>
                    Transferências para este cartão na janela — o subtotal acima continua sendo só as compras.
                  </p>
                </div>
              )}
              <p className="sub" style={{ fontSize: "0.78rem" }}>
                Só o que tem este cartão marcado como conta entra. Comprar no cartão sem escolher
                a conta deixa a despesa fora da fatura — e é a soma que confere com o app do banco.
              </p>
            </>
          )}
        </div>
      </Modal>
      <Modal aberto={transfAberta} aoFechar={() => { setTransfAberta(false); setTransfEditando(null); }}
        titulo={transfEditando
          ? "Editar transferência"
          : transfOrigem ? `Transferir de ${transfOrigem.banco} · ${transfOrigem.nome}` : "Transferir"}>
        <form onSubmit={salvarTransferencia} className="form">
          <div className="sub" style={{ fontSize: "0.82rem" }}>
            De: <strong>{(transfOrigem ? `${transfOrigem.banco} — ${transfOrigem.nome}`
              : transfEditando ? transfEditando.origem_nome : "—")}</strong>
          </div>
          <label>Para
            <select value={tfDestino ?? ""} required
              onChange={(e) => setTfDestino(e.target.value ? Number(e.target.value) : null)}>
              <option value="">— escolha a conta de destino —</option>
              {(dados?.itens ?? [])
                .filter((c) => c.ativa && c.id !== (transfEditando?.conta_origem_id ?? transfOrigem?.id))
                .map((c) => <option key={c.id} value={c.id}>{c.banco} — {c.nome}{c.tipo === "cartao" ? " (quitação)" : ""}</option>)}
            </select>
          </label>
          <label>Valor
            <input value={tfValor} onChange={(e) => setTfValor(e.target.value)} required
              inputMode="decimal" placeholder="250,00" autoFocus />
          </label>
          <label>Data
            <input type="date" value={tfData} required
              onChange={(e) => { if (e.target.value) setTfData(e.target.value); }} />
          </label>
          <label>Descrição (opcional)
            <input value={tfDesc} onChange={(e) => setTfDesc(e.target.value)}
              placeholder="pagamento da fatura, reserva…" />
          </label>
          <p className="sub" style={{ fontSize: "0.78rem" }}>
            Isto não entra como despesa nem receita — só muda dinheiro de uma conta sua para
            outra. Pagando um cartão, vira a quitação que aparece na fatura dele.
          </p>
          <button className="btn btn-primario" type="submit">{transfEditando ? "Salvar" : "Registrar"}</button>
        </form>
      </Modal>
    </>
  );
}
