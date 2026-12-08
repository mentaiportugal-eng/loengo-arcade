/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** Opcional: origem canónica do site (ex.: https://loengo.app). Sem valor: a origem atual. */
  readonly VITE_SITE_URL?: string;
  /** Opcional: ID do cliente OAuth da Google (botão "Continuar com Google"). */
  readonly VITE_GOOGLE_CLIENT_ID?: string;
  /** Opcional: erros do browser para o Sentry. */
  readonly VITE_SENTRY_DSN?: string;
  readonly VITE_APP_VERSION?: string;
}
