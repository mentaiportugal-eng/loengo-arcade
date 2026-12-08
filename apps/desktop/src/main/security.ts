/**
 * Regras de segurança do launcher, como funções puras (testáveis sem Electron).
 * A ligação ao Electron está em hardening.ts / protocol.ts / ipc.ts.
 *
 * Princípio: o renderer é tratado como não confiável. Tudo o que chega por IPC
 * é validado aqui, e nada no renderer tem acesso a Node.
 */
import path from "node:path";

import type { WebPreferences } from "electron";

/** Origem do renderer empacotado, servido pelo protocolo custom app://. */
export const APP_SCHEME = "app";
export const APP_HOST = "bundle";
export const APP_ORIGIN = `${APP_SCHEME}://${APP_HOST}`;

export function secureWebPreferences(preload?: string): WebPreferences {
  return {
    contextIsolation: true,
    sandbox: true,
    nodeIntegration: false,
    nodeIntegrationInWorker: false,
    nodeIntegrationInSubFrames: false,
    webSecurity: true,
    allowRunningInsecureContent: false,
    experimentalFeatures: false,
    webviewTag: false,
    navigateOnDragDrop: false,
    spellcheck: false,
    ...(preload ? { preload } : {}),
  };
}

/** Falha cedo se alguém enfraquecer as preferências de uma janela. */
export function assertSecureWebPreferences(prefs: WebPreferences): void {
  const violations: string[] = [];
  if (prefs.contextIsolation !== true) violations.push("contextIsolation must be true");
  if (prefs.sandbox !== true) violations.push("sandbox must be true");
  if (prefs.nodeIntegration !== false) violations.push("nodeIntegration must be false");
  if (prefs.webSecurity === false) violations.push("webSecurity must not be disabled");
  if (prefs.allowRunningInsecureContent === true) violations.push("allowRunningInsecureContent");
  if (prefs.webviewTag === true) violations.push("webviewTag must be false");
  if (violations.length > 0) {
    throw new Error(`Insecure webPreferences: ${violations.join(", ")}`);
  }
}

/** Só https, sem credenciais embutidas. Usado em shell.openExternal. */
export function isAllowedExternalUrl(raw: string): boolean {
  if (raw.length > 2048) return false;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return false;
  }
  return url.protocol === "https:" && url.username === "" && url.password === "" && url.hostname !== "";
}

/**
 * O pedido IPC veio da nossa UI (frame principal, origem esperada)?
 * Em dev a UI vem do servidor Vite; em produção de app://bundle.
 */
export function isTrustedRendererUrl(raw: string, devServerUrl?: string): boolean {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return false;
  }
  if (url.origin === APP_ORIGIN || (url.protocol === `${APP_SCHEME}:` && url.host === APP_HOST)) {
    return true;
  }
  if (devServerUrl) {
    try {
      return url.origin === new URL(devServerUrl).origin;
    } catch {
      return false;
    }
  }
  return false;
}

/**
 * Converte o pathname de um pedido app://bundle/... num ficheiro dentro de rootDir.
 * Devolve null em qualquer tentativa de sair de rootDir.
 */
export function resolveBundlePath(rootDir: string, pathname: string): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (decoded.includes("\0")) return null;
  const relative = decoded.replace(/^\/+/, "") || "index.html";
  const root = path.resolve(rootDir);
  const resolved = path.resolve(root, relative);
  const rel = path.relative(root, resolved);
  if (rel === "" || rel.startsWith("..") || path.isAbsolute(rel)) return null;
  return resolved;
}

/** CSP da UI empacotada. connect-src limitado à API configurada. */
export function buildContentSecurityPolicy(apiUrl: string): string {
  const apiOrigin = new URL(apiUrl).origin;
  return [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    `img-src 'self' data: blob: https: ${apiOrigin}`, // capas e banners (API); blob: pré-visualização no portal
    "font-src 'self'",
    `connect-src 'self' ${apiOrigin}`,
    "object-src 'none'",
    "base-uri 'none'",
    "frame-src 'none'",
    "form-action 'none'",
  ].join("; ");
}
