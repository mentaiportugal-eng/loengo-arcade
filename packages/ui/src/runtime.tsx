/**
 * Abstração de ambiente: o mesmo React corre no browser ("web") e no launcher Electron
 * ("desktop"). Os componentes pedem ações ao runtime; cada app fornece a implementação:
 *
 * - web:     jogos Web abrem na página /play (iframe sandbox); Desktop → convite para o launcher;
 * - desktop: jogos Web abrem numa janela isolada; Desktop instala/lança pelo processo main (IPC).
 *
 * O renderer nunca recebe caminhos, URLs de download nem tokens: só chama ações por slug/id.
 */
import { createContext, useContext, type ReactNode } from "react";

export type RuntimeKind = "web" | "desktop";

export interface InstalledGame {
  gameId: string;
  version: string;
  channel: "stable" | "beta";
  /** O instalador verifica o SHA-256 de todos os ficheiros contra o manifesto assinado. */
  verified: boolean;
}

export interface InstallProgress {
  phase: "preparing" | "downloading" | "finalizing";
  bytesDone: number;
  bytesTotal: number;
}

export interface LoengoRuntime {
  kind: RuntimeKind;
  /** Jogos instalados pelo launcher (vazio na web). */
  installed: ReadonlyMap<string, InstalledGame>;
  /** Downloads em curso, por slug (vazio na web). */
  progress: Readonly<Record<string, InstallProgress>>;
  /** Jogos em execução, por gameId (vazio na web). */
  running: ReadonlySet<string>;
  /** Abrir um jogo Web: rota /play na web, janela isolada no launcher. */
  playWeb(slug: string): void | Promise<void>;
  /** Só desktop. */
  install?(slug: string): void | Promise<void>;
  launch?(gameId: string): void | Promise<void>;
  /** Só desktop: termina o jogo (a árvore de processos inteira). */
  stop?(gameId: string): void | Promise<void>;
  /** Só web: rota da página de download do launcher (ex.: "/download"). */
  launcherDownloadUrl?: string | null;
}

const RuntimeContext = createContext<LoengoRuntime | null>(null);

export function RuntimeProvider({ runtime, children }: { runtime: LoengoRuntime; children: ReactNode }) {
  return <RuntimeContext.Provider value={runtime}>{children}</RuntimeContext.Provider>;
}

export function useRuntime(): LoengoRuntime {
  const runtime = useContext(RuntimeContext);
  if (!runtime) throw new Error("RuntimeProvider em falta");
  return runtime;
}

export const EMPTY_INSTALLED: ReadonlyMap<string, InstalledGame> = new Map();
export const EMPTY_RUNNING: ReadonlySet<string> = new Set();

/**
 * Navegação interna: a web usa react-router; o launcher troca de vista. Os componentes só
 * conhecem caminhos ("/games/<slug>", "/library", ...).
 */
export type LinkRenderer = (props: { to: string; className?: string; children: ReactNode }) => ReactNode;

const LinkContext = createContext<LinkRenderer>(({ to, className, children }) => (
  <a href={to} className={className}>
    {children}
  </a>
));

export const LinkProvider = LinkContext.Provider;

export function AppLink({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  const render = useContext(LinkContext);
  return <>{render({ to, className, children })}</>;
}
