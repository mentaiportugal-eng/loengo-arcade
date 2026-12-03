import type { GameManifest } from "@anhara/core";

import { resolveInside } from "./fs-safety";

export interface PlannedFile {
  path: string;
  size: number;
  sha256: string;
  executable: boolean;
  /** Ficheiro idêntico (mesmo SHA-256) na build instalada anteriormente. */
  reuseFrom?: string;
}

export interface InstallPlan {
  files: PlannedFile[];
  totalBytes: number;
  /** Bytes a descarregar no melhor caso (ficheiros reutilizados não contam). */
  downloadBytes: number;
}

/**
 * Atualização incremental por ficheiro: o que já existe com o mesmo hash na build
 * anterior é reutilizado (hardlink/cópia, depois de reverificado); o resto é descarregado.
 */
export function planInstall(manifest: GameManifest, previous?: { dir: string; manifest: GameManifest }): InstallPlan {
  const previousHashes = new Map(previous?.manifest.files.map((f) => [f.path, f.sha256]) ?? []);
  const files = manifest.files.map((f): PlannedFile => {
    const executable = f.executable === true || f.path === manifest.entry.executable;
    const planned: PlannedFile = { path: f.path, size: f.size, sha256: f.sha256, executable };
    if (previous && previousHashes.get(f.path) === f.sha256) {
      planned.reuseFrom = resolveInside(previous.dir, f.path);
    }
    return planned;
  });
  return {
    files,
    totalBytes: manifest.total_size,
    downloadBytes: files.filter((f) => !f.reuseFrom).reduce((sum, f) => sum + f.size, 0),
  };
}

export function chunk<T>(items: readonly T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}
