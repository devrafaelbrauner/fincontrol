import { FormEvent, useState } from "react";
import { api, ehConflito } from "../api";
import { useAtualizacao } from "../estado";
import { AVISO_CONFLITO, type Lembrete, type Repeticao } from "../lembretes";
import Modal from "./Modal";
import { useToast } from "./Toast";

type Props = { aberto: boolean; aoFechar: () => void; lembrete: Lembrete | null };

/** Cadastro e edição (`lembrete` nulo = novo). */
export default function LembreteModal({ aberto, aoFechar, lembrete }: Props) {
  return (
    <Modal aberto={aberto} aoFechar={aoFechar} titulo={lembrete ? "Editar lembrete" : "Novo lembrete"}>
      {/* O Modal desmonta ao fechar: cada abertura começa do lembrete recebido. */}
      <Formulario aoFechar={aoFechar} lembrete={lembrete} />
    </Modal>
  );
}

function Formulario({ aoFechar, lembrete }: Omit<Props, "aberto">) {
  const toast = useToast();
  const { atualizar } = useAtualizacao();
  const [titulo, setTitulo] = useState(lembrete?.titulo ?? "");
  const [nota, setNota] = useState(lembrete?.nota ?? "");
  const [data, setData] = useState(lembrete?.data ?? "");
  const [hora, setHora] = useState(lembrete?.hora ?? "");
  const [repeticao, setRepeticao] = useState<Repeticao>(lembrete?.repeticao ?? "nenhuma");
  const [salvando, setSalvando] = useState(false);

  async function enviar(caminho: string, init: RequestInit, sucesso: string) {
    setSalvando(true);
    try {
      await api(caminho, init);
      toast(sucesso);
    } catch (err) {
      if (!ehConflito(err)) {
        toast((err as Error).message, "erro");
        setSalvando(false);
        return;
      }
      // A cópia deste formulário ficou velha: fecha e mostra a atual.
      toast(AVISO_CONFLITO, "erro");
    }
    atualizar();
    aoFechar();
  }

  function salvar(e: FormEvent) {
    e.preventDefault();
    if (!titulo.trim()) { toast("Informe o título do lembrete", "erro"); return; }
    // A API recusa "" em data e hora; sem data não há horário nem repetição.
    const corpo = JSON.stringify({
      titulo: titulo.trim(),
      nota: nota.trim() || null,
      data: data || null,
      hora: (data && hora) || null,
      repeticao: data ? repeticao : "nenhuma",
    });
    if (lembrete) {
      void enviar(`/lembretes/${lembrete.id}`,
        { method: "PATCH", body: corpo, headers: { "If-Match": String(lembrete.versao) } },
        "Lembrete atualizado.");
    } else {
      void enviar("/lembretes", { method: "POST", body: corpo }, "Lembrete criado.");
    }
  }

  function excluir() {
    if (!lembrete || !confirm(`Excluir "${lembrete.titulo}"?`)) return;
    void enviar(`/lembretes/${lembrete.id}`,
      { method: "DELETE", headers: { "If-Match": String(lembrete.versao) } },
      "Lembrete excluído.");
  }

  return (
    <form onSubmit={salvar} className="form">
      <label>Título
        <input value={titulo} onChange={(e) => setTitulo(e.target.value)} required />
      </label>
      <label>Nota
        <textarea value={nota} onChange={(e) => setNota(e.target.value)} rows={3} />
      </label>
      <label>Data
        <input type="date" value={data} onChange={(e) => setData(e.target.value)} />
      </label>
      <label>Horário
        <input type="time" value={hora} onChange={(e) => setHora(e.target.value)} disabled={!data} />
      </label>
      <label>Repetição
        <select value={repeticao} onChange={(e) => setRepeticao(e.target.value as Repeticao)} disabled={!data}>
          <option value="nenhuma">Não repete</option>
          <option value="diaria">Todo dia</option>
          <option value="semanal">Toda semana</option>
          <option value="mensal">Todo mês</option>
          <option value="anual">Todo ano</option>
        </select>
      </label>
      {!data && <p className="sub">Escolha uma data para usar horário ou repetição</p>}
      <button className="btn btn-primario" type="submit" disabled={salvando}>{lembrete ? "Salvar" : "Criar"}</button>
      {lembrete && (
        <button className="btn btn-perigo" type="button" disabled={salvando} onClick={excluir}>Excluir</button>
      )}
    </form>
  );
}
