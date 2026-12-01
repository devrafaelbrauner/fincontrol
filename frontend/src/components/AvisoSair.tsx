import { useCallback, useState, useSyncExternalStore } from "react";
import { logout, sincronizar } from "../api";
import { atualizarContadores, estadoOffline, subscreverOffline } from "../offline/estadoOffline";
import Modal from "./Modal";

/** Aviso antes de sair com escritas offline ainda na fila.
 *
 * Sair apaga a fila (ver `limparSessao`): sem este aviso, quem editou offline e
 * clicou em "Sair" perdia as edições sem saber. Só o "Sair" iniciado pelo dono
 * passa por aqui — sessão vencida, troca de servidor e Bloqueio têm o próprio
 * fluxo e não abrem diálogo. */

function plural(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}

/** Por que a sincronização não zerou a fila, lido do estado depois do replay. */
function motivoDaFalha(): string {
  const e = estadoOffline();
  if (e.offline) return "Sem conexão com o servidor — as alterações continuam na fila.";
  if (e.pendentes > 0) {
    return `${plural(e.pendentes, "alteração não foi aceita", "alterações não foram aceitas")} pelo servidor.`;
  }
  if (e.conflitos > 0) {
    return `${plural(e.conflitos, "edição ficou", "edições ficaram")} em conflito com o que está salvo no servidor.`;
  }
  return "";
}

interface Props {
  aberto: boolean;
  todos: boolean;
  aoCancelar: () => void;
}

export function AvisoSair({ aberto, todos, aoCancelar }: Props) {
  const estado = useSyncExternalStore(subscreverOffline, estadoOffline);
  const [ocupado, setOcupado] = useState(false);
  const [motivo, setMotivo] = useState<string | null>(null);

  const { pendentes, conflitos } = estado;

  function cancelar() {
    if (ocupado) return; // o replay em curso não dá para interromper
    setMotivo(null);
    aoCancelar();
  }

  async function sincronizarEAvancar() {
    setOcupado(true);
    setMotivo(null);
    try {
      await sincronizar();
      await atualizarContadores();
      const e = estadoOffline();
      if (e.pendentes + e.conflitos === 0) {
        await logout(todos);
        return;
      }
      setMotivo(motivoDaFalha());
    } catch (e) {
      setMotivo(e instanceof Error && e.message ? e.message : "Não foi possível sincronizar agora.");
    } finally {
      setOcupado(false);
    }
  }

  async function descartarESair() {
    setOcupado(true);
    try {
      await logout(todos);
    } finally {
      setOcupado(false);
    }
  }

  const partes: string[] = [];
  if (pendentes > 0) partes.push(plural(pendentes, "alteração que ainda não chegou", "alterações que ainda não chegaram") + " ao servidor");
  if (conflitos > 0) partes.push(plural(conflitos, "edição em conflito", "edições em conflito"));

  return (
    <Modal titulo="Alterações não enviadas" aberto={aberto} aoFechar={cancelar}>
      <p>
        Você tem {partes.join(" e ")}. Se sair agora, {pendentes + conflitos === 1 ? "ela será descartada" : "elas serão descartadas"} deste aparelho.
      </p>
      {motivo && <p role="alert" className="erro" style={{ marginTop: "0.75rem" }}>{motivo}</p>}
      <div className="acoes-modal">
        {pendentes > 0 && (
          <button className="btn btn-primario" type="button" onClick={() => void sincronizarEAvancar()} disabled={ocupado}>
            {ocupado ? "Sincronizando…" : "Sincronizar agora"}
          </button>
        )}
        <button className="btn btn-perigo" type="button" onClick={() => void descartarESair()} disabled={ocupado}>
          Sair e descartar
        </button>
        <button className="btn" type="button" onClick={cancelar} disabled={ocupado}>
          Cancelar
        </button>
      </div>
    </Modal>
  );
}

/** `sair(todos)`: sem nada na fila, encerra a sessão como sempre; com pendências
 *  (ou conflitos, que também seriam perdidos), abre o diálogo. Renderize `dialogo`
 *  uma vez no componente que usa o hook. */
export function useSairComAviso() {
  const [pedido, setPedido] = useState<{ todos: boolean } | null>(null);

  const sair = useCallback(async (todos = false) => {
    // Contador fresco: o estado pode estar defasado desde a última sincronização.
    // IndexedDB indisponível não pode impedir o "Sair" (limparSessao já tolera).
    await atualizarContadores().catch(() => {});
    const e = estadoOffline();
    if (e.pendentes + e.conflitos === 0) {
      await logout(todos);
      return;
    }
    setPedido({ todos });
  }, []);

  const dialogo = (
    <AvisoSair aberto={pedido !== null} todos={pedido?.todos ?? false} aoCancelar={() => setPedido(null)} />
  );
  return { sair, dialogo };
}
