import type { CSSProperties } from "react";

import type { Schemas } from "@loengo/api-client";

import { GameBadges } from "./Badge";
import { CoverArt, coverColors, safeImage } from "./Cover";
import { IconPlay } from "./icons";
import { AppLink, useRuntime } from "./runtime";

type Hub = Schemas["HubOut"];
type Activity = Schemas["ActivityItem"];
type GameSummary = Schemas["GameSummary"];

/**
 * Destaque da semana: um palco com a cor da capa do jogo. A arte do próprio jogo é o único
 * gesto visual da página; tudo o resto fica neutro. Uma só ação principal (jogar, se der;
 * senão, abrir a página do jogo).
 */
export function FeaturedHero({ game }: { game: GameSummary }) {
  const runtime = useRuntime();
  const playable = game.platforms.includes("web") && (!game.external_web || runtime.kind === "desktop") && game.price_minor === 0;
  const { bg } = coverColors(game.slug);
  const banner = safeImage(game.banner_url);
  return (
    <section
      className={banner ? "baga-stage baga-stage--banner" : "baga-stage"}
      aria-label="Destaque da semana"
      style={{ "--stage-bg": bg } as CSSProperties}
    >
      <StageArt game={game} banner={banner} />
      <div className="baga-stage-content">
        <AppLink to={`/studios?studio=${game.studio.slug}`} className="baga-eyebrow">
          Destaque da semana · {game.studio.name}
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
    </section>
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
