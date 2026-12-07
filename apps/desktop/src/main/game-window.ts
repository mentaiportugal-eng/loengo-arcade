/**
 * Jogos Web dentro do launcher, numa janela própria e isolada:
 * - sem preload → zero acesso a IPC/Node;
 * - sandbox + contextIsolation (secureWebPreferences);
 * - sessão/partição própria por jogo (cookies e storage separados da UI e de outros jogos);
 * - permissões: só fullscreen e pointer lock;
 * - navegação limitada à origem do jogo; novas janelas bloqueadas (hardening global).
 *
 * Jogos alojados no site do estúdio (o site recusa iframes, mas abre-se bem como página de
 * topo): a janela carrega o site e a sessão de jogo conta o tempo como nos outros. Para o
 * login do site funcionar (ex.: Google), pode navegar para outros sites https; o título da
 * janela mostra sempre o domínio atual, porque a janela não tem barra de endereço.
 */
import { app, BrowserWindow, session } from "electron";

import type { Outcome } from "@loengo/core";

import { apiRequest, errorCode, getGame, type PlayAccessOut } from "./api";
import type { AuthService } from "./auth/auth-service";
import { isE2E, windowIcon } from "./env";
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
    if (!release || release.platform !== "web") return { ok: false, error: "not_playable" };
    if (release.site_url) return await openSiteWindow(slug, game.title, release.id, release.site_url, auth);
    if (!release.version) return { ok: false, error: "not_playable" };
    // Jogos pagos não têm URL público: a API dá um URL assinado e temporário a quem os tem.
    let playUrl = release.play_url;
    if (game.price_minor > 0) {
      const token = await auth.getAccessToken();
      if (!token) return { ok: false, error: "not_authenticated" };
      playUrl = (await apiRequest<PlayAccessOut>(`/v1/games/${encodeURIComponent(slug)}/play`, { token })).play_url;
    }
    if (!playUrl) return { ok: false, error: "not_playable" };
    const url = new URL(playUrl);
    if (url.protocol !== "https:" && url.protocol !== "http:") return { ok: false, error: "not_playable" };

    const webPreferences = { ...secureWebPreferences(), partition: gameSession(slug) };
    assertSecureWebPreferences(webPreferences);
    const win = new BrowserWindow({
      width: 1280,
      height: 800,
      title: game.title,
      show: !isE2E(),
      icon: windowIcon(),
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

/** Só https, sem credenciais no URL. */
function isHttps(raw: string): boolean {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" && url.username === "" && url.password === "";
  } catch {
    return false;
  }
}

/** Jogo no site do estúdio: janela isolada com o site, sessão de jogo e domínio no título. */
async function openSiteWindow(slug: string, title: string, releaseId: string, siteUrl: string, auth: AuthService): Promise<Outcome> {
  if (!isHttps(siteUrl)) return { ok: false, error: "not_playable" };
  const webPreferences = { ...secureWebPreferences(), partition: gameSession(slug) };
  assertSecureWebPreferences(webPreferences);
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    title,
    show: !isE2E(),
    icon: windowIcon(),
    autoHideMenuBar: true,
    webPreferences,
  });
  win.setMenu(null);
  setNavigationPolicy(win.webContents, isHttps);
  // Sem barra de endereço: o título diz sempre onde se está (o site não o pode mudar).
  const showHost = () => {
    if (win.isDestroyed()) return;
    const host = new URL(win.webContents.getURL() || siteUrl).host;
    win.setTitle(`${title} · ${host}`);
  };
  win.on("page-title-updated", (event) => event.preventDefault());
  win.webContents.on("did-navigate", showHost);
  win.webContents.on("did-navigate-in-page", showHost);
  windows.set(slug, win);

  const tracked = await trackSession(auth, releaseId, "desktop_webview", app.getVersion());
  win.on("closed", () => {
    windows.delete(slug);
    tracked.end("quit");
  });
  showHost();
  await win.loadURL(siteUrl);
  return { ok: true };
}

/** Para testes/diagnóstico: janelas de jogo abertas. */
export function openGameWindows(): ReadonlyMap<string, BrowserWindow> {
  return windows;
}
