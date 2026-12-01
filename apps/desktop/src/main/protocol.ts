import { pathToFileURL } from "node:url";

import { net, protocol } from "electron";

import { API_URL } from "./env";
import { APP_HOST, APP_SCHEME, buildContentSecurityPolicy, resolveBundlePath } from "./security";

/** Tem de ser chamado ANTES de app.whenReady(). */
export function registerAppSchemePrivileges(): void {
  protocol.registerSchemesAsPrivileged([
    {
      scheme: APP_SCHEME,
      privileges: { standard: true, secure: true, supportFetchAPI: true },
    },
  ]);
}

/**
 * Serve a UI empacotada em app://bundle/… em vez de file://.
 * Assim a UI tem uma origem própria, CSP por header e nenhum acesso a outros ficheiros do disco.
 */
export function registerAppProtocol(rendererDir: string): void {
  const csp = buildContentSecurityPolicy(API_URL);

  protocol.handle(APP_SCHEME, async (request) => {
    const url = new URL(request.url);
    if (url.host !== APP_HOST) return new Response("Not found", { status: 404 });

    const file = resolveBundlePath(rendererDir, url.pathname);
    if (!file) return new Response("Forbidden", { status: 403 });

    const upstream = await net.fetch(pathToFileURL(file).toString());
    const headers = new Headers(upstream.headers);
    headers.set("Content-Security-Policy", csp);
    headers.set("X-Content-Type-Options", "nosniff");
    return new Response(upstream.body, { status: upstream.status, headers });
  });
}
