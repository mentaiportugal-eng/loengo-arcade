/**
 * Contrato IPC entre o renderer (via preload) e o main process do Electron.
 *
 * Este módulo é importado pelo preload sandboxed, por isso NÃO pode ter
 * dependências de runtime (nada de zod aqui). A validação dos argumentos é
 * feita no main process.
 */

export const IPC_CHANNELS = {
  getAppInfo: "app:get-info",
  openExternal: "shell:open-external",
} as const;

export type IpcChannel = (typeof IPC_CHANNELS)[keyof typeof IPC_CHANNELS];

export interface AppInfo {
  appVersion: string;
  electronVersion: string;
  chromeVersion: string;
  platform: string;
  arch: string;
}

/** API exposta em `window.anhara` pelo preload. Cresce fase a fase (install/launch na Fase 2). */
export interface AnharaDesktopApi {
  getAppInfo(): Promise<AppInfo>;
  openExternal(url: string): Promise<void>;
}
