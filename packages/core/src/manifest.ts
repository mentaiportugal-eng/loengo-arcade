import { z } from "zod";

import { CPU_ARCHS, DESKTOP_OPERATING_SYSTEMS } from "./domain";
import { isSafeRelativePath } from "./paths";

/**
 * Manifesto de uma build Desktop (schema v1).
 *
 * Produzido e assinado (Ed25519) pelo worker do backend. O launcher:
 *   1. verifica a assinatura sobre os bytes exatos de `SignedManifest.manifest`;
 *   2. só depois faz parse com `GameManifestSchema`;
 *   3. nunca confia em caminhos/executáveis vindos de outro sítio.
 */

export const SafeRelativePathSchema = z
  .string()
  .refine(isSafeRelativePath, { error: "unsafe relative path" });

const Sha256HexSchema = z.string().regex(/^[a-f0-9]{64}$/, { error: "expected lowercase sha256 hex" });

export const ManifestFileSchema = z
  .object({
    path: SafeRelativePathSchema,
    size: z.number().int().nonnegative(),
    sha256: Sha256HexSchema,
    // Bit de execução (Linux/macOS). O entry.executable é sempre tornado executável.
    executable: z.boolean().optional(),
  })
  .strict();

export const ManifestEntrySchema = z
  .object({
    executable: SafeRelativePathSchema,
    args: z.array(z.string().max(1024)).max(64).default([]),
    working_dir: z.union([z.literal("."), SafeRelativePathSchema]).default("."),
  })
  .strict();

export const GameManifestSchema = z
  .object({
    schema: z.literal(1),
    game_id: z.uuid(),
    build_id: z.uuid(),
    version: z.string().min(1).max(64),
    os: z.enum(DESKTOP_OPERATING_SYSTEMS),
    arch: z.enum(CPU_ARCHS),
    entry: ManifestEntrySchema,
    files: z.array(ManifestFileSchema).min(1).max(100_000),
    total_size: z.number().int().nonnegative(),
    min_launcher_version: z.string().min(1).max(32),
    created_at: z.iso.datetime({ offset: true }),
  })
  .strict()
  .superRefine((manifest, ctx) => {
    // Comparação case-insensitive: Windows e macOS (por omissão) não distinguem maiúsculas.
    const seen = new Set<string>();
    let sum = 0;
    manifest.files.forEach((file, index) => {
      const key = file.path.toLowerCase();
      if (seen.has(key)) {
        ctx.addIssue({ code: "custom", message: "duplicate file path", path: ["files", index, "path"] });
      }
      seen.add(key);
      sum += file.size;
    });

    if (!seen.has(manifest.entry.executable.toLowerCase())) {
      ctx.addIssue({
        code: "custom",
        message: "entry.executable must be listed in files",
        path: ["entry", "executable"],
      });
    }
    if (sum !== manifest.total_size) {
      ctx.addIssue({ code: "custom", message: "total_size does not match sum of file sizes", path: ["total_size"] });
    }
  });

export type GameManifest = z.infer<typeof GameManifestSchema>;
export type ManifestFile = z.infer<typeof ManifestFileSchema>;

/** Envelope transportado pela API: JSON canónico em base64 + assinatura Ed25519. */
export const SignedManifestSchema = z
  .object({
    manifest: z.base64(),
    sig: z.base64(),
    key_id: z.string().min(1).max(64),
  })
  .strict();

export type SignedManifest = z.infer<typeof SignedManifestSchema>;
