import type { PlatformAdapter } from "@loengo/core";

/** Implementação desktop do PlatformAdapter: delega no main process via window.loengo. */
export const desktopPlatform: PlatformAdapter = {
  kind: "desktop",
  openExternal: (url) => window.loengo.openExternal(url),
  desktop: {
    getAppInfo: () => window.loengo.getAppInfo(),
  },
};
