import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { logout, sincronizar } from "../api";
import { estadoOffline, subscreverOffline } from "../offline/estadoOffline";
import { listarFila } from "../offline/fila";
import type { Resultado } from "../offline/sincronizador";
import Modal from "./Modal";

/** Aviso antes de sair com escritas offline ainda na fila.
 *
 * Sair apaga a fila (ver `limparSessao`): sem este aviso, quem editou offline e
 * clicou em "Sair" perdia as edições sem saber. Só o "Sair" iniciado pelo dono
 * passa por aqui — sessão vencida (fila preservada), troca de servidor e
 * Bloqueio têm o próprio fluxo e não abrem diálogo.
 *
 * Regra: depois de sincronizar, o logout automático só acontece com a fila
 * ZERADA. Sobrou qualquer item (pendente, em conflito ou recusado pelo servidor),
 * o dono vê o motivo e escolhe "Sair e descartar" ou "Cancelar". */

export interface ContagemFila {
  /** Aguardam envio (inclui os que voltaram com erro 5xx e serão retentados). */
  pendentes: number;
  /** Esperam a escolha do dono entre a edição local e a do servidor. */
  conflitos: number;
  /** O servidor recusou (4xx): não serão reenviadas, mas o logout as apagaria. */
  recusadas: number;
}

const total = (c: ContagemFila) => c.pendentes + c.conflitos + c.recusadas;

/** Lê a fila inteira (o contador do `estadoOffline` não enxerga as recusadas). */
async function contarFila(): Promise<ContagemFila> {
  const c: ContagemFila = { pendentes: 0, conflitos: 0, recusadas: 0 };
  for (const i of await listarFila()) {
    if (i.status === "conflito") c.conflitos += 1;
    else if (i.status === "permanente") c.recusadas += 1;
    else c.pendentes += 1;
  }
  return c;
}

function plural(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}

const textoPendentes = (n: number) => plural(n, "alteração que ainda não chegou ao servidor", "alterações que ainda não chegaram ao servidor");
const textoConflitos = (n: number) => plural(n, "edição em conflito com o servidor", "edições em conflito com o servidor");
const textoRecusadas = (n: number) => plural(n, "alteração foi recusada pelo servidor", "alterações foram recusadas pelo servidor");

function listaEm(partes: string[]): string {
  return partes.length > 1 ? `${partes.slice(0, -1).join(", ")} e ${partes[partes.length - 1]}` : partes[0];
}

/** Por que a sincronização não zerou a fila. */
function motivoDaFalha(r: Resultado, c: ContagemFila): string {
  if (r.precisaLogin) {
    return "Sua sessão expirou. Nada foi perdido: as alterações continuam na fila e serão enviadas depois que você entrar de novo.";
  }
  if (r.parouPorRede) return "Sem conexão com o servidor — as alterações continuam na fila.";
  const partes: string[] = [];
  if (c.recusadas > 0) partes.push(`${textoRecusadas(c.recusadas)}.`);
  if (c.conflitos > 0) partes.push(`${textoConflitos(c.conflitos)}.`);
  if (c.pendentes > 0) partes.push(`${plural(c.pendentes, "alteração continua na fila", "alterações continuam na fila")} (o servidor devolveu erro).`);
  return partes.join(" ");
}

interface Props {
  todos: boolean;
  contagemInicial: ContagemFila;
  aoCancelar: () => void;
}

/** Diálogo montado só enquanto o pedido de saída existe (ver `useSairComAviso`). */
export function AvisoSair({ todos, contagemInicial, aoCancelar }: Props) {
  const estado = useSyncExternalStore(subscreverOffline, estadoOffline);
  const [contagem, setContagem] = useState(contagemInicial);
  const [ocupado, setOcupado] = useState(false);
  const [motivo, setMotivo] = useState<string | null>(null);
  const corpo = useRef<HTMLDivElement>(null);

  // A fila muda por fora (volta a conexão, o app volta ao foreground): a
  // contagem acompanha, e zerando o diálogo muda para "tudo sincronizado".
  useEffect(() => {
    let vivo = true;
    contarFila().then((c) => { if (vivo) setContagem(c); }).catch(() => {});
    return () => { vivo = false; };
  }, [estado]);

  // Botões desabilitados soltam o foco para o <body>, fora do trap do Modal.
  useEffect(() => {
    if (ocupado) corpo.current?.focus();
  }, [ocupado]);

  function cancelar() {
    if (ocupado) return; // o replay em curso não dá para interromper
    aoCancelar();
  }

  /** Só chama `setOcupado(false)` se a saída falhou: com sucesso a página vai
   *  para o login, e reabilitar os botões abriria espaço para um logout duplo. */
  async function sair() {
    setOcupado(true);
    setMotivo(null);
    try {
      await logout(todos);
    } catch (e) {
      setMotivo(`Não foi possível sair: ${e instanceof Error && e.message ? e.message : "erro inesperado"}.`);
      setOcupado(false);
    }
  }

  async function sincronizarEAvancar() {
    setOcupado(true);
    setMotivo(null);
    let resultado: Resultado;
    let restante: ContagemFila;
    try {
      resultado = await sincronizar();
      restante = await contarFila();
    } catch (e) {
      setMotivo(e instanceof Error && e.message ? e.message : "Não foi possível sincronizar agora.");
      setOcupado(false);
      return;
    }
    setContagem(restante);
    if (total(restante) === 0) {
      await sair();
      return;
    }
    setMotivo(motivoDaFalha(resultado, restante));
    setOcupado(false);
  }

  const vazia = total(contagem) === 0;
  const partes: string[] = [];
  if (contagem.pendentes > 0) partes.push(textoPendentes(contagem.pendentes));
  if (contagem.conflitos > 0) partes.push(textoConflitos(contagem.conflitos));
  if (contagem.recusadas > 0) partes.push(textoRecusadas(contagem.recusadas));

  return (
    <Modal titulo={vazia ? "Tudo sincronizado" : "Alterações não enviadas"} aberto aoFechar={cancelar}>
      <div ref={corpo} tabIndex={-1} style={{ outline: "none" }}>
        {vazia ? (
          <p>Todas as alterações já foram enviadas ao servidor. Pode sair sem perder nada.</p>
        ) : (
          <p>
            Você tem {listaEm(partes)}. Se sair agora, {total(contagem) === 1 ? "ela será descartada" : "elas serão descartadas"} deste aparelho.
          </p>
        )}
        {motivo && <p role="alert" className="erro" style={{ marginTop: "0.75rem" }}>{motivo}</p>}
        <div className="acoes-modal">
          {vazia ? (
            <button className="btn btn-primario" type="button" onClick={() => void sair()} disabled={ocupado}>
              Sair agora
            </button>
          ) : (
            <>
              {contagem.pendentes > 0 && (
                <button className="btn btn-primario" type="button" onClick={() => void sincronizarEAvancar()} disabled={ocupado}>
                  {ocupado ? "Sincronizando…" : "Sincronizar agora"}
                </button>
              )}
              <button className="btn btn-perigo" type="button" onClick={() => void sair()} disabled={ocupado}>
                Sair e descartar
              </button>
            </>
          )}
          <button className="btn" type="button" onClick={cancelar} disabled={ocupado}>
            Cancelar
          </button>
        </div>
      </div>
    </Modal>
  );
}

/** `sair(todos)`: sem nada na fila, encerra a sessão como sempre; com qualquer
 *  item (pendente, em conflito ou recusado — todos seriam perdidos), abre o
 *  diálogo. Renderize `dialogo` uma vez no componente que usa o hook. */
export function useSairComAviso() {
  const [pedido, setPedido] = useState<{ todos: boolean; contagem: ContagemFila } | null>(null);

  const sair = useCallback(async (todos = false) => {
    // IndexedDB indisponível não pode impedir o "Sair" (limparSessao já tolera).
    const contagem = await contarFila().catch(() => null);
    if (!contagem || total(contagem) === 0) {
      await logout(todos);
      return;
    }
    setPedido({ todos, contagem });
  }, []);

  const dialogo = pedido && (
    <AvisoSair todos={pedido.todos} contagemInicial={pedido.contagem} aoCancelar={() => setPedido(null)} />
  );
  return { sair, dialogo };
}
