/** Gera o `latest.json` do updater do Tauri 2 a partir dos pacotes buildados.
 *
 * O tauri-action sabe fazer isso, mas publica no MESMO repositório do workflow —
 * o código fica em `fincontrol` e os binários vão para o repo de releases
 * (`fincontrol-releases`). Então o manifesto é montado à mão, apontando para os
 * assets do repo de releases.
 *
 * Uso:
 *   node scripts/latest-json.mjs --versao 1.2.0 --tag v1.2.0 \
 *     --repo devrafaelbrauner/fincontrol-releases --dir ./artefatos [--notas "..."]
 *
 * Pacotes de atualização do Tauri 2 (`createUpdaterArtifacts: true`), cada um com
 * o `.sig` ao lado: `*.app.tar.gz` de aarch64 → `darwin-aarch64`; `*.msi` →
 * `windows-x86_64` (ou o `*-setup.exe` do NSIS, só se não houver `.msi` ASSINADO).
 * Sem assinatura vira aviso e o asset não ocupa a plataforma; faltar
 * `windows-x86_64` ou `darwin-aarch64` encerra com erro — melhor falhar alto do que
 * publicar um manifesto sem a plataforma.
 *
 * Plataforma repetida falha: dois assets assinados do mesmo tipo na mesma
 * plataforma (dois `.msi`, dois `.app.tar.gz` aarch64) encerram com erro SEM
 * escrever o manifesto — sobrescrever em silêncio poderia trocar o pacote que o
 * updater serve. Entre tipos diferentes na mesma plataforma, MSI > NSIS, e o
 * descarte do NSIS é registrado. */

import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";

function argumento(nome) {
  const i = process.argv.indexOf(`--${nome}`);
  return i >= 0 ? process.argv[i + 1] : undefined;
}

const versao = argumento("versao");
const tag = argumento("tag");
const repo = argumento("repo");
const dir = argumento("dir") ?? ".";
const notas = argumento("notas") ?? `FinControl ${versao}`;

if (!versao || !tag || !repo) {
  console.error("faltando --versao, --tag ou --repo");
  process.exit(1);
}

/** Lista recursiva de arquivos. */
function arquivos(base) {
  const saida = [];
  for (const nome of readdirSync(base)) {
    const caminho = join(base, nome);
    if (statSync(caminho).isDirectory()) saida.push(...arquivos(caminho));
    else saida.push(caminho);
  }
  return saida;
}

const todos = arquivos(dir);
const assets = todos.filter((f) => !f.endsWith(".sig"));

/** Classifica um asset em { chave: plataforma do updater, tipo } ou null. */
function classificar(arquivo) {
  const nome = arquivo.toLowerCase();
  if (nome.endsWith(".app.tar.gz")) {
    return nome.includes("aarch64") ? { chave: "darwin-aarch64", tipo: "app" } : null;
  }
  if (nome.endsWith(".msi")) return { chave: "windows-x86_64", tipo: "msi" };
  if (nome.endsWith("-setup.exe")) return { chave: "windows-x86_64", tipo: "nsis" };
  return null;
}

// Preferência entre tipos da mesma plataforma (menor vence).
const PREFERENCIA = { app: 0, msi: 0, nsis: 1 };

// plataforma -> tipo -> [arquivos assinados]
const candidatos = {};
for (const arquivo of assets) {
  const classe = classificar(arquivo);
  if (!classe) continue;
  const sig = `${arquivo}.sig`;
  if (!todos.includes(sig)) {
    console.error(`AVISO: ${arquivo} sem assinatura (${sig}); a plataforma ${classe.chave} ficou de fora.`);
    continue;
  }
  const porTipo = (candidatos[classe.chave] ??= {});
  (porTipo[classe.tipo] ??= []).push(arquivo);
}

const plataformas = {};
for (const [chave, porTipo] of Object.entries(candidatos)) {
  for (const [tipo, lista] of Object.entries(porTipo)) {
    if (lista.length > 1) {
      console.error(
        `plataforma ${chave} repetida: ${lista.length} pacotes ${tipo} assinados (${lista.join(", ")}) — latest.json não publicado.`,
      );
      process.exit(1);
    }
  }
  const tipos = Object.keys(porTipo).sort((a, b) => PREFERENCIA[a] - PREFERENCIA[b]);
  const [vencedor, ...descartados] = tipos;
  for (const tipo of descartados) {
    console.error(
      `AVISO: ${chave}: usando ${vencedor.toUpperCase()}; ${tipo.toUpperCase()} (${porTipo[tipo][0]}) descartado.`,
    );
  }
  const arquivo = porTipo[vencedor][0];
  plataformas[chave] = {
    signature: readFileSync(`${arquivo}.sig`, "utf8").trim(),
    url: `https://github.com/${repo}/releases/download/${tag}/${encodeURIComponent(basename(arquivo))}`,
  };
}

const faltando = ["windows-x86_64", "darwin-aarch64"].filter((p) => !plataformas[p]);
if (faltando.length > 0) {
  console.error(`plataforma(s) sem pacote de atualização assinado: ${faltando.join(", ")} — latest.json não publicado.`);
  process.exit(1);
}

const manifesto = {
  version: versao,
  notes: notas,
  pub_date: new Date().toISOString(),
  platforms: plataformas,
};

const destino = join(dir, "latest.json");
writeFileSync(destino, `${JSON.stringify(manifesto, null, 2)}\n`);
console.log(`latest.json escrito em ${destino} com ${Object.keys(plataformas).join(", ")}`);
