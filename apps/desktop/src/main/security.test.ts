import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  assertSecureWebPreferences,
  buildContentSecurityPolicy,
  isAllowedExternalUrl,
  isTrustedRendererUrl,
  resolveBundlePath,
  secureWebPreferences,
} from "./security";

describe("secureWebPreferences", () => {
  it("passa na própria validação", () => {
    expect(() => assertSecureWebPreferences(secureWebPreferences("/x/preload.js"))).not.toThrow();
  });

  it.each([
    { contextIsolation: false },
    { sandbox: false },
    { nodeIntegration: true },
    { webSecurity: false },
    { webviewTag: true },
  ])("rejeita %o", (override) => {
    expect(() => assertSecureWebPreferences({ ...secureWebPreferences(), ...override })).toThrow();
  });
});

describe("isAllowedExternalUrl", () => {
  it.each(["https://play.google.com/store/apps/details?id=ao.studio.game", "https://apps.apple.com/app/id123"])(
    "aceita %s",
    (url) => expect(isAllowedExternalUrl(url)).toBe(true),
  );

  it.each([
    "http://example.com",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "smb://host/share",
    "ms-msdt:/id",
    "https://user:pass@example.com",
    "not a url",
    "https://" + "a".repeat(2050) + ".com",
  ])("rejeita %s", (url) => expect(isAllowedExternalUrl(url)).toBe(false));
});

describe("isTrustedRendererUrl", () => {
  it("aceita a UI empacotada", () => {
    expect(isTrustedRendererUrl("app://bundle/index.html")).toBe(true);
  });
  it("aceita o servidor de dev apenas quando configurado", () => {
    expect(isTrustedRendererUrl("http://localhost:5173/", "http://localhost:5173")).toBe(true);
    expect(isTrustedRendererUrl("http://localhost:5173/")).toBe(false);
  });
  it.each(["https://game.play.example/index.html", "app://other/index.html", "file:///index.html", ""])(
    "rejeita %s",
    (url) => expect(isTrustedRendererUrl(url, "http://localhost:5173")).toBe(false),
  );
});

describe("resolveBundlePath", () => {
  const root = path.resolve("/opt/anhara/renderer");

  it("resolve ficheiros dentro do bundle", () => {
    expect(resolveBundlePath(root, "/assets/index.js")).toBe(path.join(root, "assets/index.js"));
    expect(resolveBundlePath(root, "/")).toBe(path.join(root, "index.html"));
  });

  it.each(["/../secret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/a%00b", "/%E0%A4%A"])(
    "bloqueia %s",
    (pathname) => expect(resolveBundlePath(root, pathname)).toBeNull(),
  );
});

describe("buildContentSecurityPolicy", () => {
  it("limita connect-src à origem da API e bloqueia scripts inline", () => {
    const csp = buildContentSecurityPolicy("https://api.example.ao/v1");
    expect(csp).toContain("connect-src 'self' https://api.example.ao");
    expect(csp).toContain("script-src 'self'");
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("unsafe-eval");
  });
});
