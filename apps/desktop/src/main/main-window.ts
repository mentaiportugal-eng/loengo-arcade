import path from "node:path";

import { BrowserWindow } from "electron";

import { devServerUrl, isE2E } from "./env";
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
    title: "AnharaArcade",
    webPreferences,
  });
  setNavigationPolicy(win.webContents, (url) => isTrustedRendererUrl(url, devServerUrl()));

  if (!isE2E()) win.once("ready-to-show", () => win.show());

  const devUrl = devServerUrl();
  void win.loadURL(devUrl ?? `${APP_ORIGIN}/index.html`);

  return win;
}
