/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** Opcional: erros do browser para o Sentry. */
  readonly VITE_SENTRY_DSN?: string;
  readonly VITE_APP_VERSION?: string;
  /** Opcional: página de download do launcher Desktop. */
  readonly VITE_LAUNCHER_DOWNLOAD_URL?: string;
}
