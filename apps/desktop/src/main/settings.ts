/** Preferências do launcher (JSON pequeno no diretório de dados, escrita atómica). */
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

import type { UpdateChannel } from "@loengo/core/ipc";

export interface LauncherSettings {
  updateChannel: UpdateChannel;
  /** "Lembrar utilizador" no ecrã de entrada. */
  rememberedEmail: string | null;
}

const DEFAULTS: LauncherSettings = { updateChannel: "stable", rememberedEmail: null };

export class SettingsStore {
  private value: LauncherSettings = { ...DEFAULTS };

  constructor(private readonly file: string) {}

  async load(): Promise<LauncherSettings> {
    try {
      const data = JSON.parse(await readFile(this.file, "utf8")) as Partial<LauncherSettings>;
      this.value = {
        updateChannel: data.updateChannel === "beta" ? "beta" : "stable",
        rememberedEmail:
          typeof data.rememberedEmail === "string" && data.rememberedEmail.length <= 320 ? data.rememberedEmail : null,
      };
    } catch {
      this.value = { ...DEFAULTS };
    }
    return this.value;
  }

  get(): LauncherSettings {
    return this.value;
  }

  async update(patch: Partial<LauncherSettings>): Promise<LauncherSettings> {
    this.value = { ...this.value, ...patch };
    await mkdir(path.dirname(this.file), { recursive: true });
    const tmp = `${this.file}.tmp`;
    await writeFile(tmp, JSON.stringify(this.value), { mode: 0o600 });
    await rename(tmp, this.file);
    return this.value;
  }
}
