import { useEffect, useState, type CSSProperties } from "react";

import type { Schemas } from "@loengo/api-client";

import { GameBadges } from "./Badge";
import { CoverArt, coverColors, safeImage } from "./Cover";
import { IconChevronLeft, IconChevronRight, IconPlay } from "./icons";
import { AppLink, useRuntime } from "./runtime";

type Hub = Schemas["HubOut"];
type Activity = Schemas["ActivityItem"];
type GameSummary = Schemas["GameSummary"];

const SLIDE_MS = 7000;

/**
 * Palco do topo: carrossel com os últimos jogos publicados. Os diapositivos deslizam lado a
 * lado e avançam sozinhos; pára com o rato ou o foco no palco e com o separador escondido.
 * As setas ficam sobre o banner e só aparecem ao passar o rato (sempre, em ecrãs táteis).
 * Com "reduzir movimento", troca sem deslizar.
 */
export function FeaturedCarousel({ games }: { games: GameSummary[] }) {
  const [index, setIndex] = useState(0);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(() => typeof document !== "undefined" && document.hidden);
  const count = games.length;
  const current = Math.min(index, Math.max(count - 1, 0));
  const paused = hovered || focused || hidden;

  useEffect(() => {
    const onVisibility = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  useEffect(() => {
    if (count < 2 || paused) return;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % count), SLIDE_MS);
    return () => clearTimeout(timer);
  }, [count, paused, current]);

  if (count === 0) return null;
  const go = (step: number) => setIndex((current + step + count) % count);
  return (
    <section
      className="baga-carousel"
      aria-roledescription="carrossel"
      aria-label="Jogos publicados recentemente"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setFocused(false)}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
    >
      <div className="baga-carousel-viewport">
        <div className="baga-carousel-track" style={{ transform: `translateX(-${current * 100}%)` }}>
          {games.map((game, i) => (
            <div key={game.id} className="baga-carousel-slide" inert={i !== current} aria-hidden={i !== current}>
              <FeaturedHero
                game={game}
                eyebrow={i === 0 ? "Novidade" : "Publicado recentemente"}
                label={`${i + 1} de ${count}`}
              />
            </div>
          ))}
        </div>
        {count > 1 && (
          <>
            <button
              type="button"
              className="baga-carousel-arrow baga-carousel-arrow--prev"
              aria-label="Jogo anterior"
              onClick={() => go(-1)}
            >
              <IconChevronLeft width={22} height={22} />
            </button>
            <button
              type="button"
              className="baga-carousel-arrow baga-carousel-arrow--next"
              aria-label="Jogo seguinte"
              onClick={() => go(1)}
            >
              <IconChevronRight width={22} height={22} />
            </button>
          </>
        )}
      </div>
      {count > 1 && (
        <div className="baga-carousel-dots">
          {games.map((g, i) => (
            <button
              key={g.id}
              type="button"
              aria-label={`${g.title} (${i + 1} de ${count})`}
              aria-current={i === current}
              className={i === current ? "active" : ""}
              onClick={() => setIndex(i)}
            />
          ))}
        </div>
      )}
    </section>
  );
}

/**
 * Um jogo no palco, com a cor da capa (ou o banner). A arte do próprio jogo é o único gesto
 * visual da página; tudo o resto fica neutro. Uma só ação principal (jogar, se der; senão,
 * abrir a página do jogo).
 */
export function FeaturedHero({
  game,
  eyebrow = "Destaque da semana",
  label,
}: {
  game: GameSummary;
  eyebrow?: string;
  /** Posição no carrossel (ex.: "2 de 5"); sem carrossel, é uma secção normal. */
  label?: string;
}) {
  const runtime = useRuntime();
  const playable = game.platforms.includes("web") && game.price_minor === 0;
  const { bg } = coverColors(game.slug);
  const banner = safeImage(game.banner_url);
  return (
    <div
      className={banner ? "baga-stage baga-stage--banner" : "baga-stage"}
      role="group"
      aria-roledescription={label ? "diapositivo" : undefined}
      aria-label={label ? `${game.title}, ${label}` : eyebrow}
      style={{ "--stage-bg": bg } as CSSProperties}
    >
      <StageArt game={game} banner={banner} />
      <div className="baga-stage-content">
        <AppLink to={`/studios?studio=${game.studio.slug}`} className="baga-eyebrow">
          {eyebrow} · {game.studio.name}
        </AppLink>
        <h2>{game.title}</h2>
        <p className="baga-hero-lead">{game.short_description || `Um jogo de ${game.studio.name}.`}</p>
        <GameBadges game={game} runtime={runtime.kind} installed={runtime.installed.get(game.id)} />
        <div className="baga-hero-actions">
          {playable && (
            <button type="button" className="btn-primary" onClick={() => void runtime.playWeb(game.slug)}>
              <IconPlay width={16} height={16} /> Jogar no browser
            </button>
          )}
          <AppLink to={`/games/${game.slug}`} className={playable ? "btn" : "btn btn-primary"}>
            Abrir página do jogo
          </AppLink>
        </div>
      </div>
    </div>
  );
}

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

const PLATFORM_LABEL: Record<string, string> = { web: "Web", desktop: "Desktop", mobile: "Mobile" };

function timeAgo(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return "agora";
  if (s < 3600) return `há ${Math.floor(s / 60)} min`;
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`;
  const d = Math.floor(s / 86400);
  return d === 1 ? "ontem" : `há ${d} dias`;
}

/** Feed de atividade pública do catálogo (sem dados de jogadores). */
export function ActivityFeed({ items }: { items: Activity[] }) {
  if (items.length === 0) return <p className="subtle">Ainda sem atividade.</p>;
  return (
    <ul className="baga-feed">
      {items.map((a) => (
        <li key={`${a.kind}-${a.game_slug}-${a.at}`} className="baga-feed-item">
          <div>
            <p>
              <strong>{a.studio.name}</strong>{" "}
              {a.kind === "game_published" ? "publicou " : "lançou "}
              <AppLink to={`/games/${a.game_slug}`}>{a.game_title}</AppLink>
              {a.kind === "build_released" && a.version && (
                <>
                  {" "}
                  v{a.version}
                  {a.platform && ` (${PLATFORM_LABEL[a.platform] ?? a.platform})`}
                </>
              )}
            </p>
            <span className="subtle">{timeAgo(a.at)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** "Mais jogados": mais jogados na janela do hub (só agregados). */
export function TrendingList({ hub }: { hub: Hub }) {
  if (hub.trending.length === 0) return <p className="subtle">Sem sessões nos últimos {hub.window_days} dias.</p>;
  return (
    <ol className="baga-trending">
      {hub.trending.map((t) => (
        <li key={t.game.id} className="baga-trending-item">
          <CoverArt slug={t.game.slug} title={t.game.title} coverUrl={t.game.cover_url} showTitle={false} />
          <div>
            <AppLink to={`/games/${t.game.slug}`}>{t.game.title}</AppLink>
            <span className="subtle">
              {plural(t.sessions, "sessão", "sessões")} · {plural(t.players, "jogador", "jogadores")}
            </span>
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Arte do palco: o banner (largo) quando existe; senão, a capa. */
export function StageArt({
  game,
  banner,
}: {
  game: { slug: string; title: string; cover_url?: string | null };
  banner: string | null;
}) {
  return (
    <div className="baga-stage-art" aria-hidden="true">
      {banner ? (
        <img src={banner} alt="" referrerPolicy="no-referrer" />
      ) : (
        <CoverArt slug={game.slug} title={game.title} coverUrl={game.cover_url} showTitle={false} />
      )}
    </div>
  );
}
