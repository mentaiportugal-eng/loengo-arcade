interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** JSON {key_id: base64 da chave pública Ed25519}. Ver apps/api/scripts/gen_signing_key.py */
  readonly MAIN_VITE_TRUSTED_MANIFEST_KEYS?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
