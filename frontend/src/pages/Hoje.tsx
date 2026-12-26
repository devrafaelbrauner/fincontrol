import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, brl, hojeISO } from "../api";
import Atalhos from "../components/Atalhos";
import LembreteLinha from "../components/LembreteLinha";
import LembreteModal from "../components/LembreteModal";
import { useAtualizacao } from "../estado";
import { separarHoje, type Lembrete } from "../lembretes";

type Vencimento = {
  tipo: "fixa" | "compromisso"; nome: string; valor_cents: number | null; vencimento: string; status: string;
};
type Vencimentos = { itens: Vencimento[]; falta_pagar_mes_cents: number };

/** Carga de um bloco da tela. O erro nunca apaga o que já está na tela. */
function useBloco<T>(caminho: string) {
  const { versao } = useAtualizacao();
  const [tentativa, setTentativa] = useState(0);
  const [dados, setDados] = useState<T | null>(null);
  const [falhou, setFalhou] = useState(false);

  useEffect(() => {
    let vivo = true;
    api<T>(caminho)
      .then((d) => { if (vivo) { setDados(d); setFalhou(false); } })
      .catch(() => { if (vivo) setFalhou(true); });
    return () => { vivo = false; };
  }, [caminho, versao, tentativa]);

  return { dados, falhou, repetir: () => setTentativa((t) => t + 1) };
}

function Bloco({ titulo, oQue, carregando, falhou, repetir, children }: {
  titulo: string; oQue: string; carregando: boolean; falhou: boolean;
  repetir: () => void; children: React.ReactNode;
}) {
  return (
    <section className="secao" aria-label={titulo}>
      <div className="secao-regua"><h2 className="secao-titulo">{titulo}</h2></div>
      {falhou && (
        <p className="erro">
          Não foi possível carregar os {oQue}.{" "}
          <button type="button" className="botao-texto" onClick={repetir}>Tentar de novo</button>
        </p>
      )}
      {/* Sem dados não há o que afirmar: nem "nada para hoje". */}
      {!carregando ? children : !falhou && <div className="skeleton" style={{ height: 100 }} />}
    </section>
  );
}

export default function Hoje() {
  const lembretes = useBloco<Lembrete[]>("/lembretes");
  const vencimentos = useBloco<Vencimentos>("/vencimentos?dias=7");
  const [formAberto, setFormAberto] = useState(false);
  const [edit, setEdit] = useState<Lembrete | null>(null);

  const abrirForm = (l: Lembrete | null) => { setEdit(l); setFormAberto(true); };

  // Lido a cada renderização: com o app aberto de um dia para o outro, o que
  // era de hoje passa a atrasado na atualização seguinte.
  const { comHora, semHora, atrasados } = separarHoje(lembretes.dados ?? [], hojeISO());
  const deHoje = [...comHora, ...semHora];

  return (
    <>
      <div className="hoje-blocos">
        <Bloco titulo="Lembretes" oQue="lembretes" carregando={!lembretes.dados}
          falhou={lembretes.falhou} repetir={lembretes.repetir}>
          {deHoje.length + atrasados.length === 0 ? (
            <p className="sub">
              Nada para hoje.{" "}
              <button type="button" className="botao-texto" onClick={() => abrirForm(null)}>Criar lembrete</button>
            </p>
          ) : (
            <div>
              {deHoje.map((l) => <LembreteLinha key={l.id} lembrete={l} aoEditar={abrirForm} />)}
              {atrasados.map((l) => (
                <LembreteLinha key={l.id} lembrete={l} aoEditar={abrirForm} mostrarData atrasado />
              ))}
            </div>
          )}
        </Bloco>

        <Bloco titulo="Vencimentos" oQue="vencimentos" carregando={!vencimentos.dados}
          falhou={vencimentos.falhou} repetir={vencimentos.repetir}>
          {vencimentos.dados && (
            <>
              {vencimentos.dados.itens.length === 0 ? (
                <p className="sub">Nenhuma conta vence nos próximos 7 dias.</p>
              ) : (
                <div>
                  {vencimentos.dados.itens.map((v, i) => {
                    // O status pode vir do cache de ontem: a data decide também.
                    const atrasado = v.status === "atrasado" || v.vencimento < hojeISO();
                    return (
                      <Link key={`${v.tipo}-${v.vencimento}-${i}`} className="vencimento-linha"
                        to={v.tipo === "fixa" ? "/fixas" : "/compromissos"}>
                        <span className="vencimento-nome">{v.nome}</span>
                        <span className="num">{v.valor_cents === null ? "valor a definir" : brl(v.valor_cents)}</span>
                        <span className={`vencimento-data num${atrasado ? " atrasado" : ""}`}>
                          {atrasado ? "atrasado · " : ""}
                          {v.vencimento.slice(8, 10)}/{v.vencimento.slice(5, 7)}
                        </span>
                      </Link>
                    );
                  })}
                </div>
              )}
              {/* Zero não é informação aqui: pode ser só conta sem valor definido. */}
              {vencimentos.dados.falta_pagar_mes_cents > 0 && (
                <p className="sub">Falta pagar no mês: {brl(vencimentos.dados.falta_pagar_mes_cents)}</p>
              )}
            </>
          )}
        </Bloco>
      </div>

      <Atalhos />

      <LembreteModal aberto={formAberto} aoFechar={() => setFormAberto(false)} lembrete={edit} />
    </>
  );
}
