import path from "node:path";

import type { LauncherEvent, WindowState } from "@loengo/core/ipc";
import { BrowserWindow } from "electron";

import { devServerUrl, isE2E, windowIcon } from "./env";
import { setNavigationPolicy } from "./hardening";
import { APP_ORIGIN, assertSecureWebPreferences, isTrustedRendererUrl, secureWebPreferences } from "./security";

export function createMainWindow(): BrowserWindow {
  const webPreferences = secureWebPreferences(path.join(__dirname, "../preload/index.js"));
  assertSecureWebPreferences(webPreferences);

  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 960,
    minHeight: 600,
    show: false,
    title: "Loengo",
    icon: windowIcon(),
    // Barra de título desenhada pela UI (Baga System). No macOS mantêm-se os semáforos nativos.
    ...(process.platform === "darwin"
      ? { titleBarStyle: "hiddenInset" as const, trafficLightPosition: { x: 14, y: 12 } }
      : { frame: false }),
    backgroundColor: "#131012",
    webPreferences,
  });
  setNavigationPolicy(win.webContents, (url) => isTrustedRendererUrl(url, devServerUrl()));

  if (!isE2E()) win.once("ready-to-show", () => win.show());

  const devUrl = devServerUrl();
  void win.loadURL(devUrl ?? `${APP_ORIGIN}/index.html`);

  return win;
}

export function windowState(win: BrowserWindow): WindowState {
  return { maximized: win.isMaximized(), fullscreen: win.isFullScreen() };
}

/** Avisa a UI quando a janela maximiza/restaura (para o ícone do botão e os cantos). */
export function forwardWindowState(win: BrowserWindow, emit: (event: LauncherEvent) => void): void {
  const send = () => {
    if (!win.isDestroyed()) emit({ type: "window-state", state: windowState(win) });
  };
  win.on("maximize", send);
  win.on("unmaximize", send);
  win.on("enter-full-screen", send);
  win.on("leave-full-screen", send);
}
