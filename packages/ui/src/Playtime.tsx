import { useEffect, useState } from "react";

import type { ApiClient, Schemas } from "@loengo/api-client";
import { formatLastPlayed, formatPlaytime, formatTotalPlaytime } from "@loengo/core";

import { CoverArt } from "./Cover";
import { plural } from "./Hub";
import { AppLink } from "./runtime";
import { Panel } from "./Shell";

type Playtime = Schemas["PlaytimeOut"];

const REFRESH_MS = 60_000; // = intervalo de heartbeat: o tempo "a jogar agora" avança a cada minuto
const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || "Africa/Luanda";

/** Tempo de jogo do utilizador (recarrega a cada minuto enquanto a página está aberta). */
export function usePlaytime(client: ApiClient, opts: { days?: number; gameId?: string; enabled?: boolean } = {}) {
  const { days = 7, gameId, enabled = true } = opts;
  const [data, setData] = useState<Playtime | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = () =>
      client
        .GET("/v1/me/playtime", { params: { query: { days, tz: TZ, game_id: gameId } } })
        .then(
          ({ data: body }) => {
            if (!alive) return;
            if (body) setData(body);
            setError(!body);
          },
          () => alive && setError(true),
        );
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [client, days, gameId, enabled]);
  return { data, error };
}

const WEEKDAY = new Intl.DateTimeFormat("pt-AO", { weekday: "short", timeZone: "UTC" });
const DAY = new Intl.DateTimeFormat("pt-AO", { day: "numeric", month: "short", timeZone: "UTC" });

/** Barras por dia (sem biblioteca de gráficos; acessível como lista). */
export function DailyBars({ daily }: { daily: Playtime["daily"] }) {
  const max = Math.max(3600, ...daily.map((d) => d.seconds));
  const label = daily.length <= 7 ? WEEKDAY : DAY;
  return (
    <ol className="baga-bars" aria-label="Tempo de jogo por dia">
      {daily.map((d) => {
        const when = new Date(`${d.date}T00:00:00Z`);
        return (
          <li key={d.date} title={`${DAY.format(when)}: ${formatPlaytime(d.seconds)}`}>
            <span className="baga-bar-value">{d.seconds > 0 ? formatPlaytime(d.seconds) : ""}</span>
            <span
              className={`baga-bar${d.seconds > 0 ? "" : " baga-bar--zero"}`}
              style={{ height: `${Math.max(2, (d.seconds / max) * 100)}%` }}
            />
            <span className="baga-bar-label">{label.format(when)}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** Página "Tempo de jogo": total, gráfico do período e jogos ordenados por horas. */
export function PlaytimePage({ client }: { client: ApiClient }) {
  const [days, setDays] = useState(7);
  const { data, error } = usePlaytime(client, { days });

  return (
    <>
      <div className="page-head">
        <h1>Tempo de jogo</h1>
        <div className="baga-row" role="radiogroup" aria-label="Período">
          {[7, 30].map((d) => (
            <button key={d} type="button" role="radio" aria-checked={days === d} className={days === d ? "btn-primary btn-sm" : "btn-sm"} onClick={() => setDays(d)}>
              {d === 7 ? "Últimos 7 dias" : "Últimos 30 dias"}
            </button>
          ))}
        </div>
      </div>
      {!data ? (
        <p className={error ? "" : "muted"} role={error ? "alert" : undefined}>
          {error ? "Não foi possível carregar o tempo de jogo." : "A carregar…"}
        </p>
      ) : (
        <div className="baga-stack">
          <div className="baga-stats">
            <div className="baga-stat">
              <span className="baga-stat-value">{formatTotalPlaytime(data.total_s)}</span>
              <span className="subtle">Total jogado</span>
            </div>
            <div className="baga-stat">
              <span className="baga-stat-value">{data.period_s > 0 ? formatPlaytime(data.period_s) : "0 h"}</span>
              <span className="subtle">Nos últimos {data.days} dias</span>
            </div>
            <div className="baga-stat">
              <span className="baga-stat-value">{data.games.length}</span>
              <span className="subtle">Jogos jogados</span>
            </div>
          </div>
          <Panel title={`Últimos ${data.days} dias`}>
            <DailyBars daily={data.daily} />
          </Panel>
          <Panel title="Por jogo">
            {data.games.length === 0 ? (
              <p className="muted">Ainda não jogaste nada. O tempo começa a contar quando abres um jogo.</p>
            ) : (
              <ol className="baga-playtime-list">
                {data.games.map((g) => (
                  <li key={g.game.id}>
                    <CoverArt slug={g.game.slug} title={g.game.title} coverUrl={g.game.cover_url} showTitle={false} />
                    <div>
                      <AppLink to={`/games/${g.game.slug}`}>{g.game.title}</AppLink>
                      <span className="subtle">
                        {g.playing_now ? (
                          <span className="baga-badge baga-badge--installed">A jogar agora</span>
                        ) : (
                          <>Jogado {formatLastPlayed(g.last_played_at)}</>
                        )}{" "}
                        · {plural(g.sessions, "sessão", "sessões")}
                      </span>
                    </div>
                    <strong className="baga-playtime-total">{formatPlaytime(g.total_s)}</strong>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
          <p className="subtle">
            Conta o tempo com o jogo aberto, no browser, na janela do launcher ou num jogo instalado. Só tu vês estes
            dados.
          </p>
        </div>
      )}
    </>
  );
}

/** Linha curta para a página de um jogo: "Jogaste 3 h 20 min · última vez ontem". */
export function GamePlaytimeLine({ client, gameId }: { client: ApiClient; gameId: string }) {
  const { data } = usePlaytime(client, { gameId, days: 1 });
  const stat = data?.games[0];
  if (!stat) return null;
  return (
    <p className="baga-playtime-line">
      {stat.playing_now ? <span className="baga-badge baga-badge--installed">A jogar agora</span> : null} Jogaste{" "}
      <strong>{formatPlaytime(stat.total_s)}</strong> · {stat.playing_now ? "sessão em curso" : `última vez ${formatLastPlayed(stat.last_played_at)}`}
    </p>
  );
}
