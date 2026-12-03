/**
 * Estado de autenticação da web, fora do React para que o middleware da API o use.
 *
 * - Access token: só em memória (nunca localStorage → não é legível por XSS persistente).
 * - Refresh token: cookie httpOnly (Path=/v1/auth) gerido pelo browser.
 * - Refresh "single-flight": pedidos concorrentes partilham o mesmo refresh.
 */
import type { ApiClient, Schemas } from "@anhara/api-client";

export type User = Schemas["UserOut"];
type TokenOut = Schemas["TokenOut"];

const REFRESH_MARGIN_MS = 30_000;

let accessToken: string | null = null;
let expiresAt = 0;
let user: User | null = null;
let inflightRefresh: Promise<boolean> | null = null;
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getUser(): User | null {
  return user;
}

export function applyTokens(tokens: TokenOut): void {
  accessToken = tokens.access_token;
  expiresAt = Date.now() + tokens.expires_in * 1000;
  user = tokens.user;
  emit();
}

export function clearSession(): void {
  accessToken = null;
  expiresAt = 0;
  user = null;
  emit();
}

export function refresh(api: ApiClient): Promise<boolean> {
  inflightRefresh ??= api
    .POST("/v1/auth/refresh")
    .then(({ data }) => {
      if (data) {
        applyTokens(data);
        return true;
      }
      clearSession();
      return false;
    })
    .catch(() => false) // rede em baixo: mantém o estado atual
    .finally(() => {
      inflightRefresh = null;
    });
  return inflightRefresh;
}

/** Access token válido (renova se estiver a expirar). null se não houver sessão. */
export async function getValidAccessToken(api: ApiClient): Promise<string | null> {
  if (accessToken && expiresAt - Date.now() > REFRESH_MARGIN_MS) return accessToken;
  // Ao abrir/recarregar a página, a sessão ainda pode estar a ser restaurada (cookie):
  // espera por esse refresh em vez de enviar o pedido sem token.
  if (!user && inflightRefresh) await inflightRefresh;
  if (accessToken && expiresAt - Date.now() > REFRESH_MARGIN_MS) return accessToken;
  if (!user) return null;
  return (await refresh(api)) ? accessToken : null;
}
