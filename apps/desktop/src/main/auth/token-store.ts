/**
 * Segredos cifrados pelo SO (safeStorage): DPAPI no Windows, Keychain no macOS,
 * libsecret/kwallet no Linux. Usado para o refresh token e para a palavra-passe guardada.
 *
 * Se o SO não oferecer cifra real (Linux com backend "basic_text"), NADA é guardado em
 * disco: o utilizador volta a entrar quando reabrir o launcher.
 */
import { access, readFile, rm, writeFile } from "node:fs/promises";

import { safeStorage } from "electron";

export class TokenStore {
  constructor(
    private readonly file: string,
    private readonly enabled = true,
  ) {}

  canPersist(): boolean {
    if (!this.enabled || !safeStorage.isEncryptionAvailable()) return false;
    return process.platform !== "linux" || safeStorage.getSelectedStorageBackend() !== "basic_text";
  }

  /** Há um segredo guardado (sem o decifrar). */
  async exists(): Promise<boolean> {
    if (!this.canPersist()) return false;
    return access(this.file).then(
      () => true,
      () => false,
    );
  }

  async load(): Promise<string | null> {
    if (!this.canPersist()) return null;
    try {
      return safeStorage.decryptString(await readFile(this.file));
    } catch {
      return null;
    }
  }

  async save(token: string | null): Promise<void> {
    if (token === null || !this.canPersist()) {
      await rm(this.file, { force: true });
      return;
    }
    await writeFile(this.file, safeStorage.encryptString(token), { mode: 0o600 });
  }
}
