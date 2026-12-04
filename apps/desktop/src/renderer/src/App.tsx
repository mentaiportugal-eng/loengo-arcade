import { useEffect, useState } from "react";

import type { AppInfo, AuthUser } from "@anhara/core";
import { ApiStatus } from "@anhara/ui";

import { api } from "./api";
import { GameView } from "./GameView";
import { LibraryView } from "./LibraryView";
import { LoginView } from "./LoginView";
import { StoreView } from "./StoreView";
import { UpdaterBar } from "./UpdaterBar";
import { useLauncher } from "./useLauncher";

type View = { name: "store" } | { name: "library" } | { name: "game"; slug: string; from: "store" | "library" };

export function App() {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [appInfo, setAppInfo] = useState<AppInfo | null>(null);

  useEffect(() => {
    void Promise.all([window.anhara.auth.restore(), window.anhara.getAppInfo()]).then(([restored, info]) => {
      setUser(restored);
      setAppInfo(info);
      setReady(true);
    });
  }, []);

  if (!ready || !appInfo) return <p>A iniciar…</p>;
  if (!user) return <LoginView onAuthenticated={setUser} />;
  return <Shell user={user} appInfo={appInfo} onLogout={() => setUser(null)} />;
}

function Shell({ user, appInfo, onLogout }: { user: AuthUser; appInfo: AppInfo; onLogout: () => void }) {
  const [view, setView] = useState<View>({ name: "store" });
  const launcher = useLauncher();

  return (
    <div className="app">
      <header className="topbar">
        <strong>AnharaArcade</strong>
        <nav>
          <button type="button" aria-pressed={view.name === "store"} onClick={() => setView({ name: "store" })}>
            Loja
          </button>
          <button type="button" aria-pressed={view.name === "library"} onClick={() => setView({ name: "library" })}>
            Biblioteca
          </button>
        </nav>
        <span className="account">
          {user.display_name}{" "}
          <button
            type="button"
            onClick={async () => {
              await window.anhara.auth.logout();
              onLogout();
            }}
          >
            Sair
          </button>
        </span>
      </header>
      <main>
        {view.name === "store" && <StoreView onOpen={(slug) => setView({ name: "game", slug, from: "store" })} />}
        {view.name === "library" && (
          <LibraryView launcher={launcher} onOpen={(slug) => setView({ name: "game", slug, from: "library" })} />
        )}
        {view.name === "game" && (
          <GameView slug={view.slug} appInfo={appInfo} launcher={launcher} onBack={() => setView(view.from === "store" ? { name: "store" } : { name: "library" })} />
        )}
      </main>
      <footer>
        <ApiStatus client={api} /> · v{appInfo.appVersion} · {appInfo.platform}/{appInfo.arch} · <UpdaterBar />
      </footer>
    </div>
  );
}
