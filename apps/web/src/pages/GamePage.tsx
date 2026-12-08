import { useEffect, useState, type CSSProperties } from "react";
import { Link, useLocation, useParams } from "react-router";

import type { Schemas } from "@loengo/api-client";
import { detectMobileOs, orderByPreferredOs } from "@loengo/core";
import { coverColors, GameBadges, safeImage, StageArt, GamePlaytimeLine, GameRating, RatingScore, type RatingSummary, IconCheck, IconDownload, IconMonitor, IconPlay, IconStore, useRuntime, Loading } from "@loengo/ui";

import { api } from "../api";
import { FollowButton } from "./FollowButton";
import { useAuth } from "../auth/AuthProvider";
import { NotFoundError, useAsync } from "../hooks/useAsync";
import { BuyPanel, useOwnership } from "./Purchase";
import { SITE_URL, useSeo } from "../seo";
import { authHref } from "./AuthPages";
import { DESKTOP_OS, type DesktopOs } from "../launcherDownload";

type Release = Schemas["GameDetail"]["releases"][number];
type WebRelease = Extract<Release, { platform: "web" }>;
type DesktopRelease = Extract<Release, { platform: "desktop" }>;
type MobileRelease = Extract<Release, { platform: "mobile" }>;

const OS_LABEL: Record<string, string> = {
  windows: "Windows",
  linux: "Linux",
  macos: "macOS",
  android: "Android",
  ios: "iOS",
  any: "Todas",
};
const STORE_LABEL: Record<MobileRelease["store"], string> = {
  google_play: "Google Play",
  app_store: "App Store",
  external: "Download externo",
};

const PLATFORM_LD: Record<Release["platform"], string> = { web: "Web browser", desktop: "PC", mobile: "Mobile" };

/** schema.org VideoGame: nome, estúdio, plataformas, preço (Kwanza) e avaliação. */
function gameJsonLd(game: Schemas["GameDetail"]): object {
  const url = `${SITE_URL}/games/${game.slug}`;
  const ld: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "VideoGame",
    name: game.title,
    url,
    description: game.short_description || game.description,
    inLanguage: "pt",
    author: { "@type": "Organization", name: game.studio.name, url: `${SITE_URL}/studios?studio=${game.studio.slug}` },
    publisher: { "@type": "Organization", name: game.studio.name },
    gamePlatform: [...new Set(game.releases.map((r) => PLATFORM_LD[r.platform]))],
    genre: game.genres.length ? game.genres : undefined,
    keywords: game.tags.length ? game.tags.join(", ") : undefined,
    contentRating: game.age_rating ?? undefined,
    offers: {
      "@type": "Offer",
      url,
      price: (game.price_minor / 100).toFixed(2),
      priceCurrency: game.currency,
      availability: "https://schema.org/InStock",
    },
  };
  const images = [game.banner_url, game.cover_url].filter((u): u is string => Boolean(u));
  if (images.length) ld.image = images;
  if (game.rating.average !== null && game.rating.count > 0) {
    ld.aggregateRating = { "@type": "AggregateRating", ratingValue: game.rating.average, ratingCount: game.rating.count, bestRating: 5, worstRating: 1 };
  }
  return ld;
}

export async function loadGame(slug: string, signal: AbortSignal): Promise<Schemas["GameDetail"]> {
  const { data, response } = await api.GET("/v1/games/{slug}", { params: { path: { slug } }, signal });
  if (response.status === 404 || response.status === 422) throw new NotFoundError(slug);
  if (!data) throw new Error(`HTTP ${response.status}`);
  return data;
}

const COUNT = new Intl.NumberFormat("pt-PT");

/** "120 jogadores · 450 partidas": jogadores com conta e vezes que o jogo foi aberto. */
function PlayCount({ players, plays }: { players: number; plays: number }) {
  if (plays === 0 && players === 0) return null;
  const parts: string[] = [];
  if (players > 0) parts.push(`${COUNT.format(players)} ${players === 1 ? "jogador" : "jogadores"}`);
  if (plays > 0) parts.push(`${COUNT.format(plays)} ${plays === 1 ? "partida" : "partidas"}`);
  return <span className="game-players">{parts.join(" · ")}</span>;
}

export function GamePage() {
  const { slug = "" } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const [rating, setRating] = useState<RatingSummary | null>(null); // depois de eu avaliar
  const state = useAsync((signal) => loadGame(slug, signal), [slug]);
  const paid = state.status === "ok" && state.data.price_minor > 0;
  const { owned, markOwned } = useOwnership(state.status === "ok" ? state.data.id : "", paid && !!user);
  useSeo(
    state.status === "ok"
      ? {
          title: state.data.title,
          description: state.data.short_description || state.data.description,
          path: `/games/${state.data.slug}`,
          // Pré-visualização de links: o banner (largo) fica melhor do que a capa vertical.
          image: state.data.banner_url ?? state.data.cover_url,
          jsonLd: gameJsonLd(state.data),
        }
      : { noindex: state.status === "error" },
  );

  if (state.status === "loading") return <Loading />;
  if (state.status === "error") {
    return (
      <p role="alert" className="baga-empty">
        {state.error.includes("NotFound") ? "Jogo não encontrado." : "Erro ao carregar o jogo."}
      </p>
    );
  }

  const game = state.data;
  const web = game.releases.filter((r): r is WebRelease => r.platform === "web");
  const desktop = game.releases.filter((r): r is DesktopRelease => r.platform === "desktop");
  const mobile = game.releases.filter((r): r is MobileRelease => r.platform === "mobile");
  const banner = safeImage(game.banner_url);

  return (
    <article className="game-page">
      <header
        className={banner ? "baga-stage baga-stage--game baga-stage--banner" : "baga-stage baga-stage--game"}
        style={{ "--stage-bg": coverColors(game.slug).bg } as CSSProperties}
      >
        <StageArt game={game} banner={banner} />
        <div className="baga-stage-content">
          <div className="game-studio-line">
            <Link to={`/studios?studio=${game.studio.slug}`} className="baga-eyebrow">
              {game.studio.name}
            </Link>
            <FollowButton slug={game.studio.slug} name={game.studio.name} />
          </div>
          <h1>{game.title}</h1>
          <div className="baga-stage-facts">
            <GameBadges
              game={{ platforms: [...new Set(game.releases.map((r) => r.platform))], price_minor: game.price_minor, currency: game.currency }}
              runtime="web"
            />
            <RatingScore rating={rating ?? game.rating} />
            <PlayCount players={game.players ?? 0} plays={game.plays ?? 0} />
          </div>
          {game.genres.length > 0 && (
            <div className="baga-chips">
              {game.genres.map((g) => (
                <span key={g} className="baga-chip">
                  {g}
                </span>
              ))}
            </div>
          )}
        </div>
      </header>
      <div className="game-body">
        {user && <GamePlaytimeLine client={api} gameId={game.id} />}
        <p className="game-description">{game.description || game.short_description}</p>
        {/* A ação principal (comprar ou jogar) vem primeiro; guardar na biblioteca é secundário. */}
        {paid && <PaidAccess game={game} owned={owned} onPaid={markOwned} />}

        {web.length > 0 && (
          <WebSection gameId={game.id} slug={game.slug} release={web[0]!} paid={paid} owned={owned === true} />
        )}
        {desktop.length > 0 && <DesktopSection releases={desktop} />}
        {mobile.length > 0 && <MobileSection releases={mobile} />}
        {game.releases.length === 0 && <p className="muted">Este jogo ainda não tem versões disponíveis.</p>}
        {!paid && <LibraryButton gameId={game.id} />}
        <GameRating
          client={api}
          gameId={game.id}
          initial={game.rating}
          signedIn={!!user}
          onSummary={setRating}
          signIn={
            <>
              <Link to={authHref(location, "login")}>Entra</Link> para avaliar este jogo.
            </>
          }
        />
      </div>
    </article>
  );
}

function PaidAccess({
  game,
  owned,
  onPaid,
}: {
  game: Schemas["GameDetail"];
  owned: boolean | null;
  onPaid: () => void;
}) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) {
    return (
      <p>
        <Link to={authHref(location, "login")}>Entra</Link> para comprar este jogo.
      </p>
    );
  }
  if (owned === null) return <p className="muted">A verificar a tua biblioteca…</p>;
  if (owned) {
    return (
      <p className="confirm">
        <IconCheck width={16} height={16} /> Já tens este jogo
      </p>
    );
  }
  return <BuyPanel gameId={game.id} priceMinor={game.price_minor} currency={game.currency} onPaid={onPaid} />;
}

function LibraryButton({ gameId }: { gameId: string }) {
  const { user } = useAuth();
  const location = useLocation();
  const [status, setStatus] = useState<"checking" | "idle" | "saving" | "added" | "error">("checking");

  // O botão diz a verdade: se o jogo já está na biblioteca, mostra-o logo.
  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void api.GET("/v1/library").then(({ data }) => {
      if (!cancelled) setStatus(data?.some((e) => e.game.id === gameId) ? "added" : "idle");
    });
    return () => {
      cancelled = true;
    };
  }, [user, gameId]);

  if (!user) {
    return (
      <p>
        <Link to={authHref(location, "login")}>Entra</Link> para adicionar à tua
        biblioteca.
      </p>
    );
  }
  return (
    <p>
      <button
        type="button"
        disabled={status !== "idle" && status !== "error"}
        onClick={async () => {
          setStatus("saving");
          const { response } = await api.PUT("/v1/library/{game_id}", { params: { path: { game_id: gameId } } });
          setStatus(response.ok ? "added" : "error");
        }}
      >
        {status === "added" ? (
          <>
            <IconCheck width={16} height={16} /> Na tua biblioteca
          </>
        ) : status === "checking" ? (
          "Biblioteca…"
        ) : (
          "Adicionar à biblioteca"
        )}
      </button>
      {status === "error" && <span role="alert"> Não foi possível adicionar.</span>}
    </p>
  );
}

/** Jogar no site do estúdio, fora do Loengo: avisa que nada fica guardado aqui. */
export function ExternalWarning({ url, host, onOpen }: { url: string; host: string; onOpen?: () => void }) {
  return (
    <div className="play-external-warning" role="note">
      <p>
        <strong>Preferes jogar em {host}?</strong> Abre no site do estúdio, num novo separador. Lá o Loengo não guarda
        nenhuma estatística tua: nem tempo de jogo, nem progresso.
      </p>
      <a href={url} target="_blank" rel="noopener noreferrer" className="btn btn-sm" onClick={onOpen}>
        Abrir em {host}
      </a>
    </div>
  );
}

function WebSection({
  gameId,
  slug,
  release,
  paid,
  owned,
}: {
  gameId: string;
  slug: string;
  release: WebRelease;
  paid: boolean;
  owned: boolean;
}) {
  const { user } = useAuth();
  if (release.external_url) {
    // O link direto abre noutro separador sem a sessão: com conta, avisa a API para contar o jogador.
    const markPlayed = () => {
      if (user) void api.POST("/v1/games/{game_id}/played", { params: { path: { game_id: gameId } } });
    };
    return (
      <section>
        <h2>Web (Browser)</h2>
        <p>
          <Link to={`/play/${slug}`} className="btn btn-primary">
            <IconPlay width={16} height={16} /> Jogar no Loengo
          </Link>
        </p>
        <p className="muted">
          Abre aqui no Loengo, numa janela que podes maximizar.{" "}
          {user ? "O teu tempo de jogo fica guardado." : "Podes jogar sem conta, mas o tempo de jogo só fica guardado se entrares."}
        </p>
        <ExternalWarning url={release.external_url} host={release.external_host ?? ""} onOpen={markPlayed} />
      </section>
    );
  }
  // Jogos pagos não têm URL público: quem os tem pede um URL assinado na página de jogo.
  const available = paid ? release.version !== null : release.play_url !== null;
  return (
    <section>
      <h2>Web (Browser)</h2>
      {available && paid && !owned ? (
        <p className="muted">Compra o jogo para o jogares no browser.</p>
      ) : available ? (
        <p>
          <Link to={`/play/${slug}`} className="btn btn-primary">
            <IconPlay width={16} height={16} /> Jogar agora
          </Link>{" "}
          <span className="muted">v{release.version}</span>
        </p>
      ) : (
        <p>A versão web ainda não está disponível.</p>
      )}
    </section>
  );
}

const DESKTOP_OS_KEY: Record<DesktopOs, DesktopRelease["os"]> = { Windows: "windows", macOS: "macos", Linux: "linux" };

function DesktopSection({ releases }: { releases: DesktopRelease[] }) {
  // Instaladores fora do Loengo (link do estúdio) e jogos instalados pelo launcher.
  const mine = DESKTOP_OS ? DESKTOP_OS_KEY[DESKTOP_OS] : null;
  const links = releases
    .filter((r) => r.download_url)
    .sort((a, b) => Number(b.os === mine) - Number(a.os === mine));
  const launcher = releases.filter((r) => !r.download_url);
  return (
    <section>
      <h2>Desktop (PC)</h2>
      {links.length > 0 && (
        <>
          <ul className="store-links">
            {links.map((r) => (
              <li key={r.id}>
                <a
                  className={r.os === mine ? "btn btn-primary" : "btn"}
                  href={r.download_url ?? "#"}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <IconDownload width={16} height={16} /> Baixar para {OS_LABEL[r.os]}
                </a>
                {r.os === mine && <span className="muted"> — o teu sistema</span>}
              </li>
            ))}
          </ul>
          <p className="muted">
            O instalador é do estúdio e descarrega-se de {[...new Set(links.map((r) => r.download_host))].join(", ")}. O
            Loengo não o verifica nem o atualiza.
          </p>
          {mine && !links.some((r) => r.os === mine) && launcher.every((r) => r.os !== mine) && (
            <p className="muted">Ainda não há versão para {DESKTOP_OS}.</p>
          )}
        </>
      )}
      {launcher.length > 0 && (
        <>
          <p className="muted">
            <IconMonitor width={14} height={14} /> Instala-se pelo Loengo Launcher, com SHA-256 verificado, para{" "}
            {launcher.map((r) => OS_LABEL[r.os]).join(", ")}.
          </p>
          <LauncherLink />
        </>
      )}
      {releases.map((r) =>
        r.min_requirements ? (
          <details key={r.id}>
            <summary>Requisitos mínimos ({OS_LABEL[r.os]})</summary>
            <dl className="requirements">
              {Object.entries(r.min_requirements).map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{String(value)}</dd>
                </div>
              ))}
            </dl>
          </details>
        ) : null,
      )}
    </section>
  );
}

function MobileSection({ releases }: { releases: MobileRelease[] }) {
  const preferred = detectMobileOs(navigator.userAgent, navigator.maxTouchPoints);
  const ordered = orderByPreferredOs(releases, preferred);
  return (
    <section>
      <h2>Mobile (Lojas)</h2>
      <ul className="store-links">
        {ordered.map((r) => (
          <li key={r.id}>
            <a className="btn" href={r.redirect_url} target="_blank" rel="noopener noreferrer">
              <IconStore width={16} height={16} /> {STORE_LABEL[r.store]} ({OS_LABEL[r.os]})
            </a>
            {preferred === r.os && <span className="muted"> — recomendado para este dispositivo</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function LauncherLink() {
  const { launcherDownloadUrl } = useRuntime();
  return launcherDownloadUrl ? (
    <Link className="btn btn-primary" to={launcherDownloadUrl}>
      Baixar o Loengo Launcher
    </Link>
  ) : (
    <Link className="btn" to="/launcher">
      Sobre o Loengo Launcher
    </Link>
  );
}
