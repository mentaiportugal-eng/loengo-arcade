/**
 * Entrar pelo browser do sistema (RFC 8252: app nativa + redirect para loopback + PKCE).
 *
 * 1. Gera code_verifier/code_challenge (S256) e um state; abre um servidor HTTP só em 127.0.0.1,
 *    numa porta livre, à espera de GET /callback.
 * 2. Abre no browser {API}/v1/auth/launcher/start, que leva à página /launcher-login da web, onde
 *    o jogador entra (email ou Google) e confirma.
 * 3. A web redireciona para http://127.0.0.1:{porta}/callback?code&state; com o state certo, o
 *    launcher troca o código pelos tokens com o code_verifier (que nunca saiu deste processo).
 */
import { createHash, randomBytes } from "node:crypto";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";

const TIMEOUT_MS = 5 * 60_000;

const b64url = (bytes: Buffer) => bytes.toString("base64url");

export interface BrowserLoginDeps {
  apiUrl: string;
  openExternal: (url: string) => Promise<void>;
  /** Troca o código (POST /v1/auth/launcher/token) e aplica a sessão. */
  exchange: (code: string, verifier: string) => Promise<void>;
  /** Traz a janela do launcher para a frente quando a autorização chega. */
  focus?: () => void;
}

const PAGE = (title: string, text: string) => `<!doctype html><html lang="pt"><head><meta charset="utf-8">
<title>${title}</title><style>body{font-family:system-ui,sans-serif;background:#131012;color:#fbf8f3;display:grid;
place-items:center;height:100vh;margin:0}main{max-width:28rem;text-align:center}h1{color:#c56a98}</style></head>
<body><main><h1>${title}</h1><p>${text}</p></main></body></html>`;

/** Fluxo em curso (só um de cada vez): um novo pedido cancela o anterior. */
let current: { cancel: () => void } | null = null;

export function cancelBrowserLogin(): void {
  current?.cancel();
}

export function browserLogin(deps: BrowserLoginDeps): Promise<void> {
  current?.cancel();
  const verifier = b64url(randomBytes(32));
  const challenge = b64url(createHash("sha256").update(verifier).digest());
  const state = b64url(randomBytes(24));

  return new Promise<void>((resolve, reject) => {
    let settled = false;
    let server: Server | null = null;
    const finish = (error?: Error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      server?.close();
      if (current?.cancel === cancel) current = null;
      if (error) reject(error);
      else resolve();
    };
    const cancel = () => finish(Object.assign(new Error("cancelled"), { code: "browser_login_cancelled" }));
    const timer = setTimeout(
      () => finish(Object.assign(new Error("timeout"), { code: "browser_login_timeout" })),
      TIMEOUT_MS,
    );
    current = { cancel };

    server = createServer((req, res) => {
      const url = new URL(req.url ?? "/", "http://127.0.0.1");
      if (req.method !== "GET" || url.pathname !== "/callback") {
        res.writeHead(404).end();
        return;
      }
      const code = url.searchParams.get("code");
      // O state impede que outra página mande um código seu para esta porta.
      if (url.searchParams.get("state") !== state || !code || code.length > 128) {
        res.writeHead(400, { "Content-Type": "text/html; charset=utf-8" });
        res.end(PAGE("Pedido inválido", "Volta ao Loengo Launcher e tenta outra vez."));
        return;
      }
      deps.exchange(code, verifier).then(
        () => {
          res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
          res.end(PAGE("Pronto!", "Já entraste no Loengo Launcher. Podes fechar esta página."));
          deps.focus?.();
          finish();
        },
        (err: unknown) => {
          res.writeHead(400, { "Content-Type": "text/html; charset=utf-8" });
          res.end(PAGE("Não foi possível entrar", "Volta ao Loengo Launcher e tenta outra vez."));
          finish(err instanceof Error ? err : new Error(String(err)));
        },
      );
    });
    server.on("error", (err) => finish(err));
    server.listen(0, "127.0.0.1", () => {
      const { port } = server!.address() as AddressInfo;
      const start = new URL("/v1/auth/launcher/start", deps.apiUrl);
      start.search = new URLSearchParams({ code_challenge: challenge, port: String(port), state }).toString();
      deps.openExternal(start.href).catch((err: unknown) => finish(err instanceof Error ? err : new Error(String(err))));
    });
  });
}
