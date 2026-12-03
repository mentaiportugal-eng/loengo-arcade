import { generateKeyPairSync, sign } from "node:crypto";

import { describe, expect, it } from "vitest";

import { compareVersions, ManifestError, parseTrustedKeys, verifySignedManifest } from "./manifest";

function keypair() {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const jwk = publicKey.export({ format: "jwk" });
  return { privateKey, rawPublic: Buffer.from(jwk.x!, "base64url").toString("base64") };
}

const MANIFEST = {
  schema: 1,
  game_id: "7b0e4a8e-3c2f-4f7a-9d1e-2a6b5c4d3e2f",
  build_id: "1c9d8e7f-6a5b-4c3d-8e2f-1a0b9c8d7e6f",
  version: "1.0.0",
  os: "linux",
  arch: "x86_64",
  entry: { executable: "bin/game", args: [], working_dir: "." },
  files: [{ path: "bin/game", size: 4, sha256: "a".repeat(64), executable: true }],
  total_size: 4,
  min_launcher_version: "0.1.0",
  created_at: "2026-12-01T00:00:00Z",
};

function envelope(manifest: unknown, privateKey: ReturnType<typeof keypair>["privateKey"], keyId = "k1") {
  const payload = Buffer.from(JSON.stringify(manifest));
  return { manifest: payload.toString("base64"), sig: sign(null, payload, privateKey).toString("base64"), key_id: keyId };
}

describe("verifySignedManifest", () => {
  const { privateKey, rawPublic } = keypair();
  const keys = { k1: rawPublic };

  it("aceita um manifesto assinado por uma chave confiável", () => {
    const { manifest } = verifySignedManifest(envelope(MANIFEST, privateKey), keys);
    expect(manifest.entry.executable).toBe("bin/game");
    expect(manifest.files[0]!.executable).toBe(true);
  });

  it("rejeita bytes alterados depois de assinados", () => {
    const env = envelope(MANIFEST, privateKey);
    const tampered = { ...MANIFEST, entry: { ...MANIFEST.entry, executable: "../../bin/sh" } };
    env.manifest = Buffer.from(JSON.stringify(tampered)).toString("base64");
    expect(() => verifySignedManifest(env, keys)).toThrow(new ManifestError("signature_invalid"));
  });

  it("rejeita assinaturas de chaves não confiáveis", () => {
    const other = keypair();
    expect(() => verifySignedManifest(envelope(MANIFEST, other.privateKey), keys)).toThrow(
      new ManifestError("signature_invalid"),
    );
    expect(() => verifySignedManifest(envelope(MANIFEST, privateKey, "k2"), keys)).toThrow(
      new ManifestError("unknown_key"),
    );
    expect(() => verifySignedManifest(envelope(MANIFEST, privateKey, "__proto__"), keys)).toThrow(
      new ManifestError("unknown_key"),
    );
  });

  it("rejeita manifestos bem assinados mas inválidos (ex.: caminho inseguro)", () => {
    const evil = { ...MANIFEST, files: [{ path: "../evil", size: 4, sha256: "a".repeat(64) }] };
    expect(() => verifySignedManifest(envelope(evil, privateKey), keys)).toThrow(new ManifestError("manifest_invalid"));
  });

  it("rejeita envelopes mal formados", () => {
    expect(() => verifySignedManifest({ manifest: "x" }, keys)).toThrow(new ManifestError("manifest_malformed"));
    expect(() => verifySignedManifest(null, keys)).toThrow(new ManifestError("manifest_malformed"));
  });
});

describe("parseTrustedKeys", () => {
  it("aceita chaves Ed25519 válidas e ignora o resto", () => {
    const { rawPublic } = keypair();
    expect(parseTrustedKeys(JSON.stringify({ good: rawPublic, short: "AAAA", num: 3 }))).toEqual({ good: rawPublic });
    expect(parseTrustedKeys(undefined)).toEqual({});
    expect(parseTrustedKeys("not json")).toEqual({});
    expect(parseTrustedKeys("[1,2]")).toEqual({});
  });
});

describe("compareVersions", () => {
  it.each([
    ["0.1.0", "0.1.0", 0],
    ["0.2.0", "0.10.0", -1],
    ["1.0.0", "0.9.9", 1],
    ["1.0", "1.0.0", 0],
    ["1.2.3-beta", "1.2.3", 0],
  ])("%s vs %s", (a, b, expected) => expect(compareVersions(a, b)).toBe(expected));
});
