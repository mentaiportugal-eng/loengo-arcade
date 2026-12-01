import { app, ipcMain, shell, type IpcMainInvokeEvent } from "electron";
import { z } from "zod";

import { IPC_CHANNELS, type AppInfo } from "@anhara/core/ipc";

import { devServerUrl } from "./env";
import { isAllowedExternalUrl, isTrustedRendererUrl } from "./security";

/** Só o frame principal da nossa UI pode invocar comandos. */
function assertTrustedSender(event: IpcMainInvokeEvent): void {
  const frame = event.senderFrame;
  if (!frame || frame.parent !== null || !isTrustedRendererUrl(frame.url, devServerUrl())) {
    throw new Error("IPC sender not allowed");
  }
}

const OpenExternalArgs = z.tuple([z.string().max(2048)]);

export function registerIpcHandlers(): void {
  ipcMain.handle(IPC_CHANNELS.getAppInfo, (event): AppInfo => {
    assertTrustedSender(event);
    return {
      appVersion: app.getVersion(),
      electronVersion: process.versions.electron,
      chromeVersion: process.versions.chrome,
      platform: process.platform,
      arch: process.arch,
    };
  });

  ipcMain.handle(IPC_CHANNELS.openExternal, async (event, ...args: unknown[]) => {
    assertTrustedSender(event);
    const [url] = OpenExternalArgs.parse(args);
    if (!isAllowedExternalUrl(url)) throw new Error("URL not allowed");
    await shell.openExternal(url);
  });
}
