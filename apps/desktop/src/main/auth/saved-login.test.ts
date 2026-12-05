import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { describe, expect, it, vi } from "vitest";

vi.mock("electron", () => ({ systemPreferences: {} }));

import type { AuthUser, Result } from "@loengo/core/ipc";

import { polkit, type OsAuthOutcome } from "./os-auth";
import { SavedLoginService } from "./saved-login";

const USER: AuthUser = { id: "u1", email: "kamba@example.com", display_name: "Kamba", role: "player" };

function setup(opts: { verdict?: OsAuthOutcome; method?: "polkit" | null; persist?: boolean; password?: string } = {}) {
  let secret: string | null = null;
  let rememberedEmail: string | null = null;
  const verify = vi.fn(async () => opts.verdict ?? "ok");
  const login = vi.fn(
    async (email: string, password: string): Promise<Result<AuthUser>> =>
      password === (opts.password ?? "certa") ? { ok: true, value: { ...USER, email } } : { ok: false, error: "invalid_credentials" },
  );
  const service = new SavedLoginService({
    auth: { login, register: vi.fn() },
    settings: {
      get: () => ({ rememberedEmail }),
      update: async (patch) => {
        rememberedEmail = patch.rememberedEmail;
      },
    },
    secrets: {
      canPersist: () => opts.persist ?? true,
      exists: async () => secret !== null,
      load: async () => secret,
      save: async (value) => {
        secret = value;
      },
    },
    osAuth: { method: async () => (opts.method === undefined ? "polkit" : opts.method), verify },
  });
  return { service, login, verify, state: () => ({ secret, rememberedEmail }) };
}

const REMEMBER_ALL = { rememberEmail: true, savePassword: true };

describe("SavedLoginService", () => {
  it("lembra o email e guarda a palavra-passe só depois de um login bem-sucedido", async () => {
    const { service, state } = setup();
    expect((await service.login("kamba@example.com", "errada", REMEMBER_ALL)).ok).toBe(false);
    expect(state()).toEqual({ secret: null, rememberedEmail: null });

    expect((await service.login("kamba@example.com", "certa", REMEMBER_ALL)).ok).toBe(true);
    expect(state().rememberedEmail).toBe("kamba@example.com");
    expect(await service.info()).toEqual({
      email: "kamba@example.com",
      hasPassword: true,
      osAuth: "polkit",
      canSavePassword: true,
    });
  });

  it("entra com a palavra-passe guardada só depois da confirmação do SO", async () => {
    const { service, login, verify } = setup();
    await service.login("kamba@example.com", "certa", REMEMBER_ALL);
    login.mockClear();

    const result = await service.loginSaved();
    expect(result.ok).toBe(true);
    expect(verify).toHaveBeenCalledOnce();
    expect(login).toHaveBeenCalledWith("kamba@example.com", "certa");
  });

  it("não usa a palavra-passe se a confirmação for cancelada ou não estiver disponível", async () => {
    for (const verdict of ["cancelled", "unavailable"] as const) {
      const { service, login } = setup({ verdict });
      await service.login("kamba@example.com", "certa", REMEMBER_ALL);
      login.mockClear();
      expect(await service.loginSaved()).toEqual({ ok: false, error: `os_auth_${verdict}` });
      expect(login).not.toHaveBeenCalled();
    }
  });

  it("apaga a palavra-passe guardada quando a API a recusa", async () => {
    const env = setup();
    await env.service.login("kamba@example.com", "certa", REMEMBER_ALL);
    env.login.mockImplementation(async () => ({ ok: false, error: "invalid_credentials" }));
    expect(await env.service.loginSaved()).toEqual({ ok: false, error: "saved_password_invalid" });
    expect(env.state()).toEqual({ secret: null, rememberedEmail: "kamba@example.com" });
  });

  it("sem 'lembrar' esquece tudo; sem 'guardar' fica só o email", async () => {
    const { service, state } = setup();
    await service.login("kamba@example.com", "certa", REMEMBER_ALL);
    await service.login("kamba@example.com", "certa", { rememberEmail: true, savePassword: false });
    expect(state()).toEqual({ secret: null, rememberedEmail: "kamba@example.com" });
    await service.login("kamba@example.com", "certa", { rememberEmail: false, savePassword: true });
    expect(state()).toEqual({ secret: null, rememberedEmail: null });
  });

  it("não guarda a palavra-passe sem confirmação do SO ou sem cifra do SO", async () => {
    for (const opts of [{ method: null }, { persist: false }] as const) {
      const { service, state } = setup(opts);
      await service.login("kamba@example.com", "certa", REMEMBER_ALL);
      expect(state().secret).toBeNull();
      expect((await service.info()).canSavePassword).toBe(false);
    }
  });

  it("a palavra-passe de outra conta não é usada", async () => {
    const { service, login } = setup();
    await service.login("kamba@example.com", "certa", REMEMBER_ALL);
    await service.login("outra@example.com", "certa", { rememberEmail: true, savePassword: false });
    login.mockClear();
    expect(await service.loginSaved()).toEqual({ ok: false, error: "no_saved_password" });
    expect(login).not.toHaveBeenCalled();
  });
});

// O polkit só existe no Linux (lê /proc para identificar o processo).
describe.skipIf(process.platform !== "linux")("polkit", () => {
  it("só está disponível com a ação instalada e pede confirmação para o próprio processo", async () => {
    const dir = await mkdtemp(path.join(tmpdir(), "loengo-polkit-"));
    const policy = path.join(dir, "ao.loengo.launcher.policy");
    const exec = vi.fn(async (_file: string, args: string[]) => ({ code: args.includes("--version") ? 0 : 3, stdout: "" }));

    expect(await polkit(exec, policy).method()).toBeNull();

    await writeFile(policy, "<policyconfig/>");
    const auth = polkit(exec, policy);
    expect(await auth.method()).toBe("polkit");
    expect(await auth.verify("x")).toBe("cancelled"); // pkcheck 3 = diálogo fechado

    const args = exec.mock.calls.at(-1)![1];
    expect(args).toContain("ao.loengo.launcher.use-saved-password");
    expect(args).toContain("--allow-user-interaction");
    expect(args[args.indexOf("--process") + 1]).toMatch(new RegExp(`^${process.pid},\\d+,\\d+$`));

    exec.mockImplementation(async () => ({ code: 0, stdout: "" }));
    expect(await auth.verify("x")).toBe("ok");
  });
});
