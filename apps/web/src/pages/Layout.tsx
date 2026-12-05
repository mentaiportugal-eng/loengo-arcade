import { useMemo } from "react";
import { Link, Outlet, useLocation, useNavigate, useSearchParams } from "react-router";

import { formatTotalPlaytime } from "@loengo/core";
import {
  ActivityFeed,
  AppShell,
  EMPTY_INSTALLED,
  EMPTY_RUNNING,
  HubProvider,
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
  Panel,
  ProfileCard,
  RuntimeProvider,
  SidebarBrand,
  TrendingList,
  usePlaytime,
  useHub,
  type LinkRenderer,
  type LoengoRuntime,
} from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LAUNCHER_DOWNLOAD_URL } from "../config";
import { AuthModal, authHref } from "./AuthPages";

const renderLink: LinkRenderer = ({ to, className, children }) => (
  <Link to={to} className={className}>
    {children}
  </Link>
);

export function Layout() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  // Runtime "web": jogos Web abrem na rota /play (iframe sandbox); nada é instalado.
  const runtime = useMemo<LoengoRuntime>(
    () => ({
      kind: "web",
      installed: EMPTY_INSTALLED,
      progress: {},
      running: EMPTY_RUNNING,
      playWeb: (slug) => navigate(`/play/${slug}`),
      launcherDownloadUrl: LAUNCHER_DOWNLOAD_URL,
    }),
    [navigate],
  );

  return (
    <RuntimeProvider runtime={runtime}>
      <LinkProvider value={renderLink}>
        <HubProvider client={api}>
          {/* Atividade e "Mais jogados" só no início: nas outras páginas o conteúdo fica com o espaço todo. */}
          <AppShell sidebar={<Sidebar />} aside={pathname === "/" ? <Aside /> : undefined}>
            <Outlet />
          </AppShell>
          <AuthModal />
        </HubProvider>
      </LinkProvider>
    </RuntimeProvider>
  );
}

function Sidebar() {
  const { user, ready, logout } = useAuth();
  const location = useLocation();
  const { pathname } = location;
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const is = (prefix: string) => (prefix === "/" ? pathname === "/" || pathname.startsWith("/games") : pathname.startsWith(prefix));
  const sandbox = pathname === "/" && params.get("platform") === "web";

  return (
    <>
      <SidebarBrand />
      <NavSection
        items={[
          { to: "/", label: "Jogos", icon: <IconHub />, active: is("/") && !sandbox },
          { to: "/library", label: "Biblioteca", icon: <IconLibrary />, active: is("/library") },
          ...(user ? [{ to: "/playtime", label: "Tempo de jogo", icon: <IconClock />, active: is("/playtime") }] : []),
          { to: "/studios", label: "Estúdios", icon: <IconStudio />, active: is("/studios") },
          { to: "/community", label: "Comunidade", icon: <IconCommunity />, active: is("/community") },
          ...(user ? [{ to: "/dev", label: "Criadores", icon: <IconCode />, active: is("/dev") }] : []),
          ...(user?.role === "admin"
            ? [{ to: "/admin/review", label: "Admin", icon: <IconShield />, active: is("/admin") }]
            : []),
        ]}
      />
      <NavSection
        className="baga-quick"
        label="Atalhos"
        items={[
          { to: "/launcher", label: "Loengo Launcher", icon: <IconMonitor />, active: is("/launcher") },
          { to: "/?platform=web", label: "Só browser", icon: <IconSandbox />, active: sandbox },
          { to: "/launcher#downloads", label: "Downloads", icon: <IconDownload />, active: false },
        ]}
      />
      <div className="baga-sidebar-footer">
        {!ready ? null : user ? (
          <ProfileCard name={user.display_name} status={<PlayedHours />}>
            <button
              type="button"
              className="btn-ghost btn-sm btn-block"
              onClick={async () => {
                await logout();
                navigate("/");
              }}
            >
              <IconLogout width={14} height={14} /> Sair
            </button>
          </ProfileCard>
        ) : (
          <div className="baga-profile">
            <span className="subtle">Entra para guardar jogos e comprar.</span>
            <Link to={authHref(location, "login")} className="btn btn-primary btn-block">
              Entrar
            </Link>
            <Link to={authHref(location, "register")} className="btn btn-ghost btn-block">
              Criar conta
            </Link>
          </div>
        )}
      </div>
    </>
  );
}

/** Horas jogadas no cartão de perfil, como numa consola. */
function PlayedHours() {
  const { data } = usePlaytime(api, { days: 1 });
  if (!data) return <>Ligado · Web Hub</>;
  return <>{data.total_s > 0 ? `${formatTotalPlaytime(data.total_s)} de jogo` : "Ainda sem tempo de jogo"}</>;
}

function Aside() {
  const { hub, error } = useHub();
  return (
    <>
      <Panel title="Atividade recente">
        {hub ? <ActivityFeed items={hub.activity.slice(0, 6)} /> : <p className="subtle">{error ? "Indisponível." : "A carregar…"}</p>}
      </Panel>
      <Panel title="Mais jogados">{hub ? <TrendingList hub={hub} /> : <p className="subtle">A carregar…</p>}</Panel>
    </>
  );
}
