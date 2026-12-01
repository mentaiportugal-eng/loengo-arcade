/// <reference types="vite/client" />
import type { AnharaDesktopApi } from "@anhara/core/ipc";

declare global {
  interface ImportMetaEnv {
    readonly VITE_API_URL?: string;
  }

  interface Window {
    readonly anhara: AnharaDesktopApi;
  }
}
