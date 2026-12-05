import { createHash } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { readFile, stat, writeFile } from "node:fs/promises";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";

import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";

import { downloadFile, downloadWithRetry, IntegrityError, placeFile, verifyFiles } from "./files";
import { planInstall } from "./plan";

const sha = (b: Buffer) => createHash("sha256").update(b).digest("hex");
const CONTENT = Buffer.from("x".repeat(100_000) + "fim");

let server: Server;
let base = "";
const hits: Array<{ url: string; range?: string }> = [];
let ignoreRange = false;
let failNext = 0;

beforeAll(async () => {
  server = createServer((req, res) => {
    hits.push({ url: req.url!, range: req.headers.range });
    if (failNext > 0) {
      failNext--;
      res.writeHead(503).end();
      return;
    }
    const body = req.url === "/bigger" ? Buffer.concat([CONTENT, Buffer.from("EXTRA")]) : CONTENT;
    const match = /bytes=(\d+)-/.exec(req.headers.range ?? "");
    if (match && !ignoreRange) {
      const start = Number(match[1]);
      res.writeHead(206, { "Content-Range": `bytes ${start}-${body.length - 1}/${body.length}` });
      res.end(body.subarray(start));
    } else {
      res.writeHead(200).end(body);
    }
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

afterAll(() => server.close());

let dir = "";
beforeEach(() => {
  dir = mkdtempSync(path.join(tmpdir(), "loengo-files-"));
  hits.length = 0;
  ignoreRange = false;
  failNext = 0;
});

const task = { url: "", size: CONTENT.length, sha256: sha(CONTENT) };

describe("downloadFile", () => {
  it("descarrega, verifica o hash e só então cria o ficheiro final", async () => {
    const dest = path.join(dir, "a/b.bin");
    let bytes = 0;
    await downloadFile({ ...task, url: `${base}/f` }, dest, { onBytes: (n) => (bytes += n) });
    expect(await readFile(dest)).toEqual(CONTENT);
    expect(bytes).toBe(CONTENT.length);
    await expect(stat(`${dest}.partial`)).rejects.toThrow();
  });

  it("retoma um download parcial com Range", async () => {
    const dest = path.join(dir, "r.bin");
    await writeFile(`${dest}.partial`, CONTENT.subarray(0, 40_000));
    await downloadFile({ ...task, url: `${base}/f` }, dest);
    expect(hits[0]!.range).toBe("bytes=40000-");
    expect(await readFile(dest)).toEqual(CONTENT);
  });

  it("recomeça se o servidor ignorar o Range", async () => {
    ignoreRange = true;
    const dest = path.join(dir, "r.bin");
    await writeFile(`${dest}.partial`, CONTENT.subarray(0, 40_000));
    await downloadFile({ ...task, url: `${base}/f` }, dest);
    expect(await readFile(dest)).toEqual(CONTENT);
  });

  it("rejeita conteúdo com hash errado e apaga o parcial", async () => {
    const dest = path.join(dir, "bad.bin");
    await expect(downloadFile({ ...task, sha256: "0".repeat(64), url: `${base}/f` }, dest)).rejects.toBeInstanceOf(
      IntegrityError,
    );
    await expect(stat(dest)).rejects.toThrow();
    await expect(stat(`${dest}.partial`)).rejects.toThrow();
  });

  it("aborta se o servidor enviar mais bytes do que o declarado", async () => {
    const dest = path.join(dir, "big.bin");
    await expect(downloadFile({ ...task, url: `${base}/bigger` }, dest)).rejects.toBeInstanceOf(IntegrityError);
    await expect(stat(`${dest}.partial`)).rejects.toThrow();
  });

  it("repete pedidos após erros 5xx e desfaz o progresso das tentativas falhadas", async () => {
    failNext = 2;
    const dest = path.join(dir, "retry.bin");
    let bytes = 0;
    await downloadWithRetry({ ...task, url: `${base}/f` }, dest, { backoffMs: 1, onBytes: (n) => (bytes += n) });
    expect(hits.length).toBe(3);
    expect(bytes).toBe(CONTENT.length);
  });
});

describe("placeFile / verifyFiles", () => {
  it("reutiliza um ficheiro idêntico da build anterior sem o descarregar", async () => {
    const old = path.join(dir, "old");
    await placeFile({ path: "data/x.bin", ...task, url: `${base}/f`, executable: false }, old);
    hits.length = 0;
    await placeFile(
      { path: "data/x.bin", ...task, url: `${base}/f`, executable: false, reuseFrom: path.join(old, "data/x.bin") },
      path.join(dir, "new"),
    );
    expect(hits).toHaveLength(0);
    expect(await readFile(path.join(dir, "new/data/x.bin"))).toEqual(CONTENT);
  });

  it("descarrega se o ficheiro a reutilizar estiver corrompido", async () => {
    const old = path.join(dir, "old");
    await writeFile(path.join(dir, "corrupt.bin"), "lixo");
    await placeFile(
      { path: "x.bin", ...task, url: `${base}/f`, executable: false, reuseFrom: path.join(dir, "corrupt.bin") },
      old,
    );
    expect(hits).toHaveLength(1);
  });

  it("marca executáveis com +x", async () => {
    await placeFile({ path: "bin/game", ...task, url: `${base}/f`, executable: true }, dir);
    if (process.platform !== "win32") expect((await stat(path.join(dir, "bin/game"))).mode & 0o111).toBe(0o111);
  });

  it("recusa caminhos fora da raiz", async () => {
    await expect(placeFile({ path: "../escape", ...task, url: `${base}/f`, executable: false }, dir)).rejects.toThrow();
  });

  it("verifyFiles deteta ficheiros alterados e em falta", async () => {
    await placeFile({ path: "a.bin", ...task, url: `${base}/f`, executable: false }, dir);
    await placeFile({ path: "b.bin", ...task, url: `${base}/f`, executable: false }, dir);
    await writeFile(path.join(dir, "b.bin"), "adulterado");
    const files = ["a.bin", "b.bin", "c.bin"].map((p) => ({ path: p, size: task.size, sha256: task.sha256 }));
    expect(await verifyFiles(dir, files)).toEqual(["b.bin", "c.bin"]);
  });
});

describe("planInstall", () => {
  const manifest = (files: Array<{ path: string; sha256: string }>) =>
    ({
      entry: { executable: "bin/game", args: [], working_dir: "." },
      files: files.map((f) => ({ ...f, size: 10 })),
      total_size: files.length * 10,
    }) as never;

  it("reutiliza só ficheiros com o mesmo hash e marca o executável de entrada", () => {
    const previous = { dir: "/games/x/builds/old", manifest: manifest([{ path: "bin/game", sha256: "a".repeat(64) }, { path: "d.pak", sha256: "b".repeat(64) }]) };
    const plan = planInstall(
      manifest([
        { path: "bin/game", sha256: "a".repeat(64) },
        { path: "d.pak", sha256: "c".repeat(64) },
        { path: "new.pak", sha256: "d".repeat(64) },
      ]),
      previous,
    );
    expect(plan.files.map((f) => [f.path, Boolean(f.reuseFrom), f.executable])).toEqual([
      ["bin/game", true, true],
      ["d.pak", false, false],
      ["new.pak", false, false],
    ]);
    expect(plan.downloadBytes).toBe(20);
  });
});
