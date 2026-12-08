/// <reference types="vite/client" />
import type { LoengoDesktopApi } from "@loengo/core/ipc";

declare global {
  interface ImportMetaEnv {
    readonly VITE_API_URL?: string;
    /** Site do Loengo (documentação para estúdios). Por omissão, https://loengo.app. */
    readonly VITE_WEB_URL?: string;
  }

  interface Window {
    readonly loengo: LoengoDesktopApi;
  }
}
