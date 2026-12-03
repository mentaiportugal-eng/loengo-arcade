import { mkdtempSync, writeFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { resolveInside, UnsafePathError } from "../installer/fs-safety";
import { InstallsStore, type InstallRecord } from "./installs-store";

const record = (gameId: string, title: string): InstallRecord => ({
  gameId,
  slug: gameId,
  title,
  releaseId: "r",
  buildId: "b",
  version: "1.0.0",
  os: "linux",
  dir: `/games/${gameId}`,
  sizeBytes: 1,
  installedAt: "2026-12-01T00:00:00Z",
  signed: { manifest: "e30=", sig: "AA==", key_id: "k" },
});

describe("InstallsStore", () => {
  it("persiste e recarrega", async () => {
    const file = path.join(mkdtempSync(path.join(tmpdir(), "anhara-store-")), "installs.json");
    const store = new InstallsStore(file);
    await store.load();
    await Promise.all([store.put(record("b", "Zeta")), store.put(record("a", "Alfa"))]);
    await store.remove("b");
    await store.put(record("c", "Beta"));

    const reloaded = new InstallsStore(file);
    await reloaded.load();
    expect(reloaded.all().map((r) => r.title)).toEqual(["Alfa", "Beta"]);
    expect(JSON.parse(await readFile(file, "utf8")).version).toBe(1);
  });

  it("começa vazio se o ficheiro estiver corrompido", async () => {
    const file = path.join(mkdtempSync(path.join(tmpdir(), "anhara-store-")), "installs.json");
    writeFileSync(file, "{ not json");
    const store = new InstallsStore(file);
    await store.load();
    expect(store.all()).toEqual([]);
  });
});

describe("resolveInside", () => {
  const root = path.resolve("/data/games/g1");

  it("resolve caminhos do manifesto dentro da raiz", () => {
    expect(resolveInside(root, "bin/game")).toBe(path.join(root, "bin", "game"));
    expect(resolveInside(root, ".")).toBe(root);
  });

  it.each(["../g2/bin", "/etc/passwd", "bin/../../x", "C:/x", ""])("rejeita %s", (p) => {
    expect(() => resolveInside(root, p)).toThrow(UnsafePathError);
  });
});
