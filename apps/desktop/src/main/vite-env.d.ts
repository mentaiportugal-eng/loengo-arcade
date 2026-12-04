interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** JSON {key_id: base64 da chave pública Ed25519}. Ver apps/api/scripts/gen_signing_key.py */
  readonly MAIN_VITE_TRUSTED_MANIFEST_KEYS?: string;
  /** "github:<dono>/<repo>" ou URL https de um feed genérico. Sem valor: sem auto-update. */
  readonly MAIN_VITE_UPDATE_FEED?: string;
  /** JSON {key_id: base64 Ed25519} das chaves que assinam as declarações de atualização. */
  readonly MAIN_VITE_UPDATE_KEYS?: string;
  /** Opcional: erros e crashes do launcher para o Sentry. */
  readonly MAIN_VITE_SENTRY_DSN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
