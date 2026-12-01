import { app, session, shell } from "electron";

import { devServerUrl } from "./env";
import { isAllowedExternalUrl, isTrustedRendererUrl } from "./security";

/**
 * Regras globais aplicadas a TODOS os webContents (incluindo futuras janelas de jogos web,
 * que terão as suas próprias regras de navegação mais restritivas na Fase 2).
 */
export function applyGlobalHardening(): void {
  // Nenhuma permissão (câmara, micro, notificações, geolocalização…) por omissão.
  session.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
  session.defaultSession.setPermissionCheckHandler(() => false);

  app.on("web-contents-created", (_event, contents) => {
    // Nunca criar janelas a partir do renderer. Links https vão para o browser do sistema.
    contents.setWindowOpenHandler(({ url }) => {
      if (isAllowedExternalUrl(url)) void shell.openExternal(url);
      return { action: "deny" };
    });

    // A UI não navega para fora da sua origem.
    contents.on("will-navigate", (event) => {
      if (!isTrustedRendererUrl(event.url, devServerUrl())) event.preventDefault();
    });
    contents.on("will-redirect", (event) => {
      if (!isTrustedRendererUrl(event.url, devServerUrl())) event.preventDefault();
    });

    // <webview> desativado.
    contents.on("will-attach-webview", (event) => event.preventDefault());
  });
}
