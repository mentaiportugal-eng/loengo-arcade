import { useCallback, useEffect, useMemo, useState } from "react";

import { formatTotalPlaytime, type AppInfo, type AuthUser } from "@loengo/core";
import {
  ActivityFeed,
  AdminGameLoginPage,
  AdminReviewPage,
  ApiStatus,
  AppLink,
  AppShell,
  CommunityPage,
  DevGamePage,
  DevHomePage,
  HubPage,
  HubProvider,
  IconBack,
  IconClock,
  IconCode,
  IconCommunity,
  IconDownload,
  IconHub,
  IconLibrary,
  IconLogout,
  IconMonitor,
  IconSandbox,
  IconShield,
  IconStudio,
  LinkProvider,
  NavSection,
  PlaytimePage,
  Panel,
  parseHubQuery,
  PortalProvider,
  ProfileCard,
  RuntimeProvider,
  setPortalClient,
  StudiosPage,
  TrendingList,
  usePlaytime,
  useHub,
  type HubQuery,
  type InstalledGame as RuntimeInstalled,
  type LinkRenderer,
  type LoengoRuntime,
  type PortalEnv,
  type PortalNavState,
} from "@loengo/ui";

import { api, describeError } from "./api";
import { DownloadsView } from "./DownloadsView";
import { GameView } from "./GameView";
import { LauncherView } from "./LauncherView";
import { LibraryView } from "./LibraryView";
import { AuthModal, type AuthMode } from "./AuthModal";
import { WindowFrame } from "./TitleBar";
import { useLauncher } from "./useLauncher";

// Portal de criadores e admin (páginas partilhadas com a web): pedidos com o Bearer do launcher.
setPortalClient(api);

/** Site do Loengo (documentação para estúdios, que abre no browser). */
const WEB_URL = (import.meta.env.VITE_WEB_URL ?? "https://loengo.app").replace(/\/+$/, "");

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
  // Como na web: abre sempre nos jogos; entrar é um popup (links "/login") e só é pedido para o que
  // precisa de conta (biblioteca, tempo de jogo, instalar, comprar).
  return <Shell user={user} appInfo={appInfo} onUser={setUser} />;
}

/**
 * Navegação por caminhos (os mesmos da web): "/", "/library", "/games/<slug>", ...
 * O launcher não tem barra de endereço: um histórico simples em memória basta.
 */
function useNavigation() {
  const [stack, setStack] = useState<string[]>(["/"]);
  // Estado da última navegação (ex.: aviso do portal ao criar um jogo); limpo na seguinte.
  const [state, setState] = useState<PortalNavState | null>(null);
  const path = stack[stack.length - 1]!;
  const navigate = useCallback((to: string, replace = false, next: PortalNavState | null = null) => {
    setState(next);
    setStack((s) => (replace ? [...s.slice(0, -1), to] : s[s.length - 1] === to ? s : [...s.slice(-30), to]));
  }, []);
  const back = useCallback(() => setStack((s) => (s.length > 1 ? s.slice(0, -1) : s)), []);
  const url = new URL(path, "loengo://app");
  return { path, pathname: url.pathname, params: url.searchParams, state, canGoBack: stack.length > 1, navigate, back };
}

function Shell({ user, appInfo, onUser }: { user: AuthUser | null; appInfo: AppInfo; onUser: (user: AuthUser | null) => void }) {
  const nav = useNavigation();
  const launcher = useLauncher();
  const [notice, setNotice] = useState<string | null>(null);
  /** Popup de entrar / criar conta (os links "/login" e "/register" abrem-no). */
  const [authMode, setAuthMode] = useState<AuthMode | null>(null);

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
          if (/^https:\/\//.test(to)) void window.loengo.openExternal(to);
          else if (to === "/login" || to === "/register") setAuthMode(to === "/login" ? "login" : "register");
          else nav.navigate(to);
        }}
      >
        {children}
      </a>
    ),
    [nav, setAuthMode],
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
    content = <GameView key={slug} slug={slug} appInfo={appInfo} launcher={launcher} signedIn={Boolean(user)} />;
  } else if (nav.pathname === "/library") {
    content = user ? <LibraryView launcher={launcher} /> : <SignInPrompt text="Entra para veres os teus jogos e o que instalaste." />;
  } else if (nav.pathname === "/playtime") {
    content = user ? <PlaytimePage client={api} /> : <SignInPrompt text="Entra para veres o teu tempo de jogo." />;
  } else if (nav.pathname === "/studios") {
    content = <StudiosPage client={api} selected={nav.params.get("studio")} />;
  } else if (nav.pathname === "/community") {
    content = <CommunityPage />;
  } else if (nav.pathname === "/downloads") {
    content = <DownloadsView launcher={launcher} />;
  } else if (nav.pathname === "/launcher") {
    content = <LauncherView appInfo={appInfo} />;
  } else if (nav.pathname === "/dev") {
    content = <DevHomePage />;
  } else if (nav.pathname.startsWith("/dev/games/")) {
    const id = decodeURIComponent(nav.pathname.slice("/dev/games/".length));
    content = <DevGamePage key={id} id={id} />;
  } else if (nav.pathname === "/admin/review") {
    content = <AdminReviewPage />;
  } else if (nav.pathname === "/admin/login") {
    content = <AdminGameLoginPage />;
  } else {
    content = <HubPage client={api} query={hubQuery} onQuery={onQuery} />;
  }

  const portal = useMemo<PortalEnv>(
    () => ({
      user,
      ready: true,
      pathname: nav.pathname,
      navigate: (to, state) => nav.navigate(to, false, state ?? null),
      navState: nav.state,
      LoginRequired: ({ message }) => <SignInPrompt text={message ?? "Entra na tua conta para continuar."} />,
      usePageTitle: noTitle,
      docsHref: `${WEB_URL}/dev/docs`,
    }),
    [user, nav],
  );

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
                      ...(user
                        ? [{ to: "/dev", label: "Criadores", icon: <IconCode />, active: nav.pathname.startsWith("/dev") }]
                        : []),
                      ...(user?.role === "admin"
                        ? [{ to: "/admin/review", label: "Admin", icon: <IconShield />, active: nav.pathname.startsWith("/admin") }]
                        : []),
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
                    {user ? (
                      <ProfileCard name={user.display_name} status={<PlayedHours />}>
                        <button
                          type="button"
                          className="btn-ghost btn-sm btn-block"
                          onClick={async () => {
                            await window.loengo.auth.logout();
                            onUser(null);
                            nav.navigate("/");
                          }}
                        >
                          <IconLogout width={14} height={14} /> Sair
                        </button>
                      </ProfileCard>
                    ) : (
                      <div className="baga-profile baga-profile--guest">
                        <span className="subtle">Entra para guardar jogos, instalar e comprar.</span>
                        <AppLink to="/login" className="btn btn-primary btn-block">
                          Entrar
                        </AppLink>
                        <AppLink to="/register" className="btn btn-ghost btn-block">
                          Criar conta
                        </AppLink>
                      </div>
                    )}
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
              <PortalProvider env={portal}>{content}</PortalProvider>
            </AppShell>
            <AuthModal
              mode={user ? null : authMode}
              onClose={() => setAuthMode(null)}
              onAuthenticated={(signedIn) => {
                onUser(signedIn);
                setAuthMode(null);
              }}
            />
          </HubProvider>
        </LinkProvider>
      </RuntimeProvider>
    </WindowFrame>
  );
}

/** No launcher o título da janela vem da secção (sectionTitle), não da página. */
function noTitle(): void {}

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
  if (pathname.startsWith("/dev")) return "Criadores";
  if (pathname.startsWith("/admin")) return "Administração";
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


/** Páginas que precisam de conta, sem sessão: explica e leva ao login. */
function SignInPrompt({ text }: { text: string }) {
  return (
    <div className="baga-empty signin-prompt">
      <p>{text}</p>
      <AppLink to="/login" className="btn btn-primary">
        Entrar
      </AppLink>
    </div>
  );
}
