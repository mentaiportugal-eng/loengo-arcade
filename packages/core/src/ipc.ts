/**
 * Contrato IPC entre o renderer (via preload) e o main process do Electron.
 *
 * Este módulo é importado pelo preload sandboxed, por isso NÃO pode ter
 * dependências de runtime (nada de zod aqui). A validação dos argumentos é
 * feita no main process.
 *
 * Regra: o refresh token NUNCA atravessa esta fronteira. O renderer só recebe
 * access tokens de curta duração para chamar a API.
 */

export const IPC_CHANNELS = {
  getAppInfo: "app:get-info",
  openExternal: "shell:open-external",

  authRestore: "auth:restore",
  authLogin: "auth:login",
  authRegister: "auth:register",
  authLogout: "auth:logout",
  authAccessToken: "auth:access-token",

  gamesInstalled: "games:installed",
  gamesInstall: "games:install",
  gamesUninstall: "games:uninstall",
  gamesVerify: "games:verify",
  gamesLaunch: "games:launch",
  gamesStop: "games:stop",
  gamesPlayWeb: "games:play-web",

  /** main → renderer */
  event: "launcher:event",
} as const;

export type IpcChannel = (typeof IPC_CHANNELS)[keyof typeof IPC_CHANNELS];

export interface AppInfo {
  appVersion: string;
  electronVersion: string;
  chromeVersion: string;
  platform: string;
  arch: string;
  /** SO no vocabulário da plataforma (windows/linux/macos) ou null se não suportado. */
  os: "windows" | "linux" | "macos" | null;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  role: string;
}

/** Erros são códigos estáveis (ex.: "not_installed", "signature_invalid"), não mensagens. */
export type Outcome = { ok: true } | { ok: false; error: string };
export type Result<T> = { ok: true; value: T } | { ok: false; error: string };

export interface InstalledGame {
  gameId: string;
  slug: string;
  title: string;
  releaseId: string;
  buildId: string;
  version: string;
  os: string;
  sizeBytes: number;
  installedAt: string;
  running: boolean;
}

export interface VerifyReport {
  checked: number;
  corrupted: string[];
  repaired: boolean;
}

export type GameRunState = "starting" | "running" | "exited" | "crashed" | "stopped";

export type LauncherEvent =
  | {
      type: "install-progress";
      gameId: string;
      slug: string;
      phase: "preparing" | "downloading" | "finalizing";
      bytesDone: number;
      bytesTotal: number;
    }
  | { type: "install-finished"; gameId: string; slug: string; ok: boolean; error?: string }
  | { type: "game-state"; gameId: string; state: GameRunState; exitCode?: number | null }
  | { type: "installs-changed" };

/** API exposta em `window.anhara` pelo preload. */
export interface AnharaDesktopApi {
  getAppInfo(): Promise<AppInfo>;
  openExternal(url: string): Promise<void>;

  auth: {
    /** Restaura a sessão a partir do refresh token guardado no keychain do SO. */
    restore(): Promise<AuthUser | null>;
    login(email: string, password: string): Promise<Result<AuthUser>>;
    register(email: string, password: string, displayName: string): Promise<Result<AuthUser>>;
    logout(): Promise<void>;
    /** Access token válido (renovado se necessário) ou null. */
    getAccessToken(): Promise<string | null>;
  };

  games: {
    installed(): Promise<InstalledGame[]>;
    install(slug: string): Promise<Outcome>;
    uninstall(gameId: string): Promise<Outcome>;
    verify(gameId: string): Promise<Result<VerifyReport>>;
    launch(gameId: string): Promise<Outcome>;
    stop(gameId: string): Promise<Outcome>;
    /** Abre um jogo Web numa janela isolada do launcher. */
    playWeb(slug: string): Promise<Outcome>;
  };

  onEvent(listener: (event: LauncherEvent) => void): () => void;
}
