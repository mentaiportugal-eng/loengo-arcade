#!/usr/bin/env node
// Gera update-signature.json: declaração assinada (Ed25519) com o sha512 de cada instalador
// de uma versão do launcher. Ver src/main/updater/statement.ts.
//
//   UPDATE_SIGNING_KEY="$(cat chave.pem)" node scripts/sign-update.mjs \
//     --version 0.2.0 --key-id rel-1 --out update-signature.json release/*.exe release/*.AppImage …
//
// A chave privada vem SEMPRE de uma variável de ambiente (segredo do CI), nunca de argumentos.
import { createHash, createPrivateKey, sign } from "node:crypto";
import { createReadStream, writeFileSync } from "node:fs";
import path from "node:path";
import { parseArgs } from "node:util";

const { values, positionals } = parseArgs({
  options: { version: { type: "string" }, "key-id": { type: "string" }, out: { type: "string" } },
  allowPositionals: true,
});
const pem = process.env.UPDATE_SIGNING_KEY;
if (!values.version || !values["key-id"] || !values.out || !pem || positionals.length === 0) {
  console.error("uso: UPDATE_SIGNING_KEY=… sign-update.mjs --version X --key-id ID --out FICHEIRO instaladores…");
  process.exit(2);
}

const sha512 = (file) =>
  new Promise((resolve, reject) => {
    const hash = createHash("sha512");
    createReadStream(file)
      .on("data", (chunk) => hash.update(chunk))
      .on("end", () => resolve(hash.digest("base64"))) // o mesmo formato do latest.yml
      .on("error", reject);
  });

const names = new Set();
const files = [];
for (const file of positionals) {
  const name = path.basename(file);
  if (names.has(name)) throw new Error(`nome repetido: ${name}`);
  names.add(name);
  files.push({ name, sha512: await sha512(file) });
}
files.sort((a, b) => a.name.localeCompare(b.name));

// JSON canónico (chaves ordenadas, sem espaços), como nos manifestos de jogos.
const canonical = (v) =>
  Array.isArray(v)
    ? `[${v.map(canonical).join(",")}]`
    : v && typeof v === "object"
      ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}`
      : JSON.stringify(v);

const statement = Buffer.from(
  canonical({ schema: 1, product: "loengo-launcher", version: values.version.replace(/^v/, ""), files }),
);
const key = createPrivateKey(pem);
if (key.asymmetricKeyType !== "ed25519") throw new Error("a chave tem de ser Ed25519");
const envelope = {
  statement: statement.toString("base64"),
  sig: sign(null, statement, key).toString("base64"),
  key_id: values["key-id"],
};
writeFileSync(values.out, `${JSON.stringify(envelope, null, 2)}\n`);
console.log(`${values.out}: ${files.length} ficheiro(s) assinados para v${values.version.replace(/^v/, "")}`);
