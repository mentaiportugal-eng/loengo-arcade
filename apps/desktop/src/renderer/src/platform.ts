import type { PlatformAdapter } from "@anhara/core";

/** Implementação desktop: delega no main process via window.anhara (preload). */
export const desktopPlatform: PlatformAdapter = {
  kind: "desktop",
  openExternal: (url) => window.anhara.openExternal(url),
  desktop: {
    getAppInfo: () => window.anhara.getAppInfo(),
  },
};
