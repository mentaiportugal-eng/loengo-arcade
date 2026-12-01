import type { AppInfo } from "./ipc";

/**
 * Abstração do ambiente onde a UI corre. Os componentes partilhados falam
 * apenas com esta interface; web e desktop fornecem implementações próprias.
 *
 * `desktop` só existe no launcher: a UI usa `adapter.desktop?.…` e, na web,
 * mostra a alternativa ("Disponível no cliente Desktop").
 */
export interface PlatformAdapter {
  kind: "web" | "desktop";
  openExternal(url: string): Promise<void>;
  desktop?: DesktopCapabilities;
}

export interface DesktopCapabilities {
  getAppInfo(): Promise<AppInfo>;
}
