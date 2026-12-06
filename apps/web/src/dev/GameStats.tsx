import { useState } from "react";

import { api } from "../api";
import { useAsync } from "../hooks/useAsync";

function duration(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

const CLIENT_LABEL: Record<string, string> = {
  web: "Browser",
  desktop_webview: "Launcher (web)",
  desktop_native: "Launcher (desktop)",
  studio: "Site do estúdio",
};

export function GameStats({ gameId }: { gameId: string }) {
  const [days, setDays] = useState(30);
  const state = useAsync(
    async () => {
      const { data } = await api.GET("/v1/dev/games/{game_id}/stats", {
        params: { path: { game_id: gameId }, query: { days } },
      });
      if (!data) throw new Error("stats_failed");
      return data;
    },
    [gameId, days],
    { keepPrevious: true },
  );

  return (
    <section data-testid="game-stats">
      <h2>
        Métricas{" "}
        <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Período">
          <option value={7}>últimos 7 dias</option>
          <option value={30}>últimos 30 dias</option>
          <option value={90}>últimos 90 dias</option>
        </select>
      </h2>
      {state.status === "loading" && <p>A carregar…</p>}
      {state.status === "error" && <p role="alert">Não foi possível carregar as métricas.</p>}
      {state.status === "ok" && (
        <>
          <dl className="stats">
            <div>
              <dt>Jogadores (desde sempre)</dt>
              <dd>{state.data.total_players}</dd>
            </div>
            <div>
              <dt>Partidas (desde sempre)</dt>
              <dd>{state.data.total_plays}</dd>
            </div>
            <div>
              <dt>Sessões</dt>
              <dd>{state.data.sessions}</dd>
            </div>
            <div>
              <dt>Jogadores com conta</dt>
              <dd>{state.data.players}</dd>
            </div>
            <div>
              <dt>Sessões anónimas</dt>
              <dd>{state.data.anonymous_sessions}</dd>
            </div>
            <div>
              <dt>Tempo total</dt>
              <dd>{duration(state.data.playtime_s)}</dd>
            </div>
            <div>
              <dt>Sessão média</dt>
              <dd>{duration(state.data.avg_session_s)}</dd>
            </div>
            <div>
              <dt>Adicionado a bibliotecas</dt>
              <dd>
                {state.data.library_adds} (total {state.data.library_total})
              </dd>
            </div>
            <div>
              <dt>Cliques para lojas</dt>
              <dd>{state.data.store_clicks}</dd>
            </div>
          </dl>
          {Object.keys(state.data.by_client).length > 0 && (
            <p className="muted">
              Por cliente:{" "}
              {Object.entries(state.data.by_client)
                .map(([client, n]) => `${CLIENT_LABEL[client] ?? client}: ${n}`)
                .join(" · ")}
            </p>
          )}
          {state.data.daily.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>Dia</th>
                  <th>Sessões</th>
                  <th>Tempo</th>
                </tr>
              </thead>
              <tbody>
                {state.data.daily.map((d) => (
                  <tr key={d.day}>
                    <td>{new Date(d.day).toLocaleDateString("pt-AO")}</td>
                    <td>{d.sessions}</td>
                    <td>{duration(d.playtime_s)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  );
}
