import { execFileSync } from "node:child_process";
import { generateKeyPairSync, sign } from "node:crypto";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { assertDeclared, fileName, parseFeed, statementUrl, verifyStatement, type UpdateStatement } from "./statement";

function keypair() {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const raw = publicKey.export({ format: "jwk" }).x!;
  return { privateKey, keys: { "rel-1": Buffer.from(raw, "base64url").toString("base64") } };
}

function envelope(statement: object, privateKey: ReturnType<typeof keypair>["privateKey"], keyId = "rel-1") {
  const bytes = Buffer.from(JSON.stringify(statement));
  return { statement: bytes.toString("base64"), sig: sign(null, bytes, privateKey).toString("base64"), key_id: keyId };
}

const STATEMENT: UpdateStatement = {
  schema: 1,
  product: "anhara-launcher",
  version: "0.2.0",
  files: [
    { name: "AnharaArcade-0.2.0.AppImage", sha512: "aaa" },
    { name: "AnharaArcade Setup 0.2.0.exe", sha512: "bbb" },
  ],
};

describe("declaração de atualização", () => {
  it("aceita uma declaração assinada com uma chave confiável", () => {
    const { privateKey, keys } = keypair();
    expect(verifyStatement(envelope(STATEMENT, privateKey), keys)).toEqual(STATEMENT);
  });

  it("recusa chave desconhecida, assinatura adulterada e conteúdo inválido", () => {
    const { privateKey, keys } = keypair();
    const other = keypair();
    expect(() => verifyStatement(envelope(STATEMENT, other.privateKey), keys)).toThrow("update_signature_invalid");
    expect(() => verifyStatement(envelope(STATEMENT, privateKey, "outra"), keys)).toThrow("update_signature_invalid");
    const env = envelope(STATEMENT, privateKey);
    const tampered = Buffer.from(JSON.stringify({ ...STATEMENT, version: "9.9.9" })).toString("base64");
    expect(() => verifyStatement({ ...env, statement: tampered }, keys)).toThrow("update_signature_invalid");
    expect(() => verifyStatement(envelope({ ...STATEMENT, product: "outro" }, privateKey), keys)).toThrow(
      "update_signature_invalid",
    );
    expect(() => verifyStatement("lixo", keys)).toThrow("update_signature_invalid");
  });

  it("exige que todos os ficheiros anunciados constem com o mesmo sha512", () => {
    assertDeclared({ version: "0.2.0", files: [{ url: "AnharaArcade-0.2.0.AppImage", sha512: "aaa" }] }, STATEMENT);
    // URL absoluto e espaços codificados (Windows).
    assertDeclared(
      { version: "0.2.0", files: [{ url: "https://x.test/d/AnharaArcade%20Setup%200.2.0.exe", sha512: "bbb" }] },
      STATEMENT,
    );
    expect(() =>
      assertDeclared({ version: "0.2.0", files: [{ url: "AnharaArcade-0.2.0.AppImage", sha512: "zzz" }] }, STATEMENT),
    ).toThrow("update_not_declared");
    expect(() =>
      assertDeclared({ version: "0.3.0", files: [{ url: "AnharaArcade-0.2.0.AppImage", sha512: "aaa" }] }, STATEMENT),
    ).toThrow("update_not_declared");
    expect(() => assertDeclared({ version: "0.2.0", files: [] }, STATEMENT)).toThrow("update_not_declared");
  });

  it("feeds: github e https; http só em localhost", () => {
    expect(parseFeed("github:anhara/arcade")).toEqual({ provider: "github", owner: "anhara", repo: "arcade" });
    expect(parseFeed("https://updates.anhara.ao/launcher/")).toEqual({ provider: "generic", url: "https://updates.anhara.ao/launcher" });
    expect(parseFeed("http://127.0.0.1:9000")).toEqual({ provider: "generic", url: "http://127.0.0.1:9000" });
    expect(parseFeed("http://updates.anhara.ao")).toBeNull();
    expect(parseFeed("github:a/b/c")).toBeNull();
    expect(parseFeed(undefined)).toBeNull();
    expect(statementUrl({ provider: "github", owner: "o", repo: "r" }, "0.2.0-beta.1")).toBe(
      "https://github.com/o/r/releases/download/v0.2.0-beta.1/update-signature.json",
    );
    expect(statementUrl({ provider: "generic", url: "https://u.test/l" }, "0.2.0")).toBe("https://u.test/l/update-signature-0.2.0.json");
    expect(fileName("a/b/c.exe")).toBe("c.exe");
  });

  it("o script de release produz uma declaração que o launcher aceita", () => {
    const { privateKey, keys } = keypair();
    const dir = mkdtempSync(path.join(tmpdir(), "anhara-sign-"));
    const installer = path.join(dir, "AnharaArcade-0.2.0.AppImage");
    writeFileSync(installer, "conteúdo do instalador");
    const out = path.join(dir, "update-signature.json");
    execFileSync(
      process.execPath,
      [path.resolve(__dirname, "../../../scripts/sign-update.mjs"), "--version", "v0.2.0", "--key-id", "rel-1", "--out", out, installer],
      { env: { ...process.env, UPDATE_SIGNING_KEY: privateKey.export({ format: "pem", type: "pkcs8" }).toString() } },
    );
    const statement = verifyStatement(JSON.parse(readFileSync(out, "utf8")), keys);
    expect(statement.version).toBe("0.2.0");
    // sha512 em base64, o formato do latest.yml do electron-builder.
    const expected = execFileSync(process.execPath, [
      "-e",
      `process.stdout.write(require("crypto").createHash("sha512").update(require("fs").readFileSync(${JSON.stringify(installer)})).digest("base64"))`,
    ]).toString();
    assertDeclared({ version: "0.2.0", files: [{ url: "AnharaArcade-0.2.0.AppImage", sha512: expected }] }, statement);
  });
});
