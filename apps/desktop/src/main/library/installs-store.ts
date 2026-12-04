/**
 * Estado local das instalações (JSON pequeno, escrita atómica tmp + rename).
 *
 * Guarda-se o envelope ASSINADO do manifesto, não o manifesto em claro: ao ler,
 * volta-se a verificar a assinatura, por isso editar este ficheiro não permite mudar
 * o executável ou os hashes esperados.
 */
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

import type { SignedManifest } from "@anhara/core";

export interface InstallRecord {
  gameId: string;
  slug: string;
  title: string;
  releaseId: string;
  buildId: string;
  version: string;
  os: string;
  /** Diretório da build ativa (games/<gameId>/builds/<buildId>). */
  dir: string;
  sizeBytes: number;
  installedAt: string;
  /** Canal de onde veio a build (informativo; registos antigos não o têm). */
  channel?: "stable" | "beta";
  signed: SignedManifest;
}

interface FileShape {
  version: 1;
  installs: Record<string, InstallRecord>;
}

export class InstallsStore {
  private installs = new Map<string, InstallRecord>();
  private writing: Promise<void> = Promise.resolve();

  constructor(private readonly file: string) {}

  async load(): Promise<void> {
    try {
      const data = JSON.parse(await readFile(this.file, "utf8")) as Partial<FileShape>;
      if (data.version === 1 && data.installs && typeof data.installs === "object") {
        this.installs = new Map(Object.entries(data.installs));
      }
    } catch {
      this.installs = new Map(); // inexistente ou corrompido: começa vazio
    }
  }

  get(gameId: string): InstallRecord | undefined {
    return this.installs.get(gameId);
  }

  all(): InstallRecord[] {
    return [...this.installs.values()].sort((a, b) => a.title.localeCompare(b.title));
  }

  async put(record: InstallRecord): Promise<void> {
    this.installs.set(record.gameId, record);
    await this.persist();
  }

  async remove(gameId: string): Promise<void> {
    this.installs.delete(gameId);
    await this.persist();
  }

  /** Escritas serializadas; cada uma substitui o ficheiro atomicamente. */
  private persist(): Promise<void> {
    const snapshot: FileShape = { version: 1, installs: Object.fromEntries(this.installs) };
    this.writing = this.writing.then(async () => {
      await mkdir(path.dirname(this.file), { recursive: true });
      const tmp = `${this.file}.${process.pid}.tmp`;
      await writeFile(tmp, JSON.stringify(snapshot, null, 2), { mode: 0o600 });
      await rename(tmp, this.file);
    });
    return this.writing;
  }
}
