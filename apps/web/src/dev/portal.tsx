/**
 * Portal de criadores e admin (páginas partilhadas com o launcher, em @loengo/ui): aqui a web
 * fornece a conta, a navegação (react-router), o ecrã de login e o título da página.
 */
import { useMemo, type ReactNode } from "react";
import { useLocation, useNavigate, useParams } from "react-router";

import { DevGamePage, PortalProvider, setPortalClient, type PortalEnv, type PortalNavState } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "../pages/AuthPages";
import { usePrivatePage } from "../seo";

setPortalClient(api);

export function WebPortalProvider({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const env = useMemo<PortalEnv>(
    () => ({
      user,
      ready,
      pathname: location.pathname,
      navigate: (to, state) => void navigate(to, state ? { state } : undefined),
      navState: (location.state as PortalNavState | null) ?? null,
      LoginRequired,
      usePageTitle: usePrivatePage,
      docsHref: "/dev/docs",
    }),
    [user, ready, location.pathname, location.state, navigate],
  );
  return <PortalProvider env={env}>{children}</PortalProvider>;
}

/** /dev/games/:id */
export function DevGameRoute() {
  const { id = "" } = useParams();
  return <DevGamePage key={id} id={id} />;
}
