import { createContext, use, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";

import { apiErrorCode } from "@loengo/api-client";

import { api, authApi } from "../api";
import { applyTokens, clearSession, getUser, refresh, subscribe, type User } from "./session";

interface AuthContextValue {
  user: User | null;
  /** false até se saber se existe sessão (refresh inicial via cookie). */
  ready: boolean;
  login(email: string, password: string): Promise<string | null>;
  register(email: string, password: string, displayName: string): Promise<string | null>;
  /** ID token devolvido pelo botão da Google. */
  loginWithGoogle(credential: string): Promise<string | null>;
  logout(): Promise<void>;
  /** Muda a palavra-passe (ou define uma, em contas só com Google). Termina as outras sessões. */
  changePassword(current: string | null, next: string): Promise<string | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const ERROR_MESSAGES: Record<string, string> = {
  invalid_credentials: "Email ou palavra-passe incorretos.",
  email_taken: "Já existe uma conta com este email.",
  invalid_google_token: "O login com Google falhou. Tenta novamente.",
  google_email_unverified: "O email desta conta Google não está verificado.",
  google_account_mismatch: "Este email já está ligado a outra conta Google.",
  account_conflict: "Não foi possível concluir o pedido. Tenta novamente.",
  google_login_disabled: "O login com Google não está disponível.",
  wrong_password: "A palavra-passe atual está errada.",
  rate_limited: "Demasiadas tentativas. Aguarda um pouco e tenta novamente.",
};

function describeError(error: unknown): string {
  const code = apiErrorCode(error);
  if (code && ERROR_MESSAGES[code]) return ERROR_MESSAGES[code];
  if (code === null && error && typeof error === "object" && "detail" in error) {
    return "Dados inválidos. Verifica os campos (a palavra-passe precisa de pelo menos 10 caracteres).";
  }
  return "Não foi possível concluir o pedido. Tenta novamente.";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const user = useSyncExternalStore(subscribe, getUser);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Restaura a sessão a partir do cookie httpOnly, se existir.
    void refresh(authApi).finally(() => setReady(true));
  }, []);

  const value: AuthContextValue = {
    user,
    ready,
    async login(email, password) {
      const { data, error } = await authApi.POST("/v1/auth/login", {
        body: { email, password, client: "web" },
      });
      if (!data) return describeError(error);
      applyTokens(data);
      return null;
    },
    async register(email, password, displayName) {
      const { data, error } = await authApi.POST("/v1/auth/register", {
        body: { email, password, display_name: displayName, client: "web" },
      });
      if (!data) return describeError(error);
      applyTokens(data);
      return null;
    },
    async loginWithGoogle(credential) {
      const { data, error } = await authApi.POST("/v1/auth/google", {
        body: { credential, client: "web" },
      });
      if (!data) return describeError(error);
      applyTokens(data);
      return null;
    },
    async changePassword(current, next) {
      const { data, error } = await api.POST("/v1/auth/password", {
        body: { current_password: current, new_password: next, client: "web" },
      });
      if (!data) return describeError(error);
      applyTokens(data);
      return null;
    },
    async logout() {
      await authApi.POST("/v1/auth/logout").catch(() => undefined);
      clearSession();
    },
  };

  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth(): AuthContextValue {
  const ctx = use(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
