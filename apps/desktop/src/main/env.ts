import path from "node:path";

import { app } from "electron";

import { parseTrustedKeys } from "./installer/manifest";
import { parseFeed } from "./updater/statement";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/**
 * Chaves públicas que assinam manifestos, embutidas no BUILD (MAIN_VITE_TRUSTED_MANIFEST_KEYS).
 * Sem nenhuma chave, o launcher recusa instalar jogos.
 */
export const TRUSTED_MANIFEST_KEYS = parseTrustedKeys(import.meta.env.MAIN_VITE_TRUSTED_MANIFEST_KEYS);

/** Atualizações do launcher: feed ("github:dono/repo" ou URL) e chaves das declarações assinadas. */
export const UPDATE_FEED = parseFeed(import.meta.env.MAIN_VITE_UPDATE_FEED);
export const UPDATE_KEYS = parseTrustedKeys(import.meta.env.MAIN_VITE_UPDATE_KEYS);

const unpackaged = () => !app.isPackaged;

/** URL do servidor Vite em `electron-vite dev`. Nunca é honrado numa app empacotada. */
export function devServerUrl(): string | undefined {
  return unpackaged() ? process.env["ELECTRON_RENDERER_URL"] : undefined;
}

/** Diretório de dados alternativo (só dev/testes E2E). Tem de ser aplicado antes do "ready". */
export function dataDirOverride(): string | undefined {
  return unpackaged() ? process.env["LOENGO_DATA_DIR"] : undefined;
}

/** Testes E2E: janelas escondidas e sem keychain do SO. Ignorado em apps empacotadas. */
export function isE2E(): boolean {
  return unpackaged() && process.env["LOENGO_E2E"] === "1";
}

export function currentOs(): "windows" | "linux" | "macos" | null {
  switch (process.platform) {
    case "win32":
      return "windows";
    case "linux":
      return "linux";
    case "darwin":
      return "macos";
    default:
      return null;
  }
}

export function currentArch(): "x86_64" | "aarch64" | null {
  return process.arch === "x64" ? "x86_64" : process.arch === "arm64" ? "aarch64" : null;
}

/**
 * Ícone das janelas (barra de tarefas, Alt+Tab) no Windows e no Linux. No macOS o ícone vem do
 * bundle (.icns) e não se passa à janela. Empacotado: copiado para resources/ (extraResources).
 */
export function windowIcon(): string | undefined {
  if (process.platform === "darwin") return undefined;
  return appIconPath();
}

/** O PNG do ícone (também usado na bandeja do sistema, em todos os SO). */
export function appIconPath(): string {
  return app.isPackaged ? path.join(process.resourcesPath, "icon.png") : path.join(app.getAppPath(), "build", "icon.png");
}
