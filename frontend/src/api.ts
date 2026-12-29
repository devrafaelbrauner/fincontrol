import { guardarGet, lerGet } from "./offline/cache";
import { atualizarContadores, definirOffline, registrarCacheEm } from "./offline/estadoOffline";
import { type ItemFila, enfileirar } from "./offline/fila";
import { aplicarOtimista } from "./offline/otimista";
import { drenarFila, type RespostaFila, type Resultado } from "./offline/sincronizador";
import { drenarEntreAbas, RESULTADO_OUTRA_ABA } from "./offline/travaEntreAbas";
import { baseLocal, relerInfo, tokenLocal } from "./backendLocal";
import { abrirAnexoNaCasca } from "./nativo/cascaAndroid";
import { isAndroidLocal, isBackendLocal, isNativo } from "./plataforma";
import { guardarRefresh, guardarSessao as salvarSessao, guardarToken, getRefresh, getToken, limparSessao } from "./sessao";
import { getApiBase } from "./servidor";

export { isNativo };
export { getToken } from "./sessao";

/** Falha de REDE (o fetch rejeitou), distinta de um erro HTTP nosso. Só ela
 *  dispara o caminho offline: um 401/409/500 é resposta do servidor e não pode
 *  ser confundido com "estou sem conexão". */
function ehFalhaDeRede(e: unknown): boolean {
  return e instanceof TypeError || (e as { name?: string } | null)?.name === "AbortError";
}

/** Prefixos cuja escrita pode esperar na fila. Ficam de fora IA, push, auth,
 *  importação e anexos: dependem do servidor na hora (ou são multipart). */
const ENFILEIRAVEIS = [
  "/variaveis", "/entradas", "/metas", "/categorias", "/orcamentos",
  "/compromissos", "/contas-fixas", "/contas-bancarias", "/lembretes",
];

function podeEnfileirar(path: string, method: string): boolean {
  if (!["POST", "PATCH", "PUT", "DELETE"].includes(method)) return false;
  return ENFILEIRAVEIS.some((p) => path === p || path.startsWith(`${p}/`));
}

function cabecalhoIfMatch(options: RequestInit): string | null {
  const h = options.headers;
  if (!h || Array.isArray(h)) return null;
  const bruto = (h as Record<string, string>)["If-Match"];
  return bruto ?? null;
}

/** Cabeçalhos que identificam o cliente nativo (e opcionalmente carregam o refresh token). */
function headersNativos(comRefresh = false): Record<string, string> {
  if (!isNativo()) return {};
  const h: Record<string, string> = { "X-Client": "native" };
  const r = comRefresh ? getRefresh() : null;
  if (r) h["X-Refresh-Token"] = r;
  return h;
}

/** O 401 veio do token do backend local (não do JWT)? Lido de um clone para a
 *  resposta seguir intacta para quem chamou. */
async function ehTokenLocal(res: Response): Promise<boolean> {
  const corpo = await res.clone().json().catch(() => null);
  return (corpo as { detail?: unknown } | null)?.detail === "token_local";
}

/** Modo local: envia ao backend embutido com o token da casca. Sem backend
 *  pronto a requisição nem sai — o `TypeError` é o mesmo da falha de rede,
 *  então cache e fila offline assumem, e token e JWT não vão para uma porta
 *  que outro processo pode ter pegado depois de um reinício. */
async function enviarLocal(caminho: string, init: RequestInit): Promise<Response> {
  const base = baseLocal();
  const token = tokenLocal();
  if (!base || !token) throw new TypeError("O FinControl ainda está abrindo. Tente de novo em instantes.");
  const headers = new Headers(init.headers);
  headers.set("X-FinControl-Token", token);
  // Sem cookies no modo local: o refresh vai por X-Refresh-Token, e o CORS local
  // recusa credenciais.
  return fetch(base + caminho, { ...init, headers, credentials: "omit" });
}

/** Único ponto de saída para a API. Fora do modo local é o `fetch` de sempre,
 *  exceto no app nativo: ali o cookie não trafega (WebView cross-origin), o refresh
 *  vai em `X-Refresh-Token`, e o backend responde CORS SEM credenciais para as
 *  origens dos apps (`https://localhost` é de qualquer app Capacitor). Pedir
 *  `include` contra uma resposta sem `Allow-Credentials` o navegador recusa. */
async function buscar(caminho: string, init: RequestInit): Promise<Response> {
  if (!isBackendLocal()) return fetch(getApiBase() + caminho, isNativo() ? { ...init, credentials: "omit" } : init);
  const res = await enviarLocal(caminho, init);
  if (res.status !== 401 || !(await ehTokenLocal(res))) return res;
  // O backend reiniciou (porta e token novos): relê e repete uma vez. Não é
  // sessão vencida — nada de refresh nem de deslogar.
  try { await relerInfo(); } catch { /* ainda reiniciando: o envio cai no TypeError */ }
  const repetida = await enviarLocal(caminho, init);
  if (repetida.status === 401 && (await ehTokenLocal(repetida))) {
    // Token novo recusado de novo: trata como backend indisponível (offline),
    // em vez de deixar o 401 parecer sessão vencida para o comAuth.
    throw new TypeError("O FinControl local recusou a conexão.");
  }
  return repetida;
}

/** Texto legível do `detail` de um erro da API.
 *
 *  Num 422 o FastAPI manda uma LISTA de erros de campo, não uma string — e
 *  `new Error(lista)` virava o toast "[object Object]", que não diz nem qual
 *  campo recusou. Aqui vira "data: Data deve estar no formato YYYY-MM-DD". */
export function mensagemDeErro(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const partes = detail.map((d) => {
      const e = d as { loc?: unknown[]; msg?: string };
      // loc é ["body", "campo"] — ou ["query", "de"], desde que os filtros de
      // data também validam no schema. Onde o valor veio é ruído para quem lê:
      // o que importa é o nome do campo.
      const ORIGENS = ["body", "query", "path"];
      const campo = Array.isArray(e.loc)
        ? e.loc.filter((l) => typeof l === "string" && !ORIGENS.includes(l)).join(".")
        : "";
      const msg = (e.msg ?? "").replace(/^Value error, /, "");
      return campo && msg ? `${campo}: ${msg}` : msg || campo;
    }).filter(Boolean);
    if (partes.length) return partes.join(" · ");
  }
  return fallback;
}

/** Aplica a sessão devolvida por /auth/login ou /auth/webauthn/login/finish.
 *
 *  Async porque, no nativo, o token vai para o cofre do aparelho — quem chama
 *  precisa do `await` antes de navegar, senão a tela nova lê a sessão vazia. */
export async function aplicarSessao(corpo: { token: string; refresh_token?: string; nome?: string | null }) {
  await salvarSessao(corpo);
}

async function postAuth(path: string, body: unknown): Promise<void> {
  const res = await buscar("/api/auth/" + path, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", ...headersNativos() },
    body: JSON.stringify(body),
  });
  const corpo = await res.json().catch(() => null);
  if (!res.ok) {
    // O status vai junto: quem trata o erro não deveria precisar casar substring
    // de mensagem em português — reescrever um `detail` no backend quebraria o
    // tratamento em silêncio.
    const erro = new Error(mensagemDeErro(corpo?.detail, res.statusText)) as Error & { status?: number };
    erro.status = res.status;
    throw erro;
  }
  await salvarSessao(corpo);
}

export interface ResultadoMfa {
  ativo: boolean;
  /** A troca/desativação derrubou as outras sessões (esta já foi reemitida). */
  sessoesEncerradas: boolean;
}

/** Confirma (troca de autenticador) ou desativa o 2FA.
 *
 *  Trocar o autenticador revoga TODAS as sessões no servidor. Se o pedido provou
 *  ser da sessão atual (refresh no cookie da web, ou no header `X-Refresh-Token`
 *  do nativo), a resposta traz uma sessão nova para este aparelho: aplicá-la aqui
 *  evita que a próxima chamada leve 401 e jogue quem acabou de fazer a troca na
 *  tela de login. Sem essa prova o servidor não devolve token algum e o cliente
 *  vai ao login.
 *
 *  Desativar e a primeira ativação exigem também a senha atual (`senha`). Senha errada volta como 403,
 *  que chega aqui como erro comum e NÃO derruba a sessão (um 401 derrubaria). */
export async function mfaAlterar(acao: "confirmar" | "desativar", codigo: string, senha?: string): Promise<ResultadoMfa> {
  const r = await api<{ ativo: boolean; token?: string; refresh_token?: string; sessoes_encerradas?: boolean }>(
    `/auth/mfa/${acao}`,
    { method: "POST", body: JSON.stringify(senha ? { codigo, senha } : { codigo }), headers: headersNativos(true) },
  );
  if (r.token) await aplicarSessao({ token: r.token, refresh_token: r.refresh_token });
  else if (r.sessoes_encerradas) {
    await limparSessao();
    window.location.href = "/login";
  }
  return { ativo: r.ativo, sessoesEncerradas: r.sessoes_encerradas === true };
}

/** Login: autentica e guarda o access token (e, no nativo, o refresh token). */
export const login = (dados: { email: string; senha: string; codigo_totp?: string | null; lembrar?: boolean }) =>
  postAuth("login", dados);

/** Cadastro (primeiro uso): cria a conta única e já entra logado. */
export const cadastrar = (dados: { nome: string; telefone: string; email: string; senha: string }) =>
  postAuth("cadastro", dados);

/** Público: existe conta configurada? Decide entre tela de login e de cadastro.
 *
 *  `null` = não deu para saber (backend fora do ar, 502 do Caddy durante o boot).
 *  Distinguir isso de `true` importa: "tem conta" esconde o link de cadastro, e
 *  fazer isso na dúvida trancaria o primeiro acesso de uma instalação nova cujo
 *  backend só demorou a subir — sem conta para entrar e sem caminho para criar. */
export async function contaConfigurada(): Promise<boolean | null> {
  try {
    const res = await buscar("/api/auth/status", { credentials: "include" });
    if (!res.ok) return null;
    return ((await res.json()) as { configurado: boolean }).configurado;
  } catch {
    return null;
  }
}

async function irParaLogin(): Promise<never> {
  // Sessão vencida não é escolha do dono: tokens e cache saem, mas a fila de
  // escritas offline fica para ser reenviada depois de entrar de novo (mesmo
  // servidor). Quem encerra a sessão por vontade própria passa pelo aviso do
  // "Sair"; troca de servidor continua descartando a fila.
  await limparSessao({ preservarFila: true });
  window.location.href = "/login";
  throw new Error("Não autenticado");
}

async function renovarAgora(): Promise<string | null> {
  const res = await buscar("/api/auth/refresh", {
    method: "POST",
    credentials: "include",
    headers: headersNativos(true),
  });
  if (!res.ok) return null;
  const { token, refresh_token } = (await res.json()) as { token: string; refresh_token?: string };
  await guardarToken(token);
  if (refresh_token) await guardarRefresh(refresh_token);
  return token;
}

/** Renovação em voo, compartilhada por todas as chamadas que esbarrarem no 401. */
let renovacaoEmVoo: Promise<string | null> | null = null;

/** Renova o access token: web usa o cookie httpOnly; nativo manda o refresh token por header.
 *
 *  **Single-flight de propósito.** Uma tela com `Promise.all` (Dashboard, Análises)
 *  dispara várias chamadas de uma vez; vencido o access token, todas voltam 401
 *  juntas. Sem compartilhar a renovação, viravam N POSTs a /refresh com o MESMO
 *  refresh token: o primeiro rotaciona e os demais chegam com o token já gasto,
 *  que o servidor lê como vazamento e responde revogando TODAS as sessões — o
 *  iPhone e o Mac caíam na tela de login por causa de um F5 no navegador.
 *  Reproduzido com 6 chamadas: 3 sessões viravam 0. O servidor ganhou uma janela
 *  de graça para o mesmo caso (auth.JANELA_GRACA_SEGUNDOS); os dois lados juntos
 *  é que fecham o buraco — este evita a corrida, aquele perdoa a que escapar. */
function renovar(): Promise<string | null> {
  if (!renovacaoEmVoo) {
    // Zera na conclusão para que o próximo 401 (dali a 30 min) renove de novo,
    // em vez de reaproveitar um token já vencido.
    renovacaoEmVoo = renovarAgora().finally(() => { renovacaoEmVoo = null; });
  }
  return renovacaoEmVoo;
}

/** Rotas de /auth que exigem o access token (conferido em `require_auth`:
 *  auth.py para /mfa, webauthn_routes.py para credenciais e register/*).
 *  As demais — login, refresh, status, webauthn/login/* — são públicas: ali o
 *  401 é credencial errada, não sessão vencida, e não renova. */
const AUTENTICADAS_EM_AUTH = ["/auth/mfa", "/auth/webauthn/credenciais", "/auth/webauthn/register"];

function exigeSessao(path: string): boolean {
  if (!path.startsWith("/auth")) return true;
  const limpo = path.split("?")[0];
  return AUTENTICADAS_EM_AUTH.some((p) => limpo === p || limpo.startsWith(p + "/"));
}

/** fetch com Bearer atual; em 401 (fora das rotas públicas de /auth) tenta renovar uma vez e repete. */
async function comAuth(path: string, montar: (token: string | null) => RequestInit): Promise<Response> {
  let res = await buscar("/api" + path, { credentials: "include", ...montar(getToken()) });
  if (res.status === 401 && exigeSessao(path)) {
    const novo = await renovar();
    if (!novo) await irParaLogin();
    res = await buscar("/api" + path, { credentials: "include", ...montar(novo) });
    if (res.status === 401) await irParaLogin();
  }
  return res;
}

async function corpoOuErro<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const corpo = await res.json().catch(() => null);
    const erro = new Error(mensagemDeErro(corpo?.detail, res.statusText)) as Error & { status?: number };
    // O status acompanha o erro para quem quiser distinguir um conflito de
    // edição (409) de um erro qualquer — casar substring de mensagem quebraria
    // no dia em que o texto mudasse.
    erro.status = res.status;
    throw erro;
  }
  return res.json();
}

/** O erro é um conflito de edição (409)? A tela recarrega para mostrar a versão
 *  atual em vez de insistir com a cópia velha. */
export function ehConflito(e: unknown): boolean {
  return (e as { status?: number } | null)?.status === 409;
}

const ID_OTIMISTA = /\/-\d+(?:\/|$|\?)/;

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const metodo = (options.method ?? "GET").toUpperCase();
  if (metodo === "GET") return buscarComCache<T>(path, options);
  if (["PATCH", "PUT", "DELETE"].includes(metodo) && ID_OTIMISTA.test(path)) {
    throw new Error("Este lançamento ainda não foi salvo no servidor.");
  }

  try {
    return await executarMutacao<T>(path, options);
  } catch (e) {
    if (!ehFalhaDeRede(e) || !podeEnfileirar(path, metodo)) throw e;
    // Sem conexão: guarda a escrita (com o If-Match lido na tela) para o replay
    // e reflete a mudança no cache, para a leitura offline não mostrar o dado
    // velho como se nada tivesse acontecido.
    const item = await enfileirar({
      method: metodo,
      path,
      body: typeof options.body === "string" ? options.body : null,
      ifMatch: cabecalhoIfMatch(options),
    });
    await aplicarOtimista(item);
    definirOffline(true);
    await atualizarContadores();
    // Resposta sintética: a tela segue o fluxo (o refetch cai no cache) e o
    // banner mostra que há escrita pendente. O id negativo é o mesmo do item
    // otimista no cache, para quem usar o retorno não pegar um id diferente.
    return (metodo === "POST" ? { id: -item.id } : { ok: true }) as T;
  }
}

async function executarMutacao<T>(path: string, options: RequestInit): Promise<T> {
  const res = await comAuth(path, (token) => ({
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers ?? {}),
    },
  }));
  if (res.status === 401 && path.startsWith("/auth")) {
    const corpo = await res.json().catch(() => null);
    throw new Error(mensagemDeErro(corpo?.detail, res.statusText));
  }
  return corpoOuErro<T>(res);
}

/** GET: guarda a última resposta boa e, se a rede cair, serve o snapshot. */
async function buscarComCache<T>(path: string, options: RequestInit): Promise<T> {
  try {
    const res = await comAuth(path, (token) => ({
      ...options,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers ?? {}),
      },
    }));
    const dados = await corpoOuErro<T>(res);
    try { await guardarGet(path, dados); } catch { /* sem armazém, segue online */ }
    definirOffline(false);
    registrarCacheEm(null);
    return dados;
  } catch (e) {
    if (!ehFalhaDeRede(e)) throw e;
    const rascunho = await lerGet<T>(path).catch(() => null);
    definirOffline(true);
    if (rascunho) {
      registrarCacheEm(rascunho.em);
      return rascunho.dados;
    }
    throw new Error("Sem conexão e sem dados salvos para esta tela.");
  }
}

/** Reenvia um item da fila direto no fetch (sem passar por `api`, para não
 *  reenfileirar em loop). O 409 sobe como status para o sincronizador marcar. */
async function executarDaFila(item: ItemFila): Promise<RespostaFila> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (item.ifMatch) headers["If-Match"] = item.ifMatch;
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await buscar("/api" + item.path, {
    method: item.method,
    credentials: "include",
    headers,
    body: item.body ?? undefined,
  });
  if (!res.ok) {
    const corpo = await res.json().catch(() => null);
    return {
      status: res.status,
      detail: mensagemDeErro(corpo?.detail, res.statusText),
      retryAfter: res.headers.get("Retry-After"),
    };
  }
  return { status: res.status };
}

let sincronizacaoEmVoo: Promise<Resultado> | null = null;
/** Instante (ms) antes do qual o servidor pediu para não tentar de novo (429). */
let naoAntesDe = 0;
/** Cancela o único timer de retry pendente (nunca periódico); `undefined` sem timer. */
let cancelarRetry: (() => void) | undefined;

/** Só para testes: cancela o timer de retry e zera o estado de módulo da sincronização. */
export function _reiniciarSincronizacaoParaTeste(): void {
  cancelarRetry?.();
  cancelarRetry = undefined;
  naoAntesDe = 0;
  sincronizacaoEmVoo = null;
}

/** Depois de um drain: com 429 (`ms` definido) arma o guarda e UM timer de
 *  retry; sem 429 libera o guarda e cancela qualquer timer pendente. */
function agendarRetry(ms: number | undefined): void {
  cancelarRetry?.();
  cancelarRetry = undefined;
  if (ms === undefined) {
    naoAntesDe = 0;
    return;
  }
  naoAntesDe = Date.now() + ms;
  const timer = setTimeout(() => {
    // O timer é a autoridade do prazo: zera o guarda para que um disparo
    // adiantado em 1 ms não seja recusado pelo próprio guarda.
    cancelarRetry = undefined;
    naoAntesDe = 0;
    void sincronizar();
  }, ms);
  cancelarRetry = () => clearTimeout(timer);
}

/** Repete a fila offline. Chamado quando a conexão volta, no foreground e no
 *  boot. Single-flight: dois drains concorrentes leriam os MESMOS itens e os
 *  enviariam em dobro. Devolve o resultado do replay (quem aguarda, como o aviso
 *  do "Sair", precisa saber POR QUE a fila não zerou). Depois de um 429, novos
 *  disparos antes do `Retry-After` são recusados sem tocar o servidor.
 *
 *  O single-flight é por ABA; entre abas a trava do navegador (Web Locks) deixa
 *  uma só drenar por vez. A aba que não pega a trava devolve um resultado neutro
 *  e não mexe no estado de Retry-After: quem tem a trava drena a fila
 *  compartilhada, e os próximos gatilhos desta aba seguem valendo. */
export function sincronizar(): Promise<Resultado> {
  if (sincronizacaoEmVoo) return sincronizacaoEmVoo;
  const restante = naoAntesDe - Date.now();
  if (restante > 0) {
    return Promise.resolve({
      aplicados: 0, conflitos: 0, erros: 0, parouPorRede: false, precisaLogin: false, retryAfterMs: restante,
    });
  }
  // 401 no meio do replay tenta renovar UMA vez (mesmo single-flight das
  // chamadas normais) antes de desistir e mandar para o login.
  sincronizacaoEmVoo = drenarEntreAbas(() => drenarFila(executarDaFila, async () => Boolean(await renovar())))
    .then((r) => { if (r !== RESULTADO_OUTRA_ABA) agendarRetry(r.retryAfterMs); return r; })
    .finally(() => { sincronizacaoEmVoo = null; });
  return sincronizacaoEmVoo;
}

/** Upload multipart — não define Content-Type manualmente (o browser define com o boundary correto).
 *  `campos` vai junto como fields de formulário (ex.: separador/mapeamento do importador). */
export async function apiUpload<T>(path: string, arquivo: File, campos?: Record<string, string>): Promise<T> {
  const form = new FormData();
  form.append("arquivo", arquivo);
  for (const [chave, valor] of Object.entries(campos ?? {})) form.append(chave, valor);
  const res = await comAuth(path, (token) => ({
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : ({} as Record<string, string>),
    body: form,
  }));
  return corpoOuErro<T>(res);
}

/** Abre um anexo. Web/celular/nuvem: baixa autenticado e abre a object URL no
 *  navegador. Modo local: a WebView não tem para onde mandar uma object URL. No
 *  desktop o backend abre o arquivo no app padrão do sistema (204); no Android
 *  ele devolve `{caminho}` em `uploads/`, e a casca abre pelo FileProvider. */
export async function abrirAnexo(anexoId: number): Promise<void> {
  if (isBackendLocal()) {
    const res = await comAuth(`/anexos/${anexoId}/abrir`, (token) => ({
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : ({} as Record<string, string>),
    }));
    if (!res.ok) throw new Error("Não foi possível abrir o anexo");
    // Desktop: 204 sem corpo, o backend já abriu. Android: quem abre é a casca.
    if (isAndroidLocal()) await abrirAnexoNaCasca((await res.json() as { caminho: string }).caminho);
    return;
  }
  const res = await comAuth(`/anexos/${anexoId}`, (token) => ({
    headers: token ? { Authorization: `Bearer ${token}` } : ({} as Record<string, string>),
  }));
  if (!res.ok) throw new Error("Não foi possível abrir o anexo");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export async function logout(todos = false): Promise<void> {
  await buscar("/api/auth/logout" + (todos ? "?todos=1" : ""), {
    method: "POST",
    credentials: "include",
    // `true` manda o X-Refresh-Token. Sem ele, o app nativo — onde o cookie não
    // trafega (WebView cross-origin) — pedia logout sem se identificar: o
    // servidor não tinha o que revogar e a sessão seguia viva por até 30 dias,
    // enquanto o "Sair" parecia ter funcionado porque limpava o armazenamento.
    headers: headersNativos(true),
  }).catch(() => {});
  await limparSessao();
  window.location.href = "/login";
}

export const brl = (cents: number) =>
  (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

/** Valor curto, para rótulo de eixo: "R$ 1,2 mil", "R$ 125 mil", "R$ 1,2 mi".
 *
 *  Existe porque `brl()` por extenso não cabe num eixo — "R$ 8.090,48" ocupa
 *  quase um terço da largura do gráfico num celular, e são três ou quatro
 *  desses empilhados na lateral. Aqui a precisão não importa: o eixo dá a
 *  ordem de grandeza, e o valor exato está na linha de leitura.
 *
 *  Uma casa decimal só abaixo de 100 unidades ("R$ 1,2 mil" mas "R$ 125 mil"):
 *  acima disso o dígito depois da vírgula é ruído que só alarga o rótulo. */
export function abreviarBRL(cents: number, comMoeda = true): string {
  const reais = cents / 100;
  const sinal = reais < 0 ? "-" : "";
  const abs = Math.abs(reais);
  const pre = `${sinal}${comMoeda ? "R$ " : ""}`;
  const fmt = (n: number) => n.toLocaleString("pt-BR", { maximumFractionDigits: Math.abs(n) < 100 ? 1 : 0 });
  if (abs >= 1_000_000) return `${pre}${fmt(abs / 1_000_000)} mi`;
  if (abs >= 1_000) return `${pre}${fmt(abs / 1_000)} mil`;
  return `${pre}${abs.toLocaleString("pt-BR", { maximumFractionDigits: 0 })}`;
}

/** "R$ 12,34" | "12,34" | "12.34" → 1234 centavos */
export const paraCents = (texto: string) => {
  let t = texto.replace(/[^\d,.-]/g, "");
  if (t.includes(",")) {
    // Com vírgula, ela é o decimal e os pontos são milhar: "1.234,56".
    // (Antes, o parseFloat parava no segundo ponto e "1.234,56" virava R$ 1,23.)
    t = t.replace(/\./g, "").replace(",", ".");
  } else if (/^\d{1,3}(\.\d{3})+$/.test(t)) {
    // Só pontos, em grupos de 3: milhar à brasileira — "1.500" é mil e
    // quinhentos, não um real e cinquenta. "1.50" segue sendo decimal.
    t = t.replace(/\./g, "");
  }
  return Math.round(parseFloat(t) * 100);
};

/** Data local (não UTC): à noite o toISOString() já viraria o dia/mês seguinte. */
export const hojeISO = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export const competenciaAtual = () => hojeISO().slice(0, 7);
