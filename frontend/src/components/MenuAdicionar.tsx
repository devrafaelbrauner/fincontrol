import Modal from "./Modal";

type Props = { aberto: boolean; aoFechar: () => void; aoLembrete: () => void; aoTransacao: () => void };

/** Escolha do que criar pelo botão "Adicionar". */
export default function MenuAdicionar({ aberto, aoFechar, aoLembrete, aoTransacao }: Props) {
  const escolher = (abrir: () => void) => { aoFechar(); abrir(); };
  return (
    <Modal aberto={aberto} aoFechar={aoFechar} titulo="Adicionar">
      <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
        <button className="btn" type="button" onClick={() => escolher(aoLembrete)}>Lembrete</button>
        <button className="btn" type="button" onClick={() => escolher(aoTransacao)}>Transação</button>
      </div>
    </Modal>
  );
}
