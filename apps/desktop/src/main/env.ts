import { app } from "electron";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/** URL do servidor Vite em `electron-vite dev`. Nunca é honrado numa app empacotada. */
export function devServerUrl(): string | undefined {
  return !app.isPackaged ? process.env["ELECTRON_RENDERER_URL"] : undefined;
}
