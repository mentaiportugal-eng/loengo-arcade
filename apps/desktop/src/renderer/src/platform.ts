import type { PlatformAdapter } from "@anhara/core";

/** Implementação desktop do PlatformAdapter: delega no main process via window.anhara. */
export const desktopPlatform: PlatformAdapter = {
  kind: "desktop",
  openExternal: (url) => window.anhara.openExternal(url),
  desktop: {
    getAppInfo: () => window.anhara.getAppInfo(),
  },
};
