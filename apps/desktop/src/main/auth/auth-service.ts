/**
 * Sessão do launcher. O main process é o ÚNICO dono do refresh token:
 * - guardado cifrado pelo SO (TokenStore);
 * - rodado a cada refresh (a API revoga o anterior);
 * - nunca enviado ao renderer, que só recebe access tokens de 15 min.
 */
import type { AuthUser, Result } from "@loengo/core";

import { ApiError, apiRequest, errorCode, type TokenOut } from "../api";
import { browserLogin, type BrowserLoginDeps } from "./browser-login";
import type { TokenStore } from "./token-store";

const REFRESH_MARGIN_MS = 30_000;

export class AuthService {
  private refreshToken: string | null = null;
  private access: { token: string; expiresAt: number } | null = null;
  private user: AuthUser | null = null;
  private inflight: Promise<boolean> | null = null;

  constructor(
    private readonly store: TokenStore,
    private readonly deviceName: string,
  ) {}

  currentUser(): AuthUser | null {
    return this.user;
  }

  async restore(): Promise<AuthUser | null> {
    if (this.user) return this.user;
    this.refreshToken = await this.store.load();
    if (!this.refreshToken) return null;
    return (await this.refresh()) ? this.user : null;
  }

  login(email: string, password: string): Promise<Result<AuthUser>> {
    return this.authenticate("/v1/auth/login", { email, password });
  }

  register(email: string, password: string, displayName: string): Promise<Result<AuthUser>> {
    return this.authenticate("/v1/auth/register", { email, password, display_name: displayName });
  }

  /** Entrar pelo browser do sistema (email ou Google, como na web). Ver browser-login.ts. */
  async loginWithBrowser(deps: Omit<BrowserLoginDeps, "exchange">): Promise<Result<AuthUser>> {
    try {
      await browserLogin({
        ...deps,
        exchange: async (code, verifier) => {
          const tokens = await apiRequest<TokenOut>("/v1/auth/launcher/token", {
            method: "POST",
            body: { code, code_verifier: verifier, device_name: this.deviceName },
          });
          await this.apply(tokens);
        },
      });
      return { ok: true, value: this.user! };
    } catch (err) {
      return { ok: false, error: errorCode(err, "auth_failed") };
    }
  }

  async logout(): Promise<void> {
    const token = this.refreshToken;
    await this.clear();
    if (token) {
      await apiRequest("/v1/auth/logout", { method: "POST", body: { refresh_token: token } }).catch(() => undefined);
    }
  }

  async getAccessToken(): Promise<string | null> {
    if (this.access && this.access.expiresAt - Date.now() > REFRESH_MARGIN_MS) return this.access.token;
    if (!this.refreshToken) return null;
    return (await this.refresh()) ? (this.access?.token ?? null) : null;
  }

  private async authenticate(path: string, fields: Record<string, string>): Promise<Result<AuthUser>> {
    try {
      const tokens = await apiRequest<TokenOut>(path, {
        method: "POST",
        body: { ...fields, client: "desktop", device_name: this.deviceName },
      });
      await this.apply(tokens);
      return { ok: true, value: this.user! };
    } catch (err) {
      return { ok: false, error: errorCode(err, "auth_failed") };
    }
  }

  /** Single-flight: pedidos concorrentes partilham o mesmo refresh (evita "reuse" falso). */
  private refresh(): Promise<boolean> {
    this.inflight ??= (async () => {
      try {
        const tokens = await apiRequest<TokenOut>("/v1/auth/refresh", {
          method: "POST",
          body: { refresh_token: this.refreshToken },
        });
        await this.apply(tokens);
        return true;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) await this.clear();
        return false; // erro de rede: mantém o token para tentar mais tarde
      } finally {
        this.inflight = null;
      }
    })();
    return this.inflight;
  }

  private async apply(tokens: TokenOut): Promise<void> {
    if (!tokens.refresh_token) throw new Error("API did not return a desktop refresh token");
    this.refreshToken = tokens.refresh_token;
    this.access = { token: tokens.access_token, expiresAt: Date.now() + tokens.expires_in * 1000 };
    this.user = {
      id: tokens.user.id,
      email: tokens.user.email,
      display_name: tokens.user.display_name,
      role: tokens.user.role,
    };
    await this.store.save(this.refreshToken);
  }

  private async clear(): Promise<void> {
    this.refreshToken = null;
    this.access = null;
    this.user = null;
    await this.store.save(null);
  }
}
