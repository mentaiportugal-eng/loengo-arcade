import { describe, expect, it } from "vitest";

import { GameManifestSchema } from "./manifest";

const validManifest = () => ({
  schema: 1,
  game_id: "7b0e4a8e-3c2f-4f7a-9d1e-2a6b5c4d3e2f",
  build_id: "1c9d8e7f-6a5b-4c3d-8e2f-1a0b9c8d7e6f",
  version: "1.4.0",
  os: "windows",
  arch: "x86_64",
  entry: { executable: "bin/Kianda.exe", args: ["--launcher"], working_dir: "." },
  files: [
    { path: "bin/Kianda.exe", size: 100, sha256: "a".repeat(64) },
    { path: "data/pak0.pck", size: 900, sha256: "b".repeat(64) },
  ],
  total_size: 1000,
  min_launcher_version: "0.1.0",
  created_at: "2026-11-30T00:00:00Z",
});

describe("GameManifestSchema", () => {
  it("aceita um manifesto válido e aplica defaults", () => {
    const m = validManifest();
    const { entry, ...rest } = m;
    const parsed = GameManifestSchema.parse({ ...rest, entry: { executable: entry.executable } });
    expect(parsed.entry.args).toEqual([]);
    expect(parsed.entry.working_dir).toBe(".");
  });

  it("rejeita caminhos inseguros nos ficheiros", () => {
    const m = validManifest();
    m.files[1]!.path = "../../outside.dll";
    expect(GameManifestSchema.safeParse(m).success).toBe(false);
  });

  it("rejeita executável fora da lista de ficheiros", () => {
    const m = validManifest();
    m.entry.executable = "bin/Other.exe";
    expect(GameManifestSchema.safeParse(m).success).toBe(false);
  });

  it("rejeita caminhos duplicados (case-insensitive)", () => {
    const m = validManifest();
    m.files.push({ path: "BIN/kianda.EXE", size: 0, sha256: "c".repeat(64) });
    expect(GameManifestSchema.safeParse(m).success).toBe(false);
  });

  it("rejeita total_size inconsistente", () => {
    const m = validManifest();
    m.total_size = 999;
    expect(GameManifestSchema.safeParse(m).success).toBe(false);
  });

  it("rejeita hashes mal formados", () => {
    const m = validManifest();
    m.files[0]!.sha256 = "A".repeat(64);
    expect(GameManifestSchema.safeParse(m).success).toBe(false);
  });

  it("rejeita campos desconhecidos", () => {
    expect(GameManifestSchema.safeParse({ ...validManifest(), run_as_admin: true }).success).toBe(false);
  });
});
