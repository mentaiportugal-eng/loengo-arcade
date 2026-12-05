/**
 * Avaliações de jogos (1 a 5 estrelas).
 *
 * - RatingScore: média e contagem, para cartões e páginas.
 * - GameRating: a secção "Avaliações" da página do jogo — resumo e as minhas estrelas.
 *   Só avalia quem já jogou (a API diz porquê quando não pode).
 */
import { useEffect, useId, useState, type ReactNode } from "react";

import type { ApiClient, Schemas } from "@loengo/api-client";

import { plural } from "./Hub";
import { IconStar } from "./icons";

export type RatingSummary = Schemas["RatingSummary"];
type MyRating = Schemas["MyRatingOut"];

const LABELS = ["Não gostei", "Fraco", "Razoável", "Bom", "Excelente"] as const;

const formatAverage = (n: number) => n.toLocaleString("pt-PT", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/**
 * "★ 4,2 · 12 avaliações". Com poucas avaliações a API não dá média (uma nota decidiria
 * tudo): mostra-se só a contagem. `compact` (cartões): só aparece quando há média.
 */
export function RatingScore({ rating, compact = false }: { rating: RatingSummary; compact?: boolean }) {
  if (rating.average == null) {
    if (compact || rating.count === 0) return null;
    return <span className="baga-rating-score muted">{plural(rating.count, "avaliação", "avaliações")}</span>;
  }
  return (
    <span className="baga-rating-score" aria-label={`${formatAverage(rating.average)} em 5, ${plural(rating.count, "avaliação", "avaliações")}`}>
      <IconStar width={14} height={14} fill="currentColor" stroke="none" />
      <strong>{formatAverage(rating.average)}</strong>
      {!compact && <span className="muted"> · {plural(rating.count, "avaliação", "avaliações")}</span>}
    </span>
  );
}

/** Estrelas para escolher (rádios reais: setas do teclado, leitores de ecrã). */
function StarInput({ value, disabled, onChange }: { value: number | null; disabled: boolean; onChange: (score: number) => void }) {
  const name = useId();
  const [hover, setHover] = useState<number | null>(null);
  const shown = hover ?? value ?? 0;
  return (
    <div className="baga-stars" role="radiogroup" aria-label="A tua avaliação" onMouseLeave={() => setHover(null)}>
      {LABELS.map((label, i) => {
        const score = i + 1;
        return (
          <label key={score} className={score <= shown ? "on" : undefined} onMouseEnter={() => setHover(score)}>
            <input
              type="radio"
              name={name}
              value={score}
              checked={value === score}
              disabled={disabled}
              onChange={() => onChange(score)}
              aria-label={`${score} — ${label}`}
            />
            <IconStar width={26} height={26} fill={score <= shown ? "currentColor" : "none"} />
          </label>
        );
      })}
      <span className="baga-stars-label" aria-hidden="true">
        {shown ? LABELS[shown - 1] : ""}
      </span>
    </div>
  );
}

const REASON: Record<NonNullable<MyRating["reason"]>, string> = {
  not_played: "Joga primeiro e depois diz o que achaste.",
  own_game: "Não podes avaliar um jogo do teu estúdio.",
};

export function GameRating({
  client,
  gameId,
  initial,
  signedIn,
  signIn,
  onSummary,
}: {
  client: ApiClient;
  gameId: string;
  /** Resumo que veio com o jogo (mostrado logo, e a quem não entrou). */
  initial: RatingSummary;
  signedIn: boolean;
  /** Ligação para entrar (web); no launcher há sempre sessão. */
  signIn?: ReactNode;
  /** Avisa quando o resumo muda (para o resto da página não ficar desatualizado). */
  onSummary?: (summary: RatingSummary) => void;
}) {
  const [mine, setMine] = useState<MyRating | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!signedIn) return;
    let cancelled = false;
    void client.GET("/v1/games/{game_id}/rating", { params: { path: { game_id: gameId } } }).then(({ data }) => {
      if (!cancelled && data) setMine(data);
    });
    return () => {
      cancelled = true;
    };
  }, [client, gameId, signedIn]);

  async function save(score: number | null) {
    if (!mine) return;
    const previous = mine;
    setMine({ ...mine, score }); // otimista: as estrelas mudam já
    setBusy(true);
    setError(null);
    const path = { params: { path: { game_id: gameId } } };
    const { data } = score === null ? await client.DELETE("/v1/games/{game_id}/rating", path) : await client.PUT("/v1/games/{game_id}/rating", { ...path, body: { score } });
    setBusy(false);
    if (data) {
      setMine(data);
      onSummary?.(data.summary);
    } else {
      setMine(previous);
      setError("Não foi possível guardar a avaliação. Tenta outra vez.");
    }
  }

  const summary = mine?.summary ?? initial;
  return (
    <section className="baga-rating" aria-labelledby="rating-title">
      <div className="baga-section-head">
        <h2 id="rating-title">Avaliações</h2>
        <RatingScore rating={summary} />
      </div>
      {summary.count === 0 && <p className="muted">Ainda ninguém avaliou este jogo.</p>}
      {!signedIn ? (
        signIn && <p className="muted">{signIn}</p>
      ) : !mine ? null : mine.can_rate ? (
        <>
          <StarInput value={mine.score} disabled={busy} onChange={(s) => void save(s)} />
          {mine.score !== null && (
            <button type="button" className="link" disabled={busy} onClick={() => void save(null)}>
              Apagar a minha avaliação
            </button>
          )}
        </>
      ) : (
        <p className="muted">{mine.reason ? REASON[mine.reason] : null}</p>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
