import { createHash } from "node:crypto";

import { describe, expect, it, vi } from "vitest";

import { browserLogin, cancelBrowserLogin } from "./browser-login";

/** Abre o fluxo; `opened` resolve com o URL que o launcher mandou abrir no browser. */
function start() {
  const exchange = vi.fn<(code: string, verifier: string) => Promise<void>>(async () => undefined);
  let resolveOpened!: (url: URL) => void;
  const opened = new Promise<URL>((resolve) => (resolveOpened = resolve));
  const done = browserLogin({ apiUrl: "http://api.test", openExternal: async (url) => resolveOpened(new URL(url)), exchange });
  done.catch(() => undefined); // as rejeições são verificadas nos testes
  return { opened, done, exchange };
}

const callback = (opened: URL, query: Record<string, string>) =>
  fetch(`http://127.0.0.1:${opened.searchParams.get("port")}/callback?${new URLSearchParams(query)}`);

describe("browserLogin", () => {
  it("abre a página de início e troca o código com o verificador certo", async () => {
    const flow = start();
    const opened = await flow.opened;
    expect(opened.pathname).toBe("/v1/auth/launcher/start");

    // state errado: recusado, o fluxo continua à espera.
    expect((await callback(opened, { code: "x".repeat(30), state: "outro-state-qualquer" })).status).toBe(400);
    expect(flow.exchange).not.toHaveBeenCalled();

    const response = await callback(opened, { code: "c".repeat(30), state: opened.searchParams.get("state")! });
    expect(response.status).toBe(200);
    await flow.done;
    const [code, verifier] = flow.exchange.mock.calls[0]!;
    expect(code).toBe("c".repeat(30));
    const challenge = createHash("sha256").update(verifier).digest("base64url");
    expect(challenge).toBe(opened.searchParams.get("code_challenge"));
  });

  it("pode ser cancelado", async () => {
    const flow = start();
    await flow.opened;
    cancelBrowserLogin();
    await expect(flow.done).rejects.toMatchObject({ code: "browser_login_cancelled" });
  });
});
