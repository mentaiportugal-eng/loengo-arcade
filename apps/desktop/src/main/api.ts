/** Chamadas à API a partir do main process (sem CORS; tokens nunca passam pelo renderer). */
import type { Schemas } from "@loengo/api-client";

import { API_URL } from "./env";

export type GameDetail = Schemas["GameDetail"];
export type TokenOut = Schemas["TokenOut"];
export type SignedManifestOut = Schemas["SignedManifestOut"];
export type DownloadUrlsOut = Schemas["DownloadUrlsOut"];
export type ReleaseTargetOut = Schemas["ReleaseTargetOut"];
export type PlayAccessOut = Schemas["PlayAccessOut"];

export class ApiError extends Error {
  override name = "ApiError";
  constructor(
    readonly status: number,
    readonly code: string | null,
  ) {
    super(code ?? `HTTP ${status}`);
  }
}

export async function apiRequest<T>(
  path: string,
  { method = "GET", body, token }: { method?: string; body?: unknown; token?: string | null } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(30_000),
  });
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : null;
    throw new ApiError(response.status, typeof detail === "string" ? detail : null);
  }
  return data as T;
}

/** Converte erros em códigos estáveis para o renderer. */
export function errorCode(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.code ?? (err.status === 422 ? "invalid_input" : `http_${err.status}`);
  if (err instanceof TypeError || (err instanceof DOMException && err.name === "TimeoutError")) return "network_error";
  if (err && typeof err === "object" && "code" in err && typeof (err as { code: unknown }).code === "string") {
    const code = (err as { code: string }).code;
    if (/^[a-z_]+$/.test(code)) return code;
  }
  return fallback;
}

export async function getGame(slug: string): Promise<GameDetail> {
  return apiRequest<GameDetail>(`/v1/games/${encodeURIComponent(slug)}`);
}
