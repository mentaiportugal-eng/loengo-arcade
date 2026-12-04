/**
 * Preload sandboxed: a ÚNICA ponte entre a UI e o main process.
 * Expõe funções específicas — nunca ipcRenderer, nunca canais arbitrários.
 */
import { contextBridge, ipcRenderer, type IpcRendererEvent } from "electron";

import { IPC_CHANNELS as C, type AnharaDesktopApi, type LauncherEvent } from "@anhara/core/ipc";

const invoke = (channel: string, ...args: unknown[]) => ipcRenderer.invoke(channel, ...args);

const api: AnharaDesktopApi = {
  getAppInfo: () => invoke(C.getAppInfo),
  openExternal: (url) => invoke(C.openExternal, url),

  auth: {
    restore: () => invoke(C.authRestore),
    login: (email, password) => invoke(C.authLogin, email, password),
    register: (email, password, displayName) => invoke(C.authRegister, email, password, displayName),
    logout: () => invoke(C.authLogout),
    getAccessToken: () => invoke(C.authAccessToken),
  },

  games: {
    installed: () => invoke(C.gamesInstalled),
    install: (slug) => invoke(C.gamesInstall, slug),
    uninstall: (gameId) => invoke(C.gamesUninstall, gameId),
    verify: (gameId) => invoke(C.gamesVerify, gameId),
    launch: (gameId) => invoke(C.gamesLaunch, gameId),
    stop: (gameId) => invoke(C.gamesStop, gameId),
    playWeb: (slug) => invoke(C.gamesPlayWeb, slug),
  },

  updater: {
    state: () => invoke(C.updaterState),
    check: () => invoke(C.updaterCheck),
    setChannel: (channel) => invoke(C.updaterSetChannel, channel),
    install: () => invoke(C.updaterInstall),
  },

  onEvent(listener) {
    // O evento IPC em bruto (com `sender`) nunca chega à UI; só o payload.
    const wrapped = (_event: IpcRendererEvent, payload: LauncherEvent) => listener(payload);
    ipcRenderer.on(C.event, wrapped);
    return () => ipcRenderer.removeListener(C.event, wrapped);
  },
};

contextBridge.exposeInMainWorld("anhara", api);
