import { useState } from "react";
import { ehConflito } from "../api";
import { useAtualizacao } from "../estado";
import { AVISO_CONFLITO, concluirLembrete, estaPendente, type Lembrete, type Repeticao } from "../lembretes";
import { IcEditar } from "./icones";
import { useToast } from "./Toast";

const ROTULO_REPETICAO: Record<Repeticao, string> = {
  nenhuma: "", diaria: "todo dia", semanal: "toda semana", mensal: "todo mês", anual: "todo ano",
};

const dataBR = (iso: string) => new Date(iso + "T00:00").toLocaleDateString("pt-BR");

type Props = {
  lembrete: Lembrete;
  aoEditar: (l: Lembrete) => void;
  mostrarData?: boolean;
  atrasado?: boolean;
};

export default function LembreteLinha({ lembrete, aoEditar, mostrarData, atrasado }: Props) {
  const toast = useToast();
  const { atualizar } = useAtualizacao();
  // Trava o segundo clique: ele iria com a mesma versão e voltaria como conflito.
  const [salvando, setSalvando] = useState(false);
  const pendente = estaPendente(lembrete);

  async function alternar(concluido: boolean) {
    setSalvando(true);
    try {
      await concluirLembrete(lembrete, concluido);
      atualizar();
    } catch (err) {
      if (ehConflito(err)) {
        toast(AVISO_CONFLITO, "erro");
        atualizar();
      } else toast((err as Error).message, "erro");
    } finally {
      setSalvando(false);
    }
  }

  const detalhes = [
    // Por extenso: só a cor não diz a quem não a enxerga.
    atrasado ? "atrasado" : "",
    mostrarData && lembrete.data ? dataBR(lembrete.data) : "",
    lembrete.hora ?? "",
    ROTULO_REPETICAO[lembrete.repeticao ?? "nenhuma"],
  ].filter(Boolean).join(" · ");

  return (
    <div className="ficha" style={{ flexDirection: "row", alignItems: "flex-start" }}>
      <input
        type="checkbox"
        checked={lembrete.concluido === true}
        disabled={pendente || salvando}
        onChange={(e) => void alternar(e.target.checked)}
        aria-label={`${lembrete.concluido ? "Reabrir" : "Concluir"} ${lembrete.titulo}`}
        style={{ marginTop: "0.25rem" }}
      />
      <div style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>
        <strong>{lembrete.titulo}</strong>
        {detalhes && (
          <div className="sub" style={{ fontSize: "0.8rem", color: atrasado ? "var(--negative)" : undefined }}>
            {detalhes}
          </div>
        )}
        {lembrete.nota && <div className="sub" style={{ fontSize: "0.8rem", whiteSpace: "pre-line" }}>{lembrete.nota}</div>}
        {pendente && <div className="sub" style={{ fontSize: "0.78rem" }}>Aguardando conexão para salvar</div>}
      </div>
      <button type="button" className="btn btn-icone" disabled={pendente} onClick={() => aoEditar(lembrete)}
        aria-label={`Editar ${lembrete.titulo}`} title="Editar"><IcEditar /></button>
    </div>
  );
}
