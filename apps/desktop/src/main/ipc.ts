import { app, ipcMain, shell, type IpcMainInvokeEvent } from "electron";
import { z } from "zod";

import { IPC_CHANNELS, type AppInfo, type InstalledGame } from "@anhara/core/ipc";

import type { AuthService } from "./auth/auth-service";
import { API_URL, currentOs, devServerUrl } from "./env";
import { openWebGame } from "./game-window";
import type { InstallManager } from "./installer/install-manager";
import type { InstallsStore } from "./library/installs-store";
import type { GameRunner } from "./runner/game-runner";
import type { LaunchService } from "./runner/launch-service";
import type { LauncherUpdater } from "./updater/launcher-updater";
import { isAllowedExternalUrl, isTrustedRendererUrl } from "./security";

/** Só o frame principal da nossa UI pode invocar comandos. */
function assertTrustedSender(event: IpcMainInvokeEvent): void {
  const frame = event.senderFrame;
  if (!frame || frame.parent !== null || !isTrustedRendererUrl(frame.url, devServerUrl())) {
    throw new Error("IPC sender not allowed");
  }
}

const Slug = z.string().regex(/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/);
const GameId = z.uuid();
const Email = z.string().min(3).max(320);
const Password = z.string().min(1).max(128);
const DisplayName = z.string().min(1).max(64);

/** Links externos: https, ou o redirect de lojas da própria API (/r/{id}, http em dev). */
function isAllowedOpenTarget(raw: string): boolean {
  if (isAllowedExternalUrl(raw)) return true;
  try {
    const url = new URL(raw);
    return url.origin === new URL(API_URL).origin && /^\/r\/[0-9a-f-]{36}$/.test(url.pathname) && !url.search;
  } catch {
    return false;
  }
}

/** Regista um handler que valida o remetente e os argumentos antes de executar. */
function handle<A extends z.ZodTuple>(channel: string, schema: A, fn: (...args: z.infer<A>) => unknown): void {
  ipcMain.handle(channel, (event, ...raw: unknown[]) => {
    assertTrustedSender(event);
    const parsed = schema.safeParse(raw);
    if (!parsed.success) throw new Error("invalid IPC arguments");
    return fn(...(parsed.data as z.infer<A>));
  });
}

export function registerIpcHandlers(deps: {
  auth: AuthService;
  installs: InstallManager;
  store: InstallsStore;
  runner: GameRunner;
  launcher: LaunchService;
  updater: LauncherUpdater;
}): void {
  const { auth, installs, store, runner, launcher, updater } = deps;

  handle(IPC_CHANNELS.getAppInfo, z.tuple([]), (): AppInfo => ({
    appVersion: app.getVersion(),
    electronVersion: process.versions.electron,
    chromeVersion: process.versions.chrome,
    platform: process.platform,
    arch: process.arch,
    os: currentOs(),
  }));

  handle(IPC_CHANNELS.openExternal, z.tuple([z.string().max(2048)]), async (url) => {
    if (!isAllowedOpenTarget(url)) throw new Error("URL not allowed");
    await shell.openExternal(url);
  });

  handle(IPC_CHANNELS.authRestore, z.tuple([]), () => auth.restore());
  handle(IPC_CHANNELS.authLogin, z.tuple([Email, Password]), (email, password) => auth.login(email, password));
  handle(IPC_CHANNELS.authRegister, z.tuple([Email, Password, DisplayName]), (email, password, name) =>
    auth.register(email, password, name),
  );
  handle(IPC_CHANNELS.authLogout, z.tuple([]), async () => {
    runner.stopAll();
    await auth.logout();
  });
  handle(IPC_CHANNELS.authAccessToken, z.tuple([]), () => auth.getAccessToken());

  handle(IPC_CHANNELS.gamesInstalled, z.tuple([]), (): InstalledGame[] =>
    store.all().map((r) => ({
      gameId: r.gameId,
      slug: r.slug,
      title: r.title,
      releaseId: r.releaseId,
      buildId: r.buildId,
      version: r.version,
      os: r.os,
      sizeBytes: r.sizeBytes,
      installedAt: r.installedAt,
      channel: r.channel ?? "stable",
      running: runner.isRunning(r.gameId),
    })),
  );
  handle(IPC_CHANNELS.gamesInstall, z.tuple([Slug]), (slug) => installs.install(slug));
  handle(IPC_CHANNELS.gamesUninstall, z.tuple([GameId]), (id) => installs.uninstall(id));
  handle(IPC_CHANNELS.gamesVerify, z.tuple([GameId]), (id) => installs.verify(id));
  handle(IPC_CHANNELS.gamesLaunch, z.tuple([GameId]), (id) => launcher.launch(id));
  handle(IPC_CHANNELS.gamesStop, z.tuple([GameId]), (id) => launcher.stop(id));
  handle(IPC_CHANNELS.gamesPlayWeb, z.tuple([Slug]), (slug) => openWebGame(slug, auth));

  handle(IPC_CHANNELS.updaterState, z.tuple([]), () => updater.getState());
  handle(IPC_CHANNELS.updaterCheck, z.tuple([]), async () => {
    await updater.check();
    return updater.getState();
  });
  handle(IPC_CHANNELS.updaterSetChannel, z.tuple([z.enum(["stable", "beta"])]), (channel) => updater.setChannel(channel));
  handle(IPC_CHANNELS.updaterInstall, z.tuple([]), () => updater.install());
}
