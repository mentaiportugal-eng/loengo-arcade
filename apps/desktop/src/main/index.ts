import { hostname } from "node:os";
import path from "node:path";

import { IPC_CHANNELS, type LauncherEvent } from "@loengo/core/ipc";
import { app, BrowserWindow } from "electron";

import { AuthService } from "./auth/auth-service";
import { createOsAuthenticator } from "./auth/os-auth";
import { SavedLoginService } from "./auth/saved-login";
import { TokenStore } from "./auth/token-store";
import { dataDirOverride, isE2E, TRUSTED_MANIFEST_KEYS, UPDATE_FEED, UPDATE_KEYS } from "./env";
import { applyGlobalHardening } from "./hardening";
import { InstallManager } from "./installer/install-manager";
import workerPath from "./installer/worker?modulePath";
import { registerIpcHandlers } from "./ipc";
import { initObservability } from "./observability";
import { InstallsStore } from "./library/installs-store";
import { createMainWindow, forwardWindowState } from "./main-window";
import { registerAppProtocol, registerAppSchemePrivileges } from "./protocol";
import { GameRunner } from "./runner/game-runner";
import { LaunchService } from "./runner/launch-service";
import { SettingsStore } from "./settings";
import { createTray, destroyTray, hideOnClose, showWindow } from "./tray";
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

  // Abrir o Loengo outra vez (atalho, dock) mostra a janela, mesmo se estiver na bandeja.
  app.on("second-instance", () => showWindow(mainWindow));

  // Linux (GNOME/Wayland): a dock liga a janela ao atalho pelo app_id. Em desenvolvimento usa-se
  // outro nome, para não se confundir com o Loengo instalado (ver scripts/dev-desktop-entry.sh).
  if (process.platform === "linux" && !app.isPackaged) app.setDesktopName("loengo-dev.desktop");

  void app.whenReady().then(async () => {
    const dataDir = app.getPath("userData");
    const emit = (event: LauncherEvent) => {
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send(IPC_CHANNELS.event, event);
    };

    const store = new InstallsStore(path.join(dataDir, "installs.json"));
    await store.load();
    const auth = new AuthService(
      new TokenStore(path.join(dataDir, "session.bin"), !isE2E()),
      `Loengo @ ${hostname()}`.slice(0, 120),
    );
    const settings = new SettingsStore(path.join(dataDir, "settings.json"));
    await settings.load();
    const savedLogin = new SavedLoginService({
      auth,
      settings,
      secrets: new TokenStore(path.join(dataDir, "saved-login.bin"), !isE2E()),
      osAuth: createOsAuthenticator(),
    });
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

    const updater = new LauncherUpdater({
      feed: UPDATE_FEED,
      keys: UPDATE_KEYS,
      settings,
      emit: (state) => emit({ type: "updater", state }),
    });

    registerAppProtocol(path.join(__dirname, "../renderer"));
    applyGlobalHardening();
    registerIpcHandlers({ auth, savedLogin, installs, store, runner, launcher, updater });
    const openMainWindow = () => {
      const win = createMainWindow();
      forwardWindowState(win, emit);
      win.on("closed", () => {
        if (mainWindow === win) mainWindow = null;
      });
      if (!isE2E()) hideOnClose(win);
      return win;
    };
    mainWindow = openMainWindow();
    if (!isE2E()) {
      createTray(
        () => mainWindow,
        () => (mainWindow = openMainWindow()),
      );
    }

    app.on("activate", () => {
      if (mainWindow && !mainWindow.isDestroyed()) showWindow(mainWindow);
      else mainWindow = openMainWindow();
    });
    // Os jogos continuam a correr se o launcher fechar (como noutros launchers);
    // as sessões sem heartbeat são fechadas pela API por timeout.
    app.on("before-quit", () => {
      destroyTray();
      installs.dispose();
      updater.dispose();
    });
    updater.start();
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
}
