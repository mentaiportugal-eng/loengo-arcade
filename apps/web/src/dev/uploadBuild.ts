/**
 * Upload de uma build diretamente do browser para o object storage (multipart S3):
 * a API só cria o upload e assina URLs; os bytes nunca passam pela API.
 */
import type { Schemas } from "@loengo/api-client";

import { api } from "../api";

type UploadCreateIn = Omit<Schemas["UploadCreateIn"], "size" | "version">;
type UploadOut = Schemas["UploadOut"];

const URL_BATCH = 20;
const CONCURRENCY = 3;
const PART_ATTEMPTS = 4;

export class UploadError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

async function putPart(url: string, body: Blob, signal?: AbortSignal): Promise<void> {
  for (let attempt = 1; ; attempt++) {
    try {
      const res = await fetch(url, { method: "PUT", body, signal });
      if (res.ok) return;
      if (res.status < 500 || attempt >= PART_ATTEMPTS) throw new UploadError(`part_http_${res.status}`);
    } catch (err) {
      if (signal?.aborted || err instanceof UploadError || attempt >= PART_ATTEMPTS) throw err;
    }
    await new Promise((r) => setTimeout(r, 1000 * attempt)); // rede instável: tenta outra vez
  }
}

// --- Retoma de uploads ----------------------------------------------------------------
// Guarda-se, por ficheiro, o id do upload em curso. Se a página recarregar ou a rede cair,
// um novo envio do MESMO ficheiro (mesma release, versão, nome, tamanho e data) continua
// a partir das partes que o storage já recebeu.

const RESUME_KEY = "loengo.pending-uploads.v1";

function fingerprint(releaseId: string, version: string, file: File): string {
  return [releaseId, version, file.name, file.size, file.lastModified].join("|");
}

function readResume(): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(RESUME_KEY) ?? "{}");
    return parsed && typeof parsed === "object" ? (parsed as Record<string, string>) : {};
  } catch {
    return {};
  }
}

function writeResume(fp: string, uploadId: string | null) {
  try {
    const map = readResume();
    if (uploadId) map[fp] = uploadId;
    else delete map[fp];
    localStorage.setItem(RESUME_KEY, JSON.stringify(map));
  } catch {
    /* sem storage: só não há retoma */
  }
}

interface Plan {
  uploadId: string;
  partSize: number;
  partCount: number;
  done: Set<number>;
  resumed: boolean;
}

async function resumeOrCreate(releaseId: string, file: File, version: string, params: UploadCreateIn): Promise<Plan> {
  const fp = fingerprint(releaseId, version, file);
  const previous = readResume()[fp];
  if (previous) {
    const { data } = await api.GET("/v1/dev/uploads/{upload_id}/parts", { params: { path: { upload_id: previous } } });
    if (data) {
      // Só conta partes com o tamanho esperado (a última pode ser mais pequena).
      const expected = (n: number) => Math.min(data.part_size, file.size - (n - 1) * data.part_size);
      const done = new Set(data.uploaded_parts.filter((p) => p.size === expected(p.part_number)).map((p) => p.part_number));
      return { uploadId: previous, partSize: data.part_size, partCount: data.part_count, done, resumed: true };
    }
    writeResume(fp, null); // já concluído, expirado ou inexistente
  }
  const created = await api.POST("/v1/dev/releases/{release_id}/uploads", {
    params: { path: { release_id: releaseId } },
    body: { ...params, version, size: file.size },
  });
  if (!created.data) throw new UploadError(detail(created.error) ?? "upload_create_failed");
  writeResume(fp, created.data.upload.id);
  return {
    uploadId: created.data.upload.id,
    partSize: created.data.part_size,
    partCount: created.data.part_count,
    done: new Set(),
    resumed: false,
  };
}

export async function uploadBuild(
  releaseId: string,
  file: File,
  version: string,
  params: UploadCreateIn,
  onProgress: (sent: number, total: number, resumed: boolean) => void,
  signal?: AbortSignal,
): Promise<UploadOut> {
  const plan = await resumeOrCreate(releaseId, file, version, params);
  const { uploadId, partSize, partCount, done: alreadyDone } = plan;
  const upload = { id: uploadId };

  let sent = 0;
  for (const n of alreadyDone) sent += Math.min(partSize, file.size - (n - 1) * partSize);
  onProgress(sent, file.size, plan.resumed);
  const missing = Array.from({ length: partCount }, (_, i) => i + 1).filter((n) => !alreadyDone.has(n));
  for (let i = 0; i < missing.length; i += URL_BATCH) {
    const numbers = missing.slice(i, i + URL_BATCH);
    // URLs pedidos por lote, mesmo antes de usar: expiram (ligações lentas → uploads longos).
    const { data } = await api.POST("/v1/dev/uploads/{upload_id}/parts", {
      params: { path: { upload_id: upload.id } },
      body: { part_numbers: numbers },
    });
    if (!data) throw new UploadError("part_urls_failed");

    let next = 0;
    await Promise.all(
      Array.from({ length: Math.min(CONCURRENCY, numbers.length) }, async () => {
        while (next < numbers.length) {
          const n = numbers[next++]!;
          const start = (n - 1) * partSize;
          const blob = file.slice(start, Math.min(start + partSize, file.size));
          await putPart(data.urls[String(n)]!, blob, signal);
          sent += blob.size;
          onProgress(sent, file.size, plan.resumed);
        }
      }),
    );
  }

  const done = await api.POST("/v1/dev/uploads/{upload_id}/complete", { params: { path: { upload_id: upload.id } } });
  if (!done.data) throw new UploadError(detail(done.error) ?? "upload_complete_failed");
  writeResume(fingerprint(releaseId, version, file), null);
  return done.data;
}

/** Espera que o worker termine (ready/rejected/failed). */
export async function waitForProcessing(uploadId: string, signal?: AbortSignal): Promise<UploadOut> {
  for (;;) {
    const { data } = await api.GET("/v1/dev/uploads/{upload_id}", { params: { path: { upload_id: uploadId } }, signal });
    if (data && !["uploaded", "processing", "pending_upload"].includes(data.status)) return data;
    await new Promise((r) => setTimeout(r, 2000));
  }
}

function detail(error: unknown): string | null {
  return error && typeof error === "object" && "detail" in error && typeof error.detail === "string" ? error.detail : null;
}
