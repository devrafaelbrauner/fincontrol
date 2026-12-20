import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { sincronizar } from "../api";
import { atualizarContadores, estadoOffline, subscreverOffline } from "../offline/estadoOffline";
import { descartarConflito, type ItemFila, listarFila, reativarSemIfMatch, removerItem } from "../offline/fila";
import { isBackendLocal } from "../plataforma";
import { useToast } from "./Toast";

function hora(iso: string): string {
  return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

const LIMITE_ERRO = 280;

/** Texto do erro do servidor para exibição: vazio vira texto de reserva e o
 *  excesso é cortado (o texto completo vai no `title`). Só texto, nunca HTML. */
function detalheDaRecusa(erro: string | undefined): { texto: string; completo?: string } {
  const limpo = erro?.trim() ?? "";
  if (!limpo) return { texto: "sem detalhe da recusa" };
  if (limpo.length > LIMITE_ERRO) return { texto: `${limpo.slice(0, LIMITE_ERRO)}…`, completo: limpo };
  return { texto: limpo };
}

/** Barra de status offline + resolução de conflitos de edição.
 *
 * Sem resposta da API (sem conexão na web/Capacitor; no modo local, o backend
 * embutido reiniciando), diz que os dados são de hora X (nunca finge que são
 * atuais) e quantas escritas estão na fila. Com conflito, mostra item a item
 * para o dono escolher: aceitar o que está salvo no backend ou sobrepor a
 * própria edição. Escritas recusadas pelo servidor (`permanente`) também ficam
 * à vista. Nada é descartado sem essa escolha. */
export default function OfflineBar() {
  const estado = useSyncExternalStore(subscreverOffline, estadoOffline);
  const [itens, setItens] = useState<ItemFila[]>([]);
  const [recusadas, setRecusadas] = useState<ItemFila[]>([]);
  const [confirmando, setConfirmando] = useState<number | null>(null);
  const [descartando, setDescartando] = useState<number | null>(null);
  const toast = useToast();
  // Foco acompanha a troca de DOM: o pedido é consumido depois do render seguinte.
  const botoes = useRef(new Map<string, HTMLButtonElement>());
  const pedidoFoco = useRef<{ id: number; alvo: "cancelar" | "descartar" } | "primeiro" | null>(null);

  useEffect(() => {
    const pedido = pedidoFoco.current;
    if (!pedido) return;
    pedidoFoco.current = null;
    if (pedido === "primeiro") {
      const primeiro = recusadas[0];
      if (primeiro) botoes.current.get(`${primeiro.id}:descartar`)?.focus();
      return;
    }
    botoes.current.get(`${pedido.id}:${pedido.alvo}`)?.focus();
  });

  useEffect(() => {
    let vivo = true;
    listarFila()
      .then((fila) => {
        if (!vivo) return;
        setItens(fila.filter((i) => i.status === "conflito"));
        setRecusadas(fila.filter((i) => i.status === "permanente"));
      })
      .catch(() => {});
    return () => { vivo = false; };
  }, [estado]);

  async function aceitarServidor(id: number) {
    await descartarConflito(id);
    await atualizarContadores();
    if (typeof window !== "undefined") window.dispatchEvent(new Event("fincontrol:atualizar"));
  }

  async function manterMinha(id: number) {
    await reativarSemIfMatch(id);
    await atualizarContadores();
    await sincronizar();
  }

  function guardarBotao(chave: string) {
    return (el: HTMLButtonElement | null) => {
      if (el) botoes.current.set(chave, el);
      else botoes.current.delete(chave);
    };
  }

  function pedirConfirmacao(id: number) {
    pedidoFoco.current = { id, alvo: "cancelar" };
    setConfirmando(id);
  }

  function cancelarConfirmacao(id: number) {
    pedidoFoco.current = { id, alvo: "descartar" };
    setConfirmando(null);
  }

  async function descartar(id: number) {
    setDescartando(id);
    try {
      await removerItem(id);
    } catch {
      toast("Não foi possível descartar a alteração. Tente de novo.", "erro");
      pedidoFoco.current = { id, alvo: "cancelar" };
      setDescartando(null);
      return;
    }
    setRecusadas((l) => l.filter((i) => i.id !== id));
    pedidoFoco.current = "primeiro";
    setConfirmando(null);
    setDescartando(null);
    await atualizarContadores();
    if (typeof window !== "undefined") window.dispatchEvent(new Event("fincontrol:atualizar"));
    toast("Alteração descartada.", "ok");
  }

  if (!estado.offline && estado.pendentes === 0 && estado.conflitos === 0 && estado.recusadas === 0) return null;

  // Modo local (desktop e Android): quem some é o backend deste aparelho, não a rede.
  const local = isBackendLocal();
  const desde = estado.cacheEm ? ` de ${hora(estado.cacheEm)}` : "";

  return (
    <div className="offline-barra" role="status">
      {estado.offline && (
        <span className="offline-texto">
          {local
            ? `O FinControl está reiniciando — mostrando dados salvos${desde}.`
            : `Sem conexão — mostrando dados salvos${desde}.`}
        </span>
      )}
      {estado.pendentes > 0 && (
        <span className="offline-texto">
          {local
            ? `${estado.pendentes} alteração(ões) aguardando o FinControl voltar.`
            : `${estado.pendentes} alteração(ões) aguardando conexão.`}
        </span>
      )}
      {estado.conflitos > 0 && (
        <div className="offline-conflitos">
          <strong>{estado.conflitos} edição(ões) em conflito</strong>
          <ul>
            {itens.map((i) => (
              <li key={i.id}>
                <span>{i.method} {i.path}</span>
                <button className="btn" onClick={() => aceitarServidor(i.id)}>Atualizar dados</button>
                <button className="btn btn-perigo" onClick={() => manterMinha(i.id)}>Manter minha edição</button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {estado.recusadas > 0 && (
        <div className="offline-conflitos offline-recusadas">
          <strong>
            {estado.recusadas === 1
              ? "1 alteração recusada pelo servidor"
              : `${estado.recusadas} alterações recusadas pelo servidor`}
          </strong>
          <p className="offline-erro">O servidor não aceitou. Descarte e refaça a ação na tela.</p>
          <ul>
            {recusadas.map((i) => {
              const detalhe = detalheDaRecusa(i.erro);
              const ocupado = descartando === i.id;
              return (
                <li key={i.id} aria-busy={ocupado ? "true" : undefined}>
                  <span>
                    {i.method} {i.path}
                    <small className="offline-erro" title={detalhe.completo}>{`Servidor: ${detalhe.texto}`}</small>
                  </span>
                  {confirmando === i.id ? (
                    <span
                      className="offline-confirma"
                      onKeyDown={(e) => {
                        if (e.key === "Escape" && !ocupado) cancelarConfirmacao(i.id);
                      }}
                    >
                      <span>Descartar esta alteração? Ela não será enviada.</span>
                      <button
                        className="btn btn-perigo"
                        disabled={ocupado}
                        aria-label={ocupado ? undefined : `Sim, descartar alteração ${i.method} ${i.path}`}
                        onClick={() => descartar(i.id)}
                      >
                        {ocupado ? "Descartando…" : "Sim, descartar"}
                      </button>
                      <button
                        className="btn"
                        disabled={ocupado}
                        ref={guardarBotao(`${i.id}:cancelar`)}
                        onClick={() => cancelarConfirmacao(i.id)}
                      >
                        Cancelar
                      </button>
                    </span>
                  ) : (
                    <button
                      className="btn btn-perigo"
                      aria-label={`Descartar alteração ${i.method} ${i.path}`}
                      ref={guardarBotao(`${i.id}:descartar`)}
                      onClick={() => pedirConfirmacao(i.id)}
                    >
                      Descartar
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
