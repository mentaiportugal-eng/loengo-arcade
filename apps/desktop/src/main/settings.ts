/** Preferências do launcher (JSON pequeno no diretório de dados, escrita atómica). */
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

import type { UpdateChannel } from "@anhara/core/ipc";

export interface LauncherSettings {
  updateChannel: UpdateChannel;
}

const DEFAULTS: LauncherSettings = { updateChannel: "stable" };

export class SettingsStore {
  private value: LauncherSettings = { ...DEFAULTS };

  constructor(private readonly file: string) {}

  async load(): Promise<LauncherSettings> {
    try {
      const data = JSON.parse(await readFile(this.file, "utf8")) as Partial<LauncherSettings>;
      this.value = {
        updateChannel: data.updateChannel === "beta" ? "beta" : "stable",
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
