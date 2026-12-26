// Testes do gerador do latest.json do updater (SEC-11). O script não é importável
// (usa process.argv/process.exit no topo), então roda como CLI sobre fixtures em
// diretório temporário.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";

const SCRIPT = resolve(dirname(fileURLToPath(import.meta.url)), "latest-json.mjs");
const dirs = [];

/** Cria `arquivos` (caminho relativo → assinatura ou null) num diretório novo. */
function fixture(arquivos) {
  const dir = mkdtempSync(join(tmpdir(), "lj-"));
  dirs.push(dir);
  for (const [rel, sig] of Object.entries(arquivos)) {
    const caminho = join(dir, rel);
    mkdirSync(dirname(caminho), { recursive: true });
    writeFileSync(caminho, "binario");
    if (sig !== null) writeFileSync(`${caminho}.sig`, `${sig}\n`);
  }
  return dir;
}

function rodar(dir) {
  const r = spawnSync(
    process.execPath,
    [SCRIPT, "--versao", "1.2.1", "--tag", "v1.2.1", "--repo", "o/r", "--dir", dir],
    { encoding: "utf8" },
  );
  return { status: r.status, saida: `${r.stdout}${r.stderr}`, latest: join(dir, "latest.json") };
}

afterEach(() => {
  while (dirs.length > 0) rmSync(dirs.pop(), { recursive: true, force: true });
});

describe("latest-json.mjs", () => {
  it("gera o manifesto com darwin-aarch64 e windows-x86_64", () => {
    const dir = fixture({
      "mac/FinControl_aarch64.app.tar.gz": "sig-mac",
      "win/FinControl_x64_en-US.msi": "sig-msi",
    });
    const r = rodar(dir);
    expect(r.status).toBe(0);
    const manifesto = JSON.parse(readFileSync(r.latest, "utf8"));
    expect(Object.keys(manifesto.platforms).sort()).toEqual(["darwin-aarch64", "windows-x86_64"]);
    expect(manifesto.platforms["windows-x86_64"].signature).toBe("sig-msi");
  });

  it("prefere o MSI ao NSIS e registra o descarte", () => {
    const dir = fixture({
      "mac/FinControl_aarch64.app.tar.gz": "sig-mac",
      "win/FinControl_x64_en-US.msi": "sig-msi",
      "win/FinControl_x64-setup.exe": "sig-nsis",
    });
    const r = rodar(dir);
    expect(r.status).toBe(0);
    const win = JSON.parse(readFileSync(r.latest, "utf8")).platforms["windows-x86_64"];
    expect(win.url).toContain(".msi");
    expect(win.url).not.toContain("setup.exe");
    expect(r.saida).toMatch(/NSIS/);
  });

  it("usa o NSIS quando não há MSI assinado", () => {
    const dir = fixture({
      "mac/FinControl_aarch64.app.tar.gz": "sig-mac",
      "win/FinControl_x64-setup.exe": "sig-nsis",
    });
    const r = rodar(dir);
    expect(r.status).toBe(0);
    const win = JSON.parse(readFileSync(r.latest, "utf8")).platforms["windows-x86_64"];
    expect(win.url).toContain("setup.exe");
    expect(win.signature).toBe("sig-nsis");
  });

  it("falha e não escreve o manifesto com dois MSI assinados", () => {
    const dir = fixture({
      "mac/FinControl_aarch64.app.tar.gz": "sig-mac",
      "a/FinControl_a.msi": "sig-a",
      "b/FinControl_b.msi": "sig-b",
    });
    const r = rodar(dir);
    expect(r.status).toBe(1);
    expect(r.saida).toContain("windows-x86_64");
    expect(existsSync(r.latest)).toBe(false);
  });

  it("falha e não escreve o manifesto com dois .app.tar.gz aarch64 assinados", () => {
    const dir = fixture({
      "a/FinControl_aarch64.app.tar.gz": "sig-a",
      "b/Outro_aarch64.app.tar.gz": "sig-b",
      "win/FinControl_x64_en-US.msi": "sig-msi",
    });
    const r = rodar(dir);
    expect(r.status).toBe(1);
    expect(r.saida).toContain("darwin-aarch64");
    expect(existsSync(r.latest)).toBe(false);
  });

  it("um MSI sem .sig só avisa e não ocupa a plataforma", () => {
    const dir = fixture({
      "mac/FinControl_aarch64.app.tar.gz": "sig-mac",
      "a/FinControl_sem.msi": null,
      "b/FinControl_com.msi": "sig-com",
    });
    const r = rodar(dir);
    expect(r.status).toBe(0);
    expect(r.saida).toContain("AVISO");
    const win = JSON.parse(readFileSync(r.latest, "utf8")).platforms["windows-x86_64"];
    expect(win.url).toContain("FinControl_com.msi");
  });

  it("falha quando falta uma plataforma", () => {
    const dir = fixture({ "mac/FinControl_aarch64.app.tar.gz": "sig-mac" });
    const r = rodar(dir);
    expect(r.status).toBe(1);
    expect(r.saida).toContain("windows-x86_64");
    expect(existsSync(r.latest)).toBe(false);
  });
});
