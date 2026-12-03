import { app, session, shell, type WebContents } from "electron";

import { isAllowedExternalUrl } from "./security";

/**
 * Política de navegação por webContents. Por omissão: NENHUMA navegação é permitida.
 * - janela principal: só a origem da UI (app://bundle ou servidor de dev);
 * - janelas de jogos web: só a origem do próprio jogo.
 */
const navigationPolicies = new WeakMap<WebContents, (url: string) => boolean>();

export function setNavigationPolicy(contents: WebContents, allow: (url: string) => boolean): void {
  navigationPolicies.set(contents, allow);
}

export function sameOrigin(raw: string, origin: string): boolean {
  try {
    return new URL(raw).origin === origin;
  } catch {
    return false;
  }
}

export function applyGlobalHardening(): void {
  // Nenhuma permissão (câmara, micro, notificações, geolocalização…) por omissão.
  session.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
  session.defaultSession.setPermissionCheckHandler(() => false);

  app.on("web-contents-created", (_event, contents) => {
    // Nunca criar janelas a partir de conteúdo web. Links https vão para o browser do sistema.
    contents.setWindowOpenHandler(({ url }) => {
      if (isAllowedExternalUrl(url)) void shell.openExternal(url);
      return { action: "deny" };
    });

    const guard = (event: { url: string; preventDefault(): void }) => {
      if (!navigationPolicies.get(contents)?.(event.url)) event.preventDefault();
    };
    contents.on("will-navigate", guard);
    contents.on("will-redirect", guard);

    // <webview> desativado.
    contents.on("will-attach-webview", (event) => event.preventDefault());
  });
}
