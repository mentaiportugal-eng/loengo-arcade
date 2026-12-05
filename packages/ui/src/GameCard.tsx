import type { Schemas } from "@loengo/api-client";
import type { ReactNode } from "react";

import { GameBadges, VerifiedBadge } from "./Badge";
import { CoverArt } from "./Cover";
import { RatingScore } from "./Rating";
import { IconDownload, IconPlay, IconStop } from "./icons";
import { AppLink, useRuntime } from "./runtime";

export type GameSummary = Schemas["GameSummary"];

/** Cartão do catálogo: capa, título, estúdio, géneros, estado e a ação principal. */
export function GameCard({ game }: { game: GameSummary }) {
  const runtime = useRuntime();
  const installed = runtime.installed.get(game.id);
  const progress = runtime.progress[game.slug];
  return (
    <li className="baga-card">
      <AppLink to={`/games/${game.slug}`} className="baga-card-link">
        <CoverArt slug={game.slug} title={game.title} coverUrl={game.cover_url} />
        <div>
          <div className="baga-card-title" title={game.title}>
            {game.title}
          </div>
          <div className="baga-card-meta">
            <span>{game.studio.name}</span>
            <RatingScore rating={game.rating} compact />
          </div>
        </div>
      </AppLink>
      {game.genres.length > 0 && (
        <div className="baga-chips">
          {game.genres.slice(0, 3).map((g) => (
            <span key={g} className="baga-chip">
              {g}
            </span>
          ))}
        </div>
      )}
      <GameBadges game={game} runtime={runtime.kind} installed={installed} progress={progress} />
      <div className="baga-card-actions">
        <PrimaryAction game={game} />
        {installed?.verified && <VerifiedBadge />}
      </div>
    </li>
  );
}

/**
 * Ação rápida no cartão, só quando há algo a fazer já: Jogar (web), Jogar/Instalar (launcher).
 * Sem ação, nada — o cartão inteiro já leva à página do jogo.
 */
function PrimaryAction({ game }: { game: GameSummary }) {
  const runtime = useRuntime();
  const installed = runtime.installed.get(game.id);
  const running = runtime.running.has(game.id);
  const web = game.platforms.includes("web");
  const desktop = game.platforms.includes("desktop");

  if (runtime.kind === "desktop" && installed && running && runtime.stop) {
    return (
      <button type="button" className="btn-danger btn-sm" onClick={() => void runtime.stop?.(game.id)}>
        <IconStop width={14} height={14} /> Fechar jogo
      </button>
    );
  }
  if (runtime.kind === "desktop" && installed && runtime.launch) {
    return (
      <button type="button" className="btn-sm" onClick={() => void runtime.launch?.(game.id)}>
        <IconPlay width={14} height={14} /> Jogar
      </button>
    );
  }
  // Pagos: compra e posse tratam-se na página do jogo (o cartão inteiro já é a ligação).
  if (game.price_minor > 0) return null;
  // Web alojado no site do estúdio: no launcher abre numa janela própria; no browser,
  // abre-se a partir da página do jogo (que diz para onde vai).
  if (web && (!game.external_web || runtime.kind === "desktop")) {
    return (
      <button type="button" className="btn-sm" onClick={() => void runtime.playWeb(game.slug)}>
        <IconPlay width={14} height={14} /> Jogar no browser
      </button>
    );
  }
  if (desktop && runtime.kind === "desktop" && runtime.install) {
    return (
      <button
        type="button"
        className="btn-sm"
        disabled={Boolean(runtime.progress[game.slug])}
        onClick={() => void runtime.install?.(game.slug)}
      >
        <IconDownload width={14} height={14} /> Instalar
      </button>
    );
  }
  return null; // sem ação rápida: o cartão inteiro abre a página do jogo
}

/** Cartões-fantasma enquanto o catálogo carrega: mesmo tamanho que os reais (sem saltos). */
export function GameGridSkeleton({ count = 8 }: { count?: number }) {
  return (
    <ul className="baga-grid" aria-busy="true" aria-label="A carregar jogos">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="baga-card baga-skeleton-card" aria-hidden="true">
          <div className="baga-skeleton baga-skeleton-cover" />
          <div className="baga-skeleton baga-skeleton-line" />
          <div className="baga-skeleton baga-skeleton-line short" />
        </li>
      ))}
    </ul>
  );
}

export function GameGrid({ games, empty = "Nenhum jogo encontrado." }: { games: GameSummary[]; empty?: ReactNode }) {
  if (games.length === 0) return <p className="baga-empty">{empty}</p>;
  return (
    <ul className="baga-grid">
      {games.map((g) => (
        <GameCard key={g.id} game={g} />
      ))}
    </ul>
  );
}
