import { createPublicKey, verify, type KeyObject } from "node:crypto";

import { GameManifestSchema, SignedManifestSchema, type GameManifest, type SignedManifest } from "@loengo/core";

/** key_id → chave pública Ed25519 crua (32 bytes) em base64. */
export type TrustedKeys = Readonly<Record<string, string>>;

export type ManifestErrorCode = "manifest_malformed" | "unknown_key" | "signature_invalid" | "manifest_invalid";

export class ManifestError extends Error {
  override name = "ManifestError";
  constructor(readonly code: ManifestErrorCode) {
    super(code);
  }
}

function toPublicKey(rawBase64: string): KeyObject {
  const raw = Buffer.from(rawBase64, "base64");
  if (raw.length !== 32) throw new Error("Ed25519 public key must be 32 bytes");
  return createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: raw.toString("base64url") }, format: "jwk" });
}

/** Lê a configuração de chaves confiáveis (JSON). Chaves inválidas são ignoradas. */
export function parseTrustedKeys(json: string | undefined): TrustedKeys {
  if (!json) return {};
  try {
    const parsed: unknown = JSON.parse(json);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const keys: Record<string, string> = {};
    for (const [id, value] of Object.entries(parsed)) {
      if (typeof value !== "string") continue;
      try {
        toPublicKey(value);
        keys[id] = value;
      } catch {
        /* chave mal formada: ignorada */
      }
    }
    return keys;
  } catch {
    return {};
  }
}

/**
 * Verifica uma assinatura Ed25519 sobre bytes (base64) e devolve-os. Usado pelos manifestos
 * de jogos e pelas declarações de atualização do launcher.
 */
export function verifySignedBytes(payloadB64: string, sigB64: string, keyId: string, keys: TrustedKeys): Buffer {
  const rawKey = Object.hasOwn(keys, keyId) ? keys[keyId] : undefined;
  if (!rawKey) throw new ManifestError("unknown_key");
  const payload = Buffer.from(payloadB64, "base64");
  const signature = Buffer.from(sigB64, "base64");
  if (!verify(null, payload, toPublicKey(rawKey), signature)) throw new ManifestError("signature_invalid");
  return payload;
}

/**
 * Verifica a assinatura Ed25519 sobre os bytes EXATOS do manifesto e só depois faz parse.
 * Nunca devolve dados de um manifesto não verificado.
 */
export function verifySignedManifest(envelope: unknown, keys: TrustedKeys): { manifest: GameManifest; signed: SignedManifest } {
  const parsed = SignedManifestSchema.safeParse(envelope);
  if (!parsed.success) throw new ManifestError("manifest_malformed");
  const signed = parsed.data;

  const payload = verifySignedBytes(signed.manifest, signed.sig, signed.key_id, keys);

  let json: unknown;
  try {
    json = JSON.parse(payload.toString("utf8"));
  } catch {
    throw new ManifestError("manifest_invalid");
  }
  const manifest = GameManifestSchema.safeParse(json);
  if (!manifest.success) throw new ManifestError("manifest_invalid");
  return { manifest: manifest.data, signed };
}

/** Compara versões "x.y.z" numericamente (sufixos ignorados). */
export function compareVersions(a: string, b: string): number {
  const parse = (v: string) => v.split(/[.+-]/).slice(0, 3).map((n) => Number.parseInt(n, 10) || 0);
  const [pa, pb] = [parse(a), parse(b)];
  for (let i = 0; i < 3; i++) {
    const diff = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (diff !== 0) return Math.sign(diff);
  }
  return 0;
}
