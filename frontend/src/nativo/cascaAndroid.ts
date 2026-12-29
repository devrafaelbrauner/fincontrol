import { Capacitor, type Plugin } from "@capacitor/core";
import type { EstadoBackend } from "../backendLocal";

/** Resposta de `info()`: a base HTTP do backend no 127.0.0.1 e o token do processo. */
export interface InfoBackendAndroid {
  base: string;
  token: string;
}
/** Métodos nativos do plugin `BackendLocal` (casca Kotlin, sabor `local`). */
interface BackendLocalNativo {
  estado(): Promise<EstadoBackend>;
  info(): Promise<InfoBackendAndroid>;
  reiniciar(): Promise<void>;
  pastaDeDados(): Promise<{ caminho: string }>;
  abrirAnexo(opcoes: { caminho: string }): Promise<void>;
}

type BackendLocalPlugin = BackendLocalNativo & Plugin;
/** Ponte fina para o plugin `BackendLocal`, só registrado no sabor `local`
 *  (ver `PluginsDoSabor`). Sem lógica de boot: só converte a chamada nativa ao
 *  formato que `backendLocal.ts` espera, como o `nativo/cofre.ts` faz com o
 *  SecureStorage. O plugin real só existe no APK; fora dele (testes, web, iOS,
 *  `nuvem`) `registerPlugin` devolve um proxy que rejeita ao chamar — por isso
 *  ninguém importa este módulo sem `isAndroidLocal()`. */
let instancia: BackendLocalPlugin | null = null;

function plugin(): BackendLocalPlugin {
  // `registerPlugin` sem implementação JS devolve um proxy aos métodos nativos,
  // resolvidos pelos headers que a casca injeta no WebView do APK. Memoizado
  // como o `instancia` do `cofre.ts`: cada chamada depois da primeira soltaria
  // um `console.warn("…already registered…")` no core 8.4.2.
  instancia ??= Capacitor.registerPlugin<BackendLocalPlugin>("BackendLocal");
  return instancia;
}

export type PararDeOuvir = () => void;

/** Lê o estado atual da casca (`iniciando` | `pronto` | `falhou`). */
export function lerEstado(): Promise<EstadoBackend> {
  return plugin().estado();
}

/** Lê base e token do processo. Rejeita `nao_pronto` fora do `pronto`. */
export function lerInfo(): Promise<InfoBackendAndroid> {
  return plugin().info();
}

/** Pede à casca para relançar o processo; o progresso chega pelo evento. */
export function pedirReinicio(): Promise<void> {
  return plugin().reiniciar();
}

/** Caminho da pasta de dados do backend (banco, anexos, logs), para exibir. */
export async function lerPastaDeDados(): Promise<string> {
  return (await plugin().pastaDeDados()).caminho;
}

const MENSAGEM_DA_ABERTURA = new Map<string, string>([
  ["sem_app", "Este aparelho não tem um app para abrir esse tipo de arquivo. Instale um leitor de PDF ou de imagens e tente de novo."],
  ["caminho_invalido", "Não foi possível abrir o anexo: o arquivo não foi encontrado."],
  ["tipo_invalido", "Não foi possível abrir o anexo: este tipo de arquivo não pode ser aberto."],
]);
const MENSAGEM_PADRAO_DA_ABERTURA = "Não foi possível abrir o anexo.";

/** O texto para o usuário de uma recusa do `abrirAnexo` nativo. O Capacitor entrega o
 *  código do `reject(codigo, codigo)` em `code` (e igual em `message`). */
export function mensagemDaAberturaDoAnexo(erro: unknown): string {
  const { code, message } = (erro ?? {}) as { code?: unknown; message?: unknown };
  for (const candidato of [code, message]) {
    const texto = typeof candidato === "string" ? MENSAGEM_DA_ABERTURA.get(candidato) : undefined;
    if (texto) return texto;
  }
  return MENSAGEM_PADRAO_DA_ABERTURA;
}

/** Abre um anexo no app padrão do aparelho, pelo FileProvider da casca. `caminho`
 *  é o que o `/anexos/{id}/abrir` do backend devolve, relativo à pasta de dados
 *  (`uploads/<arquivo>`); a casca confere de novo que ele fica em `uploads/` e
 *  rejeita o resto (`caminho_invalido`, `tipo_invalido`, `sem_app`). Cada recusa
 *  sobe como `Error` com a mensagem legível, para a tela avisar o usuário. */
export async function abrirAnexoNaCasca(caminho: string): Promise<void> {
  try {
    await plugin().abrirAnexo({ caminho });
  } catch (erro) {
    throw new Error(mensagemDaAberturaDoAnexo(erro));
  }
}

/** Ouve o evento `estado` da casca. Devolve a função que para de ouvir.
 *
 *  O evento não é retido: registrar o listener ANTES de ler `estado()`, senão
 *  uma troca entre a leitura e o registro se perde. */
export async function ouvirEstado(
  aoMudar: (estado: EstadoBackend) => void,
): Promise<PararDeOuvir> {
  const handle = await plugin().addListener("estado", aoMudar);
  return () => { void handle.remove(); };
}
