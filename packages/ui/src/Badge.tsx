import type { ReactNode } from "react";

import { formatPrice } from "@loengo/core";

import { IconShield } from "./icons";
import type { InstalledGame, InstallProgress, RuntimeKind } from "./runtime";

export type BadgeTone = "installed" | "verified" | "web" | "cloud" | "store" | "price" | "free" | "beta" | "error";

export function Badge({ tone, children }: { tone: BadgeTone; children: ReactNode }) {
  return <span className={`baga-badge baga-badge--${tone}`}>{children}</span>;
}

export interface BadgeGame {
  platforms: readonly string[];
  price_minor: number;
  currency: string;
}

/**
 * Estado de um jogo para o jogador, por ordem de relevância:
 * Instalado · Joga no browser · Por instalar / PC (launcher) · Telemóvel (só lojas). Mais o preço.
 */
export function GameBadges({
  game,
  runtime,
  installed,
  progress,
  showPrice = true,
}: {
  game: BadgeGame;
  runtime: RuntimeKind;
  installed?: InstalledGame;
  progress?: InstallProgress;
  showPrice?: boolean;
}) {
  const badges: ReactNode[] = [];
  const has = (p: string) => game.platforms.includes(p);

  if (progress) {
    const pct = progress.bytesTotal ? Math.floor((progress.bytesDone / progress.bytesTotal) * 100) : 0;
    badges.push(
      <Badge key="dl" tone="cloud">
        A instalar {pct}%
      </Badge>,
    );
  } else if (installed) {
    badges.push(
      <Badge key="inst" tone="installed">
        Instalado{installed.channel === "beta" ? " (beta)" : ""}
      </Badge>,
    );
  }
  if (has("web")) badges.push(<Badge key="web" tone="web">Joga no browser</Badge>);
  if (has("desktop") && !installed && !progress) {
    badges.push(
      <Badge key="cloud" tone="cloud">
        {runtime === "desktop" ? "Por instalar" : "PC (launcher)"}
      </Badge>,
    );
  }
  if (has("mobile") && !has("web") && !has("desktop")) badges.push(<Badge key="store" tone="store">Telemóvel</Badge>);
  if (showPrice) {
    badges.push(
      <Badge key="price" tone={game.price_minor > 0 ? "price" : "free"}>
        {formatPrice(game.price_minor, game.currency)}
      </Badge>,
    );
  }
  return <div className="baga-chips">{badges}</div>;
}

export function VerifiedBadge() {
  return (
    <span className="baga-badge baga-badge--verified">
      <IconShield /> Verificado (SHA-256)
    </span>
  );
}
