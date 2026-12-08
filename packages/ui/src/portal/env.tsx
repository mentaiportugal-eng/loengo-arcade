/**
 * Portal de criadores e área de admin, partilhados entre a web e o launcher. Cada app fornece:
 * - o cliente da API (configurado uma vez, ao arrancar: setPortalClient);
 * - a conta, a navegação, o ecrã "entra para continuar" e o título da página (PortalProvider).
 * Os links usam AppLink (LinkProvider de cada app).
 */
import { createContext, useContext, type ComponentType, type ReactNode } from "react";

import type { ApiClient } from "@loengo/api-client";

let current: ApiClient | null = null;

/** Cada app chama isto ao arrancar, com o seu cliente (cookie na web, Bearer no launcher). */
export function setPortalClient(client: ApiClient): void {
  current = client;
}

/** O cliente da API da app (as páginas do portal importam-no como `api`). */
export const api = new Proxy({} as ApiClient, {
  get(_target, prop) {
    if (!current) throw new Error("setPortalClient em falta");
    const value: unknown = Reflect.get(current, prop);
    return typeof value === "function" ? (value as (...args: unknown[]) => unknown).bind(current) : value;
  },
});

export interface PortalUser {
  id: string;
  display_name: string;
  role: string;
}

/** Estado passado ao navegar (ex.: aviso de imagens não aceites ao criar um jogo). */
export interface PortalNavState {
  notice?: string;
}

export interface PortalEnv {
  user: PortalUser | null;
  /** A sessão já foi verificada (antes disso, não se sabe se há conta). */
  ready: boolean;
  pathname: string;
  navigate(to: string, state?: PortalNavState): void;
  navState: PortalNavState | null;
  /** Ecrã para quem não tem sessão (na web abre o modal de entrar). */
  LoginRequired: ComponentType<{ message?: string }>;
  /** Título da página (na web, também noindex). Hook: chamado no topo de cada página. */
  usePageTitle(title: string): void;
  /** Documentação para estúdios (rota na web, site no launcher). */
  docsHref: string;
}

const PortalContext = createContext<PortalEnv | null>(null);

export function PortalProvider({ env, children }: { env: PortalEnv; children: ReactNode }) {
  return <PortalContext.Provider value={env}>{children}</PortalContext.Provider>;
}

export function usePortal(): PortalEnv {
  const env = useContext(PortalContext);
  if (!env) throw new Error("PortalProvider em falta");
  return env;
}
