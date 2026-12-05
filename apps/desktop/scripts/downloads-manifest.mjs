#!/usr/bin/env node
// Gera downloads.json: a lista de instaladores de uma versão do launcher, para a página
// /download do Loengo (o API lê-o da mesma pasta dos instaladores).
//
//   node scripts/downloads-manifest.mjs --version v0.2.0 --out release/downloads.json release/*.exe …
//
// Os ficheiros de auto-update (.zip do macOS, .blockmap, latest*.yml) não entram: não são
// para instalar à mão.
import { createHash } from "node:crypto";
import { createReadStream, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { parseArgs } from "node:util";

const { values, positionals } = parseArgs({
  options: { version: { type: "string" }, out: { type: "string" } },
  allowPositionals: true,
});
if (!values.version || !values.out || positionals.length === 0) {
  console.error("uso: downloads-manifest.mjs --version X --out FICHEIRO instaladores…");
  process.exit(2);
}

const sha256 = (file) =>
  new Promise((resolve, reject) => {
    const hash = createHash("sha256");
    createReadStream(file)
      .on("data", (chunk) => hash.update(chunk))
      .on("end", () => resolve(hash.digest("hex")))
      .on("error", reject);
  });

// Extensão → sistema e formato. O resto (zip, blockmap, yml) é ignorado.
const KINDS = [
  [/\.exe$/i, "windows", "exe"],
  [/\.dmg$/i, "macos", "dmg"],
  [/\.AppImage$/, "linux", "appimage"],
  [/\.deb$/i, "linux", "deb"],
];
const archOf = (name) => (/arm64|aarch64/i.test(name) ? "arm64" : "x64");

const files = [];
for (const file of positionals) {
  const name = path.basename(file);
  const kind = KINDS.find(([re]) => re.test(name));
  if (!kind) continue;
  files.push({ name, os: kind[1], format: kind[2], arch: archOf(name), size: statSync(file).size, sha256: await sha256(file) });
}
if (files.length === 0) throw new Error("nenhum instalador nos ficheiros indicados");

const manifest = { version: values.version.replace(/^v/, ""), released_at: new Date().toISOString(), files };
writeFileSync(values.out, `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`${values.out}: ${files.map((f) => f.name).join(", ")}`);
