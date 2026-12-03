import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";

/**
 * Cliente tipado da API AnharaArcade.
 * Os tipos em ./schema.d.ts são GERADOS (pnpm gen:api na raiz). Não editar à mão.
 *
 * `credentials: "include"` é necessário para o cookie httpOnly do refresh token (web).
 * O cookie tem Path=/v1/auth, por isso só viaja nos pedidos de autenticação.
 */
export function createApiClient(baseUrl: string, options: { credentials?: "include" | "omit" | "same-origin" } = {}) {
  return createClient<paths>({ baseUrl, credentials: options.credentials ?? "include" });
}

export type ApiClient = ReturnType<typeof createApiClient>;
export type Schemas = components["schemas"];
export type { components, Middleware, paths };

/** Extrai o código de erro da API ({"detail": "email_taken"}) quando existe. */
export function apiErrorCode(error: unknown): string | null {
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return null;
}
