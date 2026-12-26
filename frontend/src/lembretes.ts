import { api } from "./api";

/** Lembretes pessoais (afazeres): tipos e regras que a tela e o hub compartilham. */

export type Repeticao = "nenhuma" | "diaria" | "semanal" | "mensal" | "anual";

/** Os campos opcionais existem porque o item criado sem internet traz só o que
 *  foi digitado. */
export type Lembrete = {
  id: number; titulo: string; nota?: string | null; data?: string | null; hora?: string | null;
  repeticao?: Repeticao; concluido?: boolean; concluido_em?: string | null; versao?: number;
};

export const AVISO_CONFLITO = "Este lembrete mudou em outro aparelho. A lista foi atualizada.";

/** Id negativo: ainda não salvo no servidor, então não há o que editar lá. */
export function estaPendente(l: Lembrete): boolean {
  return l.id < 0;
}

/** Ordem da agenda: por data e hora; sem hora vai depois das com hora no mesmo
 *  dia, e sem data vai para o fim. */
export function compararLembretes(a: Lembrete, b: Lembrete): number {
  // "~" vem depois de qualquer dígito: o ausente ordena no fim.
  const chave = (l: Lembrete) => `${l.data ?? "~"} ${l.hora ?? "~"}`;
  const [x, y] = [chave(a), chave(b)];
  return x < y ? -1 : x > y ? 1 : 0;
}

/** O que pede atenção em `hoje`: só abertos com data até hoje. */
export function separarHoje(lista: Lembrete[], hoje: string):
  { comHora: Lembrete[]; semHora: Lembrete[]; atrasados: Lembrete[] } {
  const abertos = lista.filter((l) => !l.concluido && l.data && l.data <= hoje).sort(compararLembretes);
  const deHoje = abertos.filter((l) => l.data === hoje);
  return {
    comHora: deHoje.filter((l) => l.hora),
    semHora: deHoje.filter((l) => !l.hora),
    atrasados: abertos.filter((l) => l.data! < hoje),
  };
}

/** Conclui ou reabre, com a versão que a tela leu (409 se outro aparelho mexeu). */
export async function concluirLembrete(l: Lembrete, concluido: boolean): Promise<void> {
  await api(`/lembretes/${l.id}`, {
    method: "PATCH",
    body: JSON.stringify({ concluido }),
    headers: { "If-Match": String(l.versao) },
  });
}
