/**
 * Upload de uma build diretamente do browser para o object storage (multipart S3):
 * a API só cria o upload e assina URLs; os bytes nunca passam pela API.
 */
import type { Schemas } from "@anhara/api-client";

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

export async function uploadBuild(
  releaseId: string,
  file: File,
  version: string,
  params: UploadCreateIn,
  onProgress: (sent: number, total: number) => void,
  signal?: AbortSignal,
): Promise<UploadOut> {
  const created = await api.POST("/v1/dev/releases/{release_id}/uploads", {
    params: { path: { release_id: releaseId } },
    body: { ...params, version, size: file.size },
  });
  if (!created.data) throw new UploadError(detail(created.error) ?? "upload_create_failed");
  const { upload, part_size: partSize, part_count: partCount } = created.data;

  let sent = 0;
  onProgress(0, file.size);
  for (let first = 1; first <= partCount; first += URL_BATCH) {
    const numbers = Array.from({ length: Math.min(URL_BATCH, partCount - first + 1) }, (_, i) => first + i);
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
          onProgress(sent, file.size);
        }
      }),
    );
  }

  const done = await api.POST("/v1/dev/uploads/{upload_id}/complete", { params: { path: { upload_id: upload.id } } });
  if (!done.data) throw new UploadError(detail(done.error) ?? "upload_complete_failed");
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
