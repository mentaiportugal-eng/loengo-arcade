import { useCallback, useEffect, useMemo, useState } from "react";

import { formatTotalPlaytime, type AppInfo, type AuthUser } from "@loengo/core";
import {
  ActivityFeed,
  ApiStatus,
  AppLink,
  AppShell,
  CommunityPage,
  HubPage,
  HubProvider,
  IconBack,
  IconClock,
  IconCommunity,
  IconDownload,
  IconHub,
  IconLibrary,
  IconLogout,
  IconMonitor,
  IconSandbox,
  IconStudio,
  LinkProvider,
  NavSection,
  PlaytimePage,
  Panel,
  parseHubQuery,
  ProfileCard,
  RuntimeProvider,
  StudiosPage,
  TrendingList,
  usePlaytime,
  useHub,
  type HubQuery,
  type InstalledGame as RuntimeInstalled,
  type LinkRenderer,
  type LoengoRuntime,
} from "@loengo/ui";

import { api, describeError } from "./api";
import { DownloadsView } from "./DownloadsView";
import { GameView } from "./GameView";
import { LauncherView } from "./LauncherView";
import { LibraryView } from "./LibraryView";
import { LoginView } from "./LoginView";
import { WindowFrame } from "./TitleBar";
import { useLauncher } from "./useLauncher";

export function App() {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [appInfo, setAppInfo] = useState<AppInfo | null>(null);

  useEffect(() => {
    void Promise.all([window.loengo.auth.restore(), window.loengo.getAppInfo()]).then(([restored, info]) => {
      setUser(restored);
      setAppInfo(info);
      setReady(true);
    });
  }, []);

  if (!ready || !appInfo) {
    return (
      <WindowFrame>
        <p className="baga-empty">A iniciar o Loengo Launcher…</p>
      </WindowFrame>
    );
  }
  if (!user) {
    return (
      <WindowFrame title="Entrar">
        <LoginView onAuthenticated={setUser} />
      </WindowFrame>
    );
  }
  return <Shell user={user} appInfo={appInfo} onLogout={() => setUser(null)} />;
}

/**
 * Navegação por caminhos (os mesmos da web): "/", "/library", "/games/<slug>", ...
 * O launcher não tem barra de endereço: um histórico simples em memória basta.
 */
function useNavigation() {
  const [stack, setStack] = useState<string[]>(["/"]);
  const path = stack[stack.length - 1]!;
  const navigate = useCallback((to: string, replace = false) => {
    setStack((s) => (replace ? [...s.slice(0, -1), to] : s[s.length - 1] === to ? s : [...s.slice(-30), to]));
  }, []);
  const back = useCallback(() => setStack((s) => (s.length > 1 ? s.slice(0, -1) : s)), []);
  const url = new URL(path, "loengo://app");
  return { path, pathname: url.pathname, params: url.searchParams, canGoBack: stack.length > 1, navigate, back };
}

function Shell({ user, appInfo, onLogout }: { user: AuthUser; appInfo: AppInfo; onLogout: () => void }) {
  const nav = useNavigation();
  const launcher = useLauncher();
  const [notice, setNotice] = useState<string | null>(null);

  const report = useCallback((outcome: { ok: boolean; error?: string } | void) => {
    if (outcome && !outcome.ok) setNotice(describeError(outcome.error ?? "unknown"));
  }, []);

  // Runtime "desktop": tudo passa pelo main process (IPC validado); o renderer só envia slugs/ids.
  const runtime = useMemo<LoengoRuntime>(() => {
    const installed = new Map<string, RuntimeInstalled>(
      launcher.installed.map((g) => [
        g.gameId,
        // Instalado ⇒ cada ficheiro passou na verificação SHA-256 contra o manifesto assinado.
        { gameId: g.gameId, version: g.version, channel: g.channel, verified: true },
      ]),
    );
    const running = new Set(
      Object.entries(launcher.runState)
        .filter(([, s]) => s === "starting" || s === "running")
        .map(([id]) => id),
    );
    return {
      kind: "desktop",
      installed,
      progress: launcher.progress,
      running,
      playWeb: async (slug) => report(await window.loengo.games.playWeb(slug)),
      install: async (slug) => {
        setNotice(null);
        await window.loengo.games.install(slug); // erros chegam pelo evento install-finished
      },
      launch: async (gameId) => report(await window.loengo.games.launch(gameId)),
      stop: async (gameId) => report(await window.loengo.games.stop(gameId)),
    };
  }, [launcher.installed, launcher.progress, launcher.runState, report]);

  const renderLink = useCallback<LinkRenderer>(
    // <a> com o clique intercetado: mesmo aspeto que na web. Abrir em nova janela está bloqueado
    // no main process (setWindowOpenHandler → deny), e a navegação para fora de app:// também.
    ({ to, className, children }) => (
      <a
        href={to}
        className={className}
        onClick={(event) => {
          event.preventDefault();
          nav.navigate(to);
        }}
      >
        {children}
      </a>
    ),
    [nav],
  );

  const hubQuery = parseHubQuery(nav.params);
  const onQuery = (next: HubQuery) => {
    const params = new URLSearchParams();
    if (next.q) params.set("q", next.q);
    if (next.platform) params.set("platform", next.platform);
    if (next.mode === "desktop") params.set("mode", "desktop");
    const qs = params.toString();
    nav.navigate(qs ? `/?${qs}` : "/", true);
  };

  let content;
  if (nav.pathname.startsWith("/games/")) {
    const slug = decodeURIComponent(nav.pathname.slice("/games/".length));
    content = <GameView key={slug} slug={slug} appInfo={appInfo} launcher={launcher} />;
  } else if (nav.pathname === "/library") {
    content = <LibraryView launcher={launcher} />;
  } else if (nav.pathname === "/playtime") {
    content = <PlaytimePage client={api} />;
  } else if (nav.pathname === "/studios") {
    content = <StudiosPage client={api} selected={nav.params.get("studio")} />;
  } else if (nav.pathname === "/community") {
    content = <CommunityPage />;
  } else if (nav.pathname === "/downloads") {
    content = <DownloadsView launcher={launcher} />;
  } else if (nav.pathname === "/launcher") {
    content = <LauncherView appInfo={appInfo} />;
  } else {
    content = <HubPage client={api} query={hubQuery} onQuery={onQuery} />;
  }

  const is = (p: string) => nav.pathname === p;
  const sandbox = is("/") && hubQuery.platform === "web";
  const downloads = Object.keys(launcher.progress).length;

  const back = (
    <button type="button" className="titlebar-nav" aria-label="Voltar" title="Voltar" disabled={!nav.canGoBack} onClick={nav.back}>
      <IconBack width={16} height={16} />
    </button>
  );

  return (
    <WindowFrame title={sectionTitle(nav.pathname, sandbox)} controls={back}>
      <RuntimeProvider runtime={runtime}>
        <LinkProvider value={renderLink}>
          <HubProvider client={api}>
            <AppShell
              sidebar={
                <>
                  <NavSection
                    items={[
                      {
                        to: "/",
                        label: "Jogos",
                        icon: <IconHub />,
                        active: (is("/") && !sandbox) || nav.pathname.startsWith("/games/"),
                      },
                      { to: "/library", label: "Biblioteca", icon: <IconLibrary />, active: is("/library") },
                      { to: "/playtime", label: "Tempo de jogo", icon: <IconClock />, active: is("/playtime") },
                      { to: "/studios", label: "Estúdios", icon: <IconStudio />, active: is("/studios") },
                      { to: "/community", label: "Comunidade", icon: <IconCommunity />, active: is("/community") },
                    ]}
                  />
                  <NavSection
                    className="baga-quick"
                    label="Atalhos"
                    items={[
                      { to: "/launcher", label: "Loengo Launcher", icon: <IconMonitor />, active: is("/launcher"), dot: "on" },
                      { to: "/?platform=web", label: "Só browser", icon: <IconSandbox />, active: sandbox },
                      {
                        to: "/downloads",
                        label: downloads ? `Downloads (${downloads})` : "Downloads",
                        icon: <IconDownload />,
                        active: is("/downloads"),
                      },
                    ]}
                  />
                  <div className="baga-sidebar-footer">
                    <ProfileCard name={user.display_name} status={<PlayedHours />}>
                      <button
                        type="button"
                        className="btn-ghost btn-sm btn-block"
                        onClick={async () => {
                          await window.loengo.auth.logout();
                          onLogout();
                        }}
                      >
                        <IconLogout width={14} height={14} /> Sair
                      </button>
                    </ProfileCard>
                  </div>
                </>
              }
              // Atividade, "Mais jogados" e o estado do computador só no início.
              aside={nav.pathname === "/" ? <Aside appInfo={appInfo} downloads={downloads} installed={launcher.installed.length} /> : undefined}
            >
              {notice && (
                <p role="alert" className="notice">
                  {notice}{" "}
                  <button type="button" className="link" onClick={() => setNotice(null)}>
                    fechar
                  </button>
                </p>
              )}
              {content}
            </AppShell>
          </HubProvider>
        </LinkProvider>
      </RuntimeProvider>
    </WindowFrame>
  );
}

const SECTION_TITLES: Record<string, string> = {
  "/": "Jogos",
  "/library": "Biblioteca",
  "/playtime": "Tempo de jogo",
  "/studios": "Estúdios",
  "/community": "Comunidade",
  "/downloads": "Downloads",
  "/launcher": "Loengo Launcher",
};

function sectionTitle(pathname: string, sandbox: boolean): string {
  if (sandbox) return "Só browser";
  if (pathname.startsWith("/games/")) return "Detalhes do jogo";
  return SECTION_TITLES[pathname] ?? "";
}

/** Horas jogadas no cartão de perfil, como numa consola. */
function PlayedHours() {
  const { data } = usePlaytime(api, { days: 1 });
  if (!data) return <>Loengo Launcher</>;
  return <>{data.total_s > 0 ? `${formatTotalPlaytime(data.total_s)} de jogo` : "Ainda sem tempo de jogo"}</>;
}

function Aside({
  appInfo,
  downloads,
  installed,
}: {
  appInfo: AppInfo;
  downloads: number;
  installed: number;
}) {
  const { hub, error } = useHub();
  return (
    <>
      <Panel title="Atividade recente">
        {hub ? <ActivityFeed items={hub.activity.slice(0, 6)} /> : <p className="subtle">{error ? "Indisponível." : "A carregar…"}</p>}
      </Panel>
      <Panel title="Mais jogados">{hub ? <TrendingList hub={hub} /> : <p className="subtle">A carregar…</p>}</Panel>
      <Panel title="Este computador">
        <dl className="telemetry">
          <div>
            <dt>Launcher</dt>
            <dd>
              v{appInfo.appVersion} · {appInfo.platform}/{appInfo.arch}
            </dd>
          </div>
          <div>
            <dt>Instalados</dt>
            <dd>{installed}</dd>
          </div>
          <div>
            <dt>Downloads</dt>
            <dd>{downloads}</dd>
          </div>
        </dl>
        <div className="footer-status">
          <ApiStatus client={api} />
          {/* O controlo das atualizações vive numa só página (Loengo Launcher). */}
          <AppLink to="/launcher">Atualizações do launcher</AppLink>
        </div>
      </Panel>
    </>
  );
}

