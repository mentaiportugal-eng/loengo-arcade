/**
 * Operações de ficheiros do instalador (corre no utilityProcess, mas é Node puro e testável).
 *
 * - Download com retoma (HTTP Range) para <dest>.partial, SHA-256 em streaming e
 *   limite de tamanho: nunca se escreve mais bytes do que o manifesto declara.
 * - O ficheiro final só aparece (rename atómico) depois de o hash coincidir.
 */
import { createHash, type Hash } from "node:crypto";
import { createReadStream, createWriteStream } from "node:fs";
import { chmod, copyFile, link, mkdir, rename, rm, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { Readable, Transform, type TransformCallback } from "node:stream";
import { pipeline } from "node:stream/promises";

import { resolveInside } from "./fs-safety";
import type { FileTask } from "./worker-protocol";

export class IntegrityError extends Error {
  override name = "IntegrityError";
}

export class HttpError extends Error {
  override name = "HttpError";
  constructor(readonly status: number) {
    super(`HTTP ${status}`);
  }
}

export interface IoOptions {
  signal?: AbortSignal;
  onBytes?: (bytes: number) => void;
  fetchImpl?: typeof fetch;
}

async function sizeOf(file: string): Promise<number | null> {
  try {
    return (await stat(file)).size;
  } catch {
    return null;
  }
}

async function feedHash(hash: Hash, file: string, signal?: AbortSignal): Promise<number> {
  let total = 0;
  for await (const chunk of createReadStream(file, { signal })) {
    hash.update(chunk as Buffer);
    total += (chunk as Buffer).length;
  }
  return total;
}

export async function hashFile(file: string, signal?: AbortSignal): Promise<{ sha256: string; size: number }> {
  const hash = createHash("sha256");
  const size = await feedHash(hash, file, signal);
  return { sha256: hash.digest("hex"), size };
}

class HashLimit extends Transform {
  written = 0;
  constructor(
    private readonly hash: Hash,
    private readonly limit: number,
    private readonly onBytes?: (n: number) => void,
  ) {
    super();
  }
  override _transform(chunk: Buffer, _enc: BufferEncoding, cb: TransformCallback) {
    this.written += chunk.length;
    if (this.written > this.limit) return cb(new IntegrityError("larger than declared size"));
    this.hash.update(chunk);
    this.onBytes?.(chunk.length);
    cb(null, chunk);
  }
}

export async function downloadFile(
  task: Pick<FileTask, "url" | "size" | "sha256">,
  dest: string,
  { signal, onBytes, fetchImpl = fetch }: IoOptions = {},
): Promise<void> {
  if (!task.url) throw new Error("missing download url");
  const partial = `${dest}.partial`;
  await mkdir(path.dirname(dest), { recursive: true });

  let hash = createHash("sha256");
  let offset = (await sizeOf(partial)) ?? 0;
  if (offset > task.size) {
    await rm(partial, { force: true });
    offset = 0;
  } else if (offset > 0) {
    await feedHash(hash, partial, signal); // retoma: o hash tem de incluir os bytes já presentes
    onBytes?.(offset);
  }

  if (offset < task.size) {
    const response = await fetchImpl(task.url, {
      headers: offset > 0 ? { Range: `bytes=${offset}-` } : {},
      signal,
    });
    if (offset > 0 && response.status === 200) {
      // Servidor ignorou o Range: recomeçar do zero.
      onBytes?.(-offset);
      offset = 0;
      hash = createHash("sha256");
    } else if (offset > 0 ? response.status !== 206 : !response.ok) {
      throw new HttpError(response.status);
    }
    if (!response.body) throw new HttpError(response.status);

    const limiter = new HashLimit(hash, task.size - offset, onBytes);
    try {
      await pipeline(
        Readable.fromWeb(response.body as import("node:stream/web").ReadableStream<Uint8Array>),
        limiter,
        createWriteStream(partial, { flags: offset > 0 ? "a" : "w" }),
        { signal },
      );
    } catch (err) {
      // Conteúdo inválido: o parcial não serve para retomar. Erros de rede: mantém-se.
      if (err instanceof IntegrityError) await rm(partial, { force: true });
      throw err;
    }
  } else if (task.size === 0) {
    await writeFile(partial, "");
  }

  const finalSize = (await sizeOf(partial)) ?? 0;
  if (finalSize !== task.size || hash.digest("hex") !== task.sha256) {
    await rm(partial, { force: true });
    throw new IntegrityError(`hash/size mismatch for ${path.basename(dest)}`);
  }
  await rename(partial, dest);
}

const RETRYABLE = (err: unknown) =>
  err instanceof IntegrityError ||
  (err instanceof HttpError && (err.status >= 500 || err.status === 408 || err.status === 429)) ||
  err instanceof TypeError; // erros de rede do fetch ("fetch failed")

export async function downloadWithRetry(
  task: Pick<FileTask, "url" | "size" | "sha256">,
  dest: string,
  options: IoOptions & { attempts?: number; backoffMs?: number } = {},
): Promise<void> {
  const attempts = options.attempts ?? 3;
  for (let attempt = 1; ; attempt++) {
    let reported = 0;
    try {
      await downloadFile(task, dest, {
        ...options,
        onBytes: (n) => {
          reported += n;
          options.onBytes?.(n);
        },
      });
      return;
    } catch (err) {
      options.onBytes?.(-reported); // desfaz o progresso desta tentativa
      if (options.signal?.aborted || attempt >= attempts || !RETRYABLE(err)) throw err;
      await new Promise((r) => setTimeout(r, (options.backoffMs ?? 500) * attempt));
    }
  }
}

/** Coloca um ficheiro da build: reutiliza (se o hash ainda coincidir) ou descarrega. */
export async function placeFile(task: FileTask, root: string, options: IoOptions = {}): Promise<void> {
  const dest = resolveInside(root, task.path);
  await mkdir(path.dirname(dest), { recursive: true });

  let placed = false;
  if (task.reuseFrom) {
    const existing = await hashFile(task.reuseFrom, options.signal).catch(() => null);
    if (existing && existing.sha256 === task.sha256 && existing.size === task.size) {
      await rm(dest, { force: true });
      await link(task.reuseFrom, dest).catch(() => copyFile(task.reuseFrom!, dest));
      options.onBytes?.(task.size);
      placed = true;
    }
  }
  if (!placed) await downloadWithRetry(task, dest, options);
  if (task.executable && process.platform !== "win32") await chmod(dest, 0o755);
}

/** Verifica ficheiros instalados; devolve os caminhos em falta ou corrompidos. */
export async function verifyFiles(
  root: string,
  files: Array<Pick<FileTask, "path" | "size" | "sha256">>,
  options: IoOptions = {},
): Promise<string[]> {
  const corrupted: string[] = [];
  await runPool(files, 4, async (file) => {
    const target = resolveInside(root, file.path);
    const actual = await hashFile(target, options.signal).catch(() => null);
    if (!actual || actual.size !== file.size || actual.sha256 !== file.sha256) corrupted.push(file.path);
    options.onBytes?.(file.size);
  });
  return corrupted.sort();
}

export async function runPool<T>(items: readonly T[], concurrency: number, fn: (item: T) => Promise<void>): Promise<void> {
  let next = 0;
  const workers = Array.from({ length: Math.min(concurrency, items.length) }, async () => {
    while (next < items.length) {
      const item = items[next++]!;
      await fn(item);
    }
  });
  await Promise.all(workers);
}
