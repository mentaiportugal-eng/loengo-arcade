import path from "node:path";

import { app, BrowserWindow } from "electron";

import { applyGlobalHardening } from "./hardening";
import { registerIpcHandlers } from "./ipc";
import { createMainWindow } from "./main-window";
import { registerAppProtocol, registerAppSchemePrivileges } from "./protocol";

// --- Antes de "ready" -------------------------------------------------------
app.enableSandbox(); // força sandbox em todos os renderers
registerAppSchemePrivileges();

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  let mainWindow: BrowserWindow | null = null;

  app.on("second-instance", () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  void app.whenReady().then(() => {
    registerAppProtocol(path.join(__dirname, "../renderer"));
    applyGlobalHardening();
    registerIpcHandlers();
    mainWindow = createMainWindow();
    mainWindow.on("closed", () => (mainWindow = null));

    app.on("activate", () => {
      if (BrowserWindow.getAllWindows().length === 0) mainWindow = createMainWindow();
    });
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
}
