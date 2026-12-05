import { realpath } from "node:fs/promises";
import path from "node:path";

import { isSafeRelativePath } from "@loengo/core";

export class UnsafePathError extends Error {
  override name = "UnsafePathError";
}

function assertInside(base: string, target: string, label: string): void {
  const rel = path.relative(base, target);
  if (rel === ".." || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel)) {
    throw new UnsafePathError(`${label} escapes ${base}`);
  }
}

/**
 * Junta `relative` (formato do manifesto, "/" como separador) a `root`, garantindo que o
 * resultado fica dentro de `root`. Segunda linha de defesa depois do schema do manifesto.
 */
export function resolveInside(root: string, relative: string): string {
  if (relative !== "." && !isSafeRelativePath(relative)) throw new UnsafePathError(`unsafe path: ${relative}`);
  const base = path.resolve(root);
  const target = relative === "." ? base : path.resolve(base, ...relative.split("/"));
  assertInside(base, target, relative);
  return target;
}

/** Como resolveInside, mas segue symlinks no disco (usado antes de executar). */
export async function realpathInside(root: string, relative: string): Promise<string> {
  const base = await realpath(root);
  const target = await realpath(resolveInside(root, relative));
  assertInside(base, target, relative);
  return target;
}
