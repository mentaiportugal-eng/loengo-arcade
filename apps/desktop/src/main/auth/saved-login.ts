/**
 * "Lembrar utilizador" e "Guardar palavra-passe" no ecrã de entrada do launcher.
 *
 * - O email lembrado fica nas preferências (não é segredo).
 * - A palavra-passe fica cifrada pelo SO (safeStorage, como o refresh token), associada ao email,
 *   e só é usada depois de o SO confirmar que é o utilizador (Touch ID, Windows Hello, polkit).
 * - A palavra-passe nunca atravessa o IPC: o renderer só pede "entra com a guardada".
 * - Só se guarda depois de um login bem-sucedido, e apaga-se se a API a recusar.
 */
import type { AuthUser, LoginOptions, Result, SavedLogin } from "@loengo/core/ipc";

import type { AuthService } from "./auth-service";
import type { OsAuthenticator } from "./os-auth";

interface SecretStore {
  canPersist(): boolean;
  exists(): Promise<boolean>;
  load(): Promise<string | null>;
  save(value: string | null): Promise<void>;
}

interface EmailSettings {
  get(): { rememberedEmail: string | null };
  update(patch: { rememberedEmail: string | null }): Promise<unknown>;
}

type Auth = Pick<AuthService, "login" | "register">;

const REASON = "entrar no Loengo com a palavra-passe guardada";

export class SavedLoginService {
  constructor(
    private readonly deps: { auth: Auth; settings: EmailSettings; secrets: SecretStore; osAuth: OsAuthenticator },
  ) {}

  async info(): Promise<SavedLogin> {
    const { settings, secrets, osAuth } = this.deps;
    const email = settings.get().rememberedEmail;
    const method = await osAuth.method();
    return {
      email,
      hasPassword: Boolean(email && method && (await secrets.exists())),
      osAuth: method,
      canSavePassword: Boolean(method && secrets.canPersist()),
    };
  }

  async login(email: string, password: string, options?: LoginOptions): Promise<Result<AuthUser>> {
    const result = await this.deps.auth.login(email, password);
    if (result.ok) await this.remember(email, password, options);
    return result;
  }

  async register(email: string, password: string, displayName: string, options?: LoginOptions): Promise<Result<AuthUser>> {
    const result = await this.deps.auth.register(email, password, displayName);
    if (result.ok) await this.remember(email, password, options);
    return result;
  }

  async loginSaved(): Promise<Result<AuthUser>> {
    const { settings, secrets, osAuth } = this.deps;
    const email = settings.get().rememberedEmail;
    const saved = email ? parse(await secrets.load()) : null;
    if (!email || !saved || saved.email !== email) return { ok: false, error: "no_saved_password" };

    const verdict = await osAuth.verify(REASON);
    if (verdict === "cancelled") return { ok: false, error: "os_auth_cancelled" };
    if (verdict === "unavailable") return { ok: false, error: "os_auth_unavailable" };

    const result = await this.deps.auth.login(saved.email, saved.password);
    if (!result.ok && result.error === "invalid_credentials") {
      await secrets.save(null); // palavra-passe mudou noutro sítio: não insistir com a antiga
      return { ok: false, error: "saved_password_invalid" };
    }
    return result;
  }

  async forget(): Promise<void> {
    await this.deps.secrets.save(null);
    await this.deps.settings.update({ rememberedEmail: null });
  }

  private async remember(email: string, password: string, options?: LoginOptions): Promise<void> {
    const { settings, secrets, osAuth } = this.deps;
    if (!options?.rememberEmail) {
      await this.forget();
      return;
    }
    await settings.update({ rememberedEmail: email });
    const canSave = secrets.canPersist() && (await osAuth.method()) !== null;
    // Desmarcar "guardar" (ou mudar de conta) apaga a palavra-passe que estivesse guardada.
    await secrets.save(options.savePassword && canSave ? JSON.stringify({ email, password }) : null);
  }
}

function parse(raw: string | null): { email: string; password: string } | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as unknown;
    if (value && typeof value === "object" && "email" in value && "password" in value) {
      const { email, password } = value as Record<string, unknown>;
      if (typeof email === "string" && typeof password === "string") return { email, password };
    }
  } catch {
    /* corrompido: trata como inexistente */
  }
  return null;
}
