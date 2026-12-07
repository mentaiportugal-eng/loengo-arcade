/**
 * Páginas partilhadas entre a web e o launcher. Cada app fornece:
 * - o cliente da API (com o seu Bearer),
 * - o estado de navegação (URL na web, estado React no launcher),
 * - o runtime (ações de jogar/instalar) e o renderizador de links.
 */
import { createContext, useContext, useEffect, useState, type DependencyList, type ReactNode } from "react";

import type { ApiClient, Schemas } from "@loengo/api-client";

import { GameGrid, GameGridSkeleton } from "./GameCard";
import { GameSearch } from "./GameSearch";
import { ActivityFeed, FeaturedCarousel, FeaturedHero, plural } from "./Hub";
import { IconCheck, IconMonitor } from "./icons";
import { AppLink, useRuntime } from "./runtime";
import { ModeSwitch, Panel, PlatformTabs, type HubMode, type PlatformFilter } from "./Shell";

type Hub = Schemas["HubOut"];

// ---------- Dados ----------

type Load<T> = { status: "loading" } | { status: "ok"; data: T } | { status: "error" };

/** Carregamento com cancelamento; mantém os dados anteriores enquanto recarrega. */
export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, deps: DependencyList): Load<T> {
  const [state, setState] = useState<Load<T>>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(
      (data) => !controller.signal.aborted && setState({ status: "ok", data }),
      () => !controller.signal.aborted && setState({ status: "error" }),
    );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

type HubState = { hub: Hub | null; error: boolean };
const HubContext = createContext<HubState>({ hub: null, error: false });
const HUB_REFRESH_MS = 60_000;

/** Destaque, em alta e atividade: partilhado entre o conteúdo e a coluna direita. */
export function HubProvider({ client, children }: { client: ApiClient; children: ReactNode }) {
  const [state, setState] = useState<HubState>({ hub: null, error: false });
  useEffect(() => {
    let alive = true;
    const load = () =>
      client.GET("/v1/hub").then(
        ({ data }) => alive && setState((prev) => ({ hub: data ?? prev.hub, error: !data })),
        () => alive && setState((prev) => ({ ...prev, error: true })),
      );
    void load();
    const timer = setInterval(load, HUB_REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [client]);
  return <HubContext.Provider value={state}>{children}</HubContext.Provider>;
}

export const useHub = () => useContext(HubContext);

// ---------- Jogos ----------

export interface HubQuery {
  q: string;
  platform: PlatformFilter;
  mode: HubMode;
}

export function parseHubQuery(params: URLSearchParams): HubQuery {
  const p = params.get("platform");
  return {
    q: params.get("q") ?? "",
    platform: p === "web" || p === "desktop" || p === "mobile" ? p : "",
    mode: params.get("mode") === "desktop" ? "desktop" : "web",
  };
}

/** Jogos: pesquisa, filtros, alternador Web Hub / Desktop Launcher, destaque e catálogo. */
export function HubPage({
  client,
  query,
  onQuery,
  top,
}: {
  client: ApiClient;
  query: HubQuery;
  onQuery: (next: HubQuery) => void;
  /** Conteúdo extra no topo (ex.: downloads em curso no launcher). */
  top?: ReactNode;
}) {
  const { hub } = useHub();
  const runtime = useRuntime();
  const { q, platform, mode } = query;
  const games = useLoad(
    async (signal) => {
      const { data } = await client.GET("/v1/games", {
        params: { query: { q: q || undefined, platform: platform || undefined, limit: 48 } },
        signal,
      });
      if (!data) throw new Error("catalog");
      return data;
    },
    [client, q, platform],
  );
  const browsing = !q && !platform;

  return (
    <>
      <div className="baga-topbar">
        <GameSearch client={client} value={q} onSubmit={(value) => onQuery({ ...query, q: value })} />
        <div className="baga-topbar-end">
          <ModeSwitch
            value={mode}
            // Desktop Launcher: foca os jogos Desktop (instalar/estado); Web Hub: todo o catálogo.
            onChange={(m) => onQuery({ ...query, mode: m, platform: m === "desktop" ? "desktop" : "" })}
          />
        </div>
      </div>

      {mode === "desktop" && runtime.kind === "web" && <LauncherBanner />}
      {top}
      {browsing &&
        hub &&
        // API antiga (sem "latest"): mantém o destaque único.
        (hub.latest?.length ? (
          <FeaturedCarousel games={hub.latest} />
        ) : (
          hub.featured && <FeaturedHero game={hub.featured} />
        ))}

      <section className="baga-section">
        <div className="baga-section-head">
          <h2>{q ? `Resultados para “${q}”` : "Todos os jogos"}</h2>
          {games.status === "ok" && <span className="subtle">{plural(games.data.total, "jogo", "jogos")}</span>}
        </div>
        {/* Os filtros ficam colados à grelha que filtram. */}
        <PlatformTabs
          value={platform}
          onChange={(p) => onQuery({ ...query, platform: p, mode: p === "desktop" ? mode : "web" })}
        />
        {games.status === "loading" && <GameGridSkeleton />}
        {games.status === "error" && <p role="alert">Não foi possível carregar o catálogo.</p>}
        {games.status === "ok" && (
          <GameGrid
            games={games.data.items}
            empty={
              q || platform ? (
                <>
                  Nenhum jogo {q ? <>para “{q}”</> : "nesta plataforma"}.{" "}
                  <button type="button" className="link" onClick={() => onQuery({ ...query, q: "", platform: "" })}>
                    Ver todos os jogos
                  </button>
                </>
              ) : (
                "Ainda não há jogos publicados."
              )
            }
          />
        )}
      </section>
    </>
  );
}

function LauncherBanner() {
  const { launcherDownloadUrl } = useRuntime();
  return (
    <div className="launcher-banner">
      <div>
        <strong>
          <IconMonitor width={16} height={16} /> Modo Desktop Launcher
        </strong>
        <p className="muted">
          Os jogos Desktop instalam-se pelo Loengo Launcher: download retomável, SHA-256 verificado em cada ficheiro e
          assinatura do estúdio confirmada.
        </p>
      </div>
      {launcherDownloadUrl ? (
        <AppLink className="btn btn-primary" to={launcherDownloadUrl}>
          Baixar o Launcher
        </AppLink>
      ) : (
        <AppLink className="btn" to="/launcher">
          Sobre o Launcher
        </AppLink>
      )}
    </div>
  );
}

// ---------- Estúdios ----------

export function StudiosPage({
  client,
  selected,
  studioAction,
}: {
  client: ApiClient;
  selected: string | null;
  /** Ação por estúdio (ex.: botão Seguir na web). */
  studioAction?: (studio: { slug: string; name: string }) => ReactNode;
}) {
  const studios = useLoad(
    async (signal) => {
      const { data } = await client.GET("/v1/studios", { signal });
      if (!data) throw new Error("studios");
      return data;
    },
    [client],
  );
  const games = useLoad(
    async (signal) => {
      if (!selected) return null;
      const { data } = await client.GET("/v1/games", { params: { query: { studio: selected, limit: 48 } }, signal });
      if (!data) throw new Error("games");
      return data;
    },
    [client, selected],
  );

  return (
    <>
      <div className="page-head">
        <h1>Estúdios de Angola</h1>
        <span className="subtle">Criadores com jogos publicados no Loengo</span>
      </div>
      {studios.status === "loading" && <p className="muted">A carregar…</p>}
      {studios.status === "error" && <p role="alert">Não foi possível carregar os estúdios.</p>}
      {studios.status === "ok" &&
        (studios.data.length === 0 ? (
          <p className="baga-empty">Ainda não há estúdios com jogos publicados.</p>
        ) : (
          <ul className="studio-list">
            {studios.data.map((s) => (
              <li key={s.slug}>
                <AppLink to={`/studios?studio=${s.slug}`} className={selected === s.slug ? "active" : ""}>
                  <strong>
                    {s.name}{" "}
                    {s.verified && (
                      <span className="studio-verified" title="Estúdio verificado pelo Loengo">
                        <IconCheck width={14} height={14} aria-label="verificado" />
                      </span>
                    )}
                  </strong>
                  <span className="subtle">{plural(s.game_count, "jogo", "jogos")}</span>
                </AppLink>
                {studioAction && <span className="studio-action">{studioAction(s)}</span>}
              </li>
            ))}
          </ul>
        ))}
      {selected && games.status === "ok" && games.data && <GameGrid games={games.data.items} />}
    </>
  );
}

// ---------- Comunidade ----------

/** Comunidade: atividade pública do catálogo. Eventos ainda não existem no backend. */
export function CommunityPage() {
  const { hub, error } = useHub();
  return (
    <>
      <div className="page-head">
        <h1>Comunidade</h1>
      </div>
      <div className="baga-stack">
        <Panel title="Novidades dos estúdios">
          {hub ? <ActivityFeed items={hub.activity} /> : <p className="muted">{error ? "Indisponível." : "A carregar…"}</p>}
        </Panel>
        <Panel title="Eventos">
          <p className="muted">Ainda não há eventos agendados.</p>
        </Panel>
      </div>
    </>
  );
}
