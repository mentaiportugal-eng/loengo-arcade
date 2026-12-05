/**
 * Declaração de atualização assinada (camada extra sobre o electron-updater).
 *
 * O electron-updater confirma que o instalador descarregado tem o sha512 indicado no
 * latest.yml, mas o latest.yml vem do mesmo sítio que o instalador. Aqui exige-se que esse
 * sha512 conste também de uma declaração assinada com uma chave Ed25519 embutida no build
 * (a privada fica nos segredos do CI, nunca no GitHub Releases). Quem conseguir alterar os
 * ficheiros de um release não consegue, sem essa chave, pôr launchers a instalar outra coisa.
 *
 *   update-signature.json = { statement: base64(JSON canónico), sig, key_id }
 *   statement = { schema: 1, product: "loengo-launcher", version, files: [{ name, sha512 }] }
 */
import { z } from "zod";

import { ManifestError, verifySignedBytes, type TrustedKeys } from "../installer/manifest";

export const PRODUCT = "loengo-launcher";

const EnvelopeSchema = z.object({
  statement: z.string().min(1).max(1_000_000),
  sig: z.string().min(1).max(200),
  key_id: z.string().min(1).max(64),
});

const StatementSchema = z.object({
  schema: z.literal(1),
  product: z.literal(PRODUCT),
  version: z.string().min(1).max(64),
  files: z
    .array(z.object({ name: z.string().min(1).max(255), sha512: z.string().min(1).max(200) }))
    .min(1)
    .max(200),
});
export type UpdateStatement = z.infer<typeof StatementSchema>;

/** O que o electron-updater anuncia (subconjunto de UpdateInfo). */
export interface AnnouncedUpdate {
  version: string;
  files: ReadonlyArray<{ url: string; sha512: string }>;
}

export class UpdateVerificationError extends Error {
  override name = "UpdateVerificationError";
  constructor(readonly code: "update_signature_invalid" | "update_not_declared") {
    super(code);
  }
}

export function verifyStatement(envelope: unknown, keys: TrustedKeys): UpdateStatement {
  const parsed = EnvelopeSchema.safeParse(envelope);
  if (!parsed.success) throw new UpdateVerificationError("update_signature_invalid");
  let payload: Buffer;
  try {
    payload = verifySignedBytes(parsed.data.statement, parsed.data.sig, parsed.data.key_id, keys);
  } catch (err) {
    if (err instanceof ManifestError) throw new UpdateVerificationError("update_signature_invalid");
    throw err;
  }
  let json: unknown;
  try {
    json = JSON.parse(payload.toString("utf8"));
  } catch {
    throw new UpdateVerificationError("update_signature_invalid");
  }
  const statement = StatementSchema.safeParse(json);
  if (!statement.success) throw new UpdateVerificationError("update_signature_invalid");
  return statement.data;
}

/** Nome do ficheiro a partir do `url` do latest.yml (relativo ou absoluto). */
export function fileName(url: string): string {
  const path = /^[a-z]+:\/\//i.test(url) ? new URL(url).pathname : url;
  return decodeURIComponent(path.split("/").pop() ?? "");
}

/** Todos os ficheiros anunciados têm de constar da declaração, com o mesmo sha512. */
export function assertDeclared(update: AnnouncedUpdate, statement: UpdateStatement): void {
  if (statement.version !== update.version || update.files.length === 0) {
    throw new UpdateVerificationError("update_not_declared");
  }
  for (const file of update.files) {
    const name = fileName(file.url);
    if (!statement.files.some((f) => f.name === name && f.sha512 === file.sha512)) {
      throw new UpdateVerificationError("update_not_declared");
    }
  }
}

/** Onde está a declaração de uma versão, para cada tipo de feed. */
export function statementUrl(feed: UpdateFeed, version: string): string {
  return feed.provider === "github"
    ? `https://github.com/${feed.owner}/${feed.repo}/releases/download/v${encodeURIComponent(version)}/update-signature.json`
    : `${feed.url.replace(/\/+$/, "")}/update-signature-${encodeURIComponent(version)}.json`;
}

export type UpdateFeed = { provider: "github"; owner: string; repo: string } | { provider: "generic"; url: string };

/**
 * MAIN_VITE_UPDATE_FEED: "github:<owner>/<repo>" ou um URL https (feed genérico).
 * http só para localhost (testes). Qualquer outro valor desativa as atualizações.
 */
export function parseFeed(raw: string | undefined): UpdateFeed | null {
  if (!raw) return null;
  const gh = /^github:([A-Za-z0-9_.-]{1,100})\/([A-Za-z0-9_.-]{1,100})$/.exec(raw.trim());
  if (gh) return { provider: "github", owner: gh[1]!, repo: gh[2]! };
  try {
    const url = new URL(raw.trim());
    const local = url.hostname === "localhost" || url.hostname === "127.0.0.1";
    if (url.protocol === "https:" || (url.protocol === "http:" && local)) {
      return { provider: "generic", url: url.toString().replace(/\/+$/, "") };
    }
  } catch {
    /* inválido */
  }
  return null;
}
