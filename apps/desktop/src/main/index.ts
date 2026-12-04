import { hostname } from "node:os";
import path from "node:path";

import { IPC_CHANNELS, type LauncherEvent } from "@anhara/core/ipc";
import { app, BrowserWindow } from "electron";

import { AuthService } from "./auth/auth-service";
import { TokenStore } from "./auth/token-store";
import { dataDirOverride, isE2E, TRUSTED_MANIFEST_KEYS, UPDATE_FEED, UPDATE_KEYS } from "./env";
import { applyGlobalHardening } from "./hardening";
import { InstallManager } from "./installer/install-manager";
import workerPath from "./installer/worker?modulePath";
import { registerIpcHandlers } from "./ipc";
import { initObservability } from "./observability";
import { InstallsStore } from "./library/installs-store";
import { createMainWindow } from "./main-window";
import { registerAppProtocol, registerAppSchemePrivileges } from "./protocol";
import { GameRunner } from "./runner/game-runner";
import { LaunchService } from "./runner/launch-service";
import { SettingsStore } from "./settings";
import { LauncherUpdater } from "./updater/launcher-updater";

// --- Antes de "ready" -------------------------------------------------------
initObservability();
const override = dataDirOverride();
if (override) app.setPath("userData", override); // antes do lock: instâncias de teste isoladas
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

  void app.whenReady().then(async () => {
    const dataDir = app.getPath("userData");
    const emit = (event: LauncherEvent) => {
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send(IPC_CHANNELS.event, event);
    };

    const store = new InstallsStore(path.join(dataDir, "installs.json"));
    await store.load();
    const auth = new AuthService(
      new TokenStore(path.join(dataDir, "session.bin"), !isE2E()),
      `AnharaArcade @ ${hostname()}`.slice(0, 120),
    );
    const runner = new GameRunner();
    const installs = new InstallManager({
      store,
      auth,
      gamesRoot: path.join(dataDir, "games"),
      workerPath,
      trustedKeys: TRUSTED_MANIFEST_KEYS,
      appVersion: app.getVersion(),
      isRunning: (id) => runner.isRunning(id),
    });
    installs.on("event", emit);
    const launcher = new LaunchService({
      runner,
      installs,
      auth,
      logsRoot: path.join(dataDir, "logs"),
      appVersion: app.getVersion(),
      emit,
    });

    const settings = new SettingsStore(path.join(dataDir, "settings.json"));
    await settings.load();
    const updater = new LauncherUpdater({
      feed: UPDATE_FEED,
      keys: UPDATE_KEYS,
      settings,
      emit: (state) => emit({ type: "updater", state }),
    });

    registerAppProtocol(path.join(__dirname, "../renderer"));
    applyGlobalHardening();
    registerIpcHandlers({ auth, installs, store, runner, launcher, updater });
    mainWindow = createMainWindow();
    mainWindow.on("closed", () => (mainWindow = null));

    app.on("activate", () => {
      if (BrowserWindow.getAllWindows().length === 0) mainWindow = createMainWindow();
    });
    // Os jogos continuam a correr se o launcher fechar (como noutros launchers);
    // as sessões sem heartbeat são fechadas pela API por timeout.
    app.on("before-quit", () => {
      installs.dispose();
      updater.dispose();
    });
    updater.start();
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
}
