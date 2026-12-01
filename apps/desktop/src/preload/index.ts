/**
 * Preload sandboxed: a ÚNICA ponte entre a UI e o main process.
 * Expõe funções específicas — nunca ipcRenderer, nunca canais arbitrários.
 */
import { contextBridge, ipcRenderer } from "electron";

import { IPC_CHANNELS, type AnharaDesktopApi } from "@anhara/core/ipc";

const api: AnharaDesktopApi = {
  getAppInfo: () => ipcRenderer.invoke(IPC_CHANNELS.getAppInfo),
  openExternal: (url) => ipcRenderer.invoke(IPC_CHANNELS.openExternal, url),
};

contextBridge.exposeInMainWorld("anhara", api);
