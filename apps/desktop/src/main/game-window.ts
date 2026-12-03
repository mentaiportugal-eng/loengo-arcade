/**
 * Jogos Web dentro do launcher, numa janela própria e isolada:
 * - sem preload → zero acesso a IPC/Node;
 * - sandbox + contextIsolation (secureWebPreferences);
 * - sessão/partição própria por jogo (cookies e storage separados da UI e de outros jogos);
 * - permissões: só fullscreen e pointer lock;
 * - navegação limitada à origem do jogo; novas janelas bloqueadas (hardening global).
 */
import { app, BrowserWindow, session } from "electron";

import type { Outcome } from "@anhara/core";

import { errorCode, getGame } from "./api";
import type { AuthService } from "./auth/auth-service";
import { isE2E } from "./env";
import { sameOrigin, setNavigationPolicy } from "./hardening";
import { assertSecureWebPreferences, secureWebPreferences } from "./security";
import { trackSession } from "./sessions";

const ALLOWED_PERMISSIONS = new Set(["fullscreen", "pointerLock"]);
const windows = new Map<string, BrowserWindow>();
const configuredPartitions = new Set<string>();

function gameSession(slug: string) {
  const partition = `persist:game-${slug}`;
  const ses = session.fromPartition(partition);
  if (!configuredPartitions.has(partition)) {
    ses.setPermissionRequestHandler((_wc, permission, callback) => callback(ALLOWED_PERMISSIONS.has(permission)));
    ses.setPermissionCheckHandler((_wc, permission) => ALLOWED_PERMISSIONS.has(permission));
    configuredPartitions.add(partition);
  }
  return partition;
}

export async function openWebGame(slug: string, auth: AuthService): Promise<Outcome> {
  const existing = windows.get(slug);
  if (existing && !existing.isDestroyed()) {
    existing.focus();
    return { ok: true };
  }

  try {
    // O URL vem SEMPRE da API (nunca do renderer).
    const game = await getGame(slug);
    const release = game.releases.find((r) => r.platform === "web");
    if (!release || release.platform !== "web" || !release.play_url) return { ok: false, error: "not_playable" };
    const url = new URL(release.play_url);
    if (url.protocol !== "https:" && url.protocol !== "http:") return { ok: false, error: "not_playable" };

    const webPreferences = { ...secureWebPreferences(), partition: gameSession(slug) };
    assertSecureWebPreferences(webPreferences);
    const win = new BrowserWindow({
      width: 1280,
      height: 800,
      title: game.title,
      show: !isE2E(),
      autoHideMenuBar: true,
      webPreferences,
    });
    win.setMenu(null);
    setNavigationPolicy(win.webContents, (target) => sameOrigin(target, url.origin));
    windows.set(slug, win);

    const tracked = await trackSession(auth, release.id, "desktop_webview", app.getVersion());
    win.on("closed", () => {
      windows.delete(slug);
      tracked.end("quit");
    });
    await win.loadURL(url.href);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: errorCode(err, "open_failed") };
  }
}

/** Para testes/diagnóstico: janelas de jogo abertas. */
export function openGameWindows(): ReadonlyMap<string, BrowserWindow> {
  return windows;
}
