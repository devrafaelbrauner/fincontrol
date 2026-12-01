import { cofre } from "./nativo/cofre";
import { limparCache } from "./offline/cache";
import { limparFila } from "./offline/fila";
import { isNativo } from "./plataforma";

/** Sessão: onde cada token vive, por plataforma.
 *
 * - Web: access no `localStorage` (recarregar a aba não pode derrubar para o
 *   login), refresh num cookie httpOnly que o JS nem enxerga.
 * - Nativo: os DOIS no cofre do aparelho (Keychain/Keystore/Credential Manager).
 *   O access fica também em memória para o `fetch` ser síncrono.
 *
 * A migração de quem veio da 1.1.0 (refresh no localStorage) roda uma vez no
 * boot: lê, grava no cofre e apaga — não fingir que já não morava lá. */

const CHAVE_TOKEN = "token";
const CHAVE_REFRESH = "refresh_token";

let accessToken: string | null = null;
let refreshToken: string | null = null;

export interface SessaoRecebida {
  token: string;
  refresh_token?: string;
  nome?: string | null;
}

export function getToken(): string | null {
  return accessToken;
}

export function getRefresh(): string | null {
  return refreshToken;
}

/** Há credencial de sessão (access ou refresh)? Decide o gate de desbloqueio. */
export function temSessao(): boolean {
  return Boolean(accessToken || refreshToken);
}

/** Carrega a sessão no boot e migra o localStorage da 1.1.0 para o cofre. */
export async function carregarSessao(): Promise<void> {
  if (!isNativo()) {
    // Web: o access continua no localStorage; o refresh é cookie httpOnly.
    try { accessToken = localStorage.getItem(CHAVE_TOKEN); } catch { accessToken = null; }
    return;
  }
  const c = await cofre();
  const velhoRefresh = localStorage.getItem(CHAVE_REFRESH);
  const velhoToken = localStorage.getItem(CHAVE_TOKEN);
  const cofreRefresh = await c.ler(CHAVE_REFRESH);
  const cofreToken = await c.ler(CHAVE_TOKEN);

  if (velhoRefresh && !cofreRefresh) {
    await c.gravar(CHAVE_REFRESH, velhoRefresh);
    refreshToken = velhoRefresh;
  } else {
    refreshToken = cofreRefresh;
  }
  if (velhoToken && !cofreToken) {
    await c.gravar(CHAVE_TOKEN, velhoToken);
    accessToken = velhoToken;
  } else {
    accessToken = cofreToken;
  }
  // A partir daqui o nativo não guarda mais nada de sessão no localStorage.
  localStorage.removeItem(CHAVE_REFRESH);
  localStorage.removeItem(CHAVE_TOKEN);
}

export async function guardarToken(token: string | null): Promise<void> {
  accessToken = token;
  if (!isNativo()) {
    try {
      if (token) localStorage.setItem(CHAVE_TOKEN, token);
      else localStorage.removeItem(CHAVE_TOKEN);
    } catch { /* modo privado sem storage: segue só em memória */ }
    return;
  }
  const c = await cofre();
  if (token) await c.gravar(CHAVE_TOKEN, token);
  else await c.apagar(CHAVE_TOKEN);
}

export async function guardarRefresh(token: string | null): Promise<void> {
  if (!isNativo()) return; // web: cookie httpOnly, o JS não toca
  refreshToken = token;
  const c = await cofre();
  if (token) await c.gravar(CHAVE_REFRESH, token);
  else await c.apagar(CHAVE_REFRESH);
}

/** Aplica a sessão de /auth/login, /auth/cadastro ou webauthn/finish. */
export async function guardarSessao(corpo: SessaoRecebida): Promise<void> {
  await guardarToken(corpo.token);
  if (corpo.nome) localStorage.setItem("nome", corpo.nome);
  if (corpo.refresh_token) await guardarRefresh(corpo.refresh_token);
}

/** Teto para apagar os dados offline: a abertura do IndexedDB pode ficar
 *  bloqueada (outra aba com versão antiga aberta) sem nunca resolver nem
 *  rejeitar, e o logout não pode esperar por isso. */
const LIMITE_LIMPEZA_OFFLINE_MS = 2000;

function comLimite<T>(p: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const estouro = new Promise<never>((_, rejeitar) => {
    timer = setTimeout(() => rejeitar(new Error("tempo esgotado")), LIMITE_LIMPEZA_OFFLINE_MS);
  });
  return Promise.race([p, estouro]).finally(() => clearTimeout(timer));
}

/** Esquece os tokens E os dados offline (logout, sessão vencida, troca de
 *  servidor).
 *
 *  O cache de GETs guarda respostas em claro, chaveado só pelo caminho, e a fila
 *  guarda escritas pendentes que o replay mandaria ao servidor atual: sobrevivendo
 *  ao fim da sessão, mostrariam dados de uma conta a quem entrar depois e
 *  reenviariam edições para outra conta ou outro servidor. Ponto único de
 *  propósito — todo caminho que encerra a sessão passa por aqui. Um refresh bem
 *  sucedido NÃO passa (a sessão continua), então a fila sobrevive a ele.
 *
 *  `preservarFila` é para quando o fim da sessão NÃO foi escolha do dono e ele
 *  vai entrar de novo na MESMA conta e servidor: biometria cancelada/falha
 *  ("Entrar com senha") e sessão vencida (refresh recusado). As edições offline
 *  dele não podem ser descartadas; o cache (leitura em claro) sai do mesmo jeito. */
export async function limparSessao(opcoes: { preservarFila?: boolean } = {}): Promise<void> {
  await guardarToken(null);
  await guardarRefresh(null);
  accessToken = null;
  refreshToken = null;
  localStorage.removeItem("nome");
  // Os tokens já foram; uma falha ou travamento do IndexedDB (modo privado,
  // bloqueado) não pode impedir o logout, mas também não passa em silêncio.
  const tarefas = [comLimite(limparCache())];
  if (!opcoes.preservarFila) tarefas.push(comLimite(limparFila()));
  for (const r of await Promise.allSettled(tarefas)) {
    if (r.status === "rejected") console.warn("Não foi possível apagar os dados offline:", r.reason);
  }
}
