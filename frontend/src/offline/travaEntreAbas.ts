import type { Resultado } from "./sincronizador";

/** Nome da trava de drain: uma só por origem (os locks do navegador são por origem). */
export const NOME_TRAVA_DRENAGEM = "fincontrol-drenar-fila-offline";

/** O pedaço da Web Locks API que usamos — `navigator.locks` satisfaz; os testes
 *  injetam um gerente em memória. */
export interface GerenteDeTravas {
  request<T>(
    nome: string,
    opcoes: { ifAvailable: true },
    cb: (trava: unknown | null) => Promise<T> | T,
  ): Promise<T>;
}

/** Devolvido por quem NÃO pegou a trava: nada foi lido nem enviado e nada vira
 *  erro. Objeto único e congelado: `sincronizar()` o reconhece por identidade
 *  para não mexer no timer de `Retry-After` por causa de um drain que não
 *  aconteceu. */
export const RESULTADO_OUTRA_ABA: Readonly<Resultado> = Object.freeze({
  aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false,
});

function gerenteDoNavegador(): GerenteDeTravas | null {
  if (typeof navigator === "undefined" || !("locks" in navigator)) return null;
  return (navigator.locks as GerenteDeTravas | undefined) ?? null;
}

/** Serializa o drain da fila entre ABAS. O single-flight de `sincronizar()` é por
 *  aba; duas abas offline com a mesma fila no IndexedDB recebem o evento `online`
 *  juntas, leem os mesmos itens e enviam cada escrita duas vezes.
 *
 *  `ifAvailable`: com a trava ocupada, a aba NÃO espera e NÃO toca na fila — devolve
 *  `RESULTADO_OUTRA_ABA`. Isso não perde trabalho: quem segura a trava drena a fila
 *  compartilhada (é a mesma fila), e os gatilhos seguintes desta aba (online,
 *  foreground, boot, retry de 429) continuam rodando. Como `drenar` lê a fila só
 *  DEPOIS de a trava ser concedida, uma aba que pega a trava logo após a outra
 *  terminar já encontra a fila esvaziada.
 *
 *  A trava é solta quando a promessa de `drenar` se resolve OU rejeita.
 *  Sem `navigator.locks` (jsdom, WebView antigo) não há trava: comportamento anterior. */
export function drenarEntreAbas(
  drenar: () => Promise<Resultado>,
  gerente: GerenteDeTravas | null = gerenteDoNavegador(),
): Promise<Resultado> {
  if (!gerente) return drenar();
  return gerente.request(NOME_TRAVA_DRENAGEM, { ifAvailable: true }, (trava) =>
    trava === null ? RESULTADO_OUTRA_ABA : drenar(),
  );
}
