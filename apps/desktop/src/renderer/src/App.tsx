import { useEffect, useState } from "react";

import { createApiClient } from "@anhara/api-client";
import type { AppInfo } from "@anhara/core";
import { ApiStatus } from "@anhara/ui";

import { desktopPlatform } from "./platform";

const api = createApiClient(import.meta.env.VITE_API_URL ?? "http://localhost:8000");

export function App() {
  const [info, setInfo] = useState<AppInfo | null>(null);

  useEffect(() => {
    void desktopPlatform.desktop?.getAppInfo().then(setInfo);
  }, []);

  return (
    <main>
      <h1>AnharaArcade Launcher</h1>
      <p>Cliente: {desktopPlatform.kind}</p>
      {info && (
        <p>
          v{info.appVersion} · Electron {info.electronVersion} · {info.platform}/{info.arch}
        </p>
      )}
      <ApiStatus client={api} />
    </main>
  );
}
