import { Link, Navigate } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useAsync } from "../hooks/useAsync";
import { PlatformBadges } from "./PlatformBadges";

function formatPlaytime(seconds: number): string {
  if (seconds < 60) return seconds > 0 ? "< 1 min" : "—";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

export function LibraryPage() {
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <Navigate to="/login?next=%2Flibrary" replace />;
  return <LibraryList />;
}

function LibraryList() {
  const state = useAsync(async (signal) => {
    const { data, error } = await api.GET("/v1/library", { signal });
    if (!data) throw new Error(JSON.stringify(error));
    return data;
  }, []);

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Não foi possível carregar a biblioteca.</p>;

  return (
    <section>
      <h1>Biblioteca</h1>
      {state.data.length === 0 ? (
        <p>
          A tua biblioteca está vazia. <Link to="/">Explora o catálogo</Link>.
        </p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
              <th>Plataformas</th>
              <th>Tempo de jogo</th>
              <th>Última vez</th>
            </tr>
          </thead>
          <tbody>
            {state.data.map((entry) => (
              <tr key={entry.game.id}>
                <td>
                  <Link to={`/games/${entry.game.slug}`}>{entry.game.title}</Link>
                </td>
                <td>
                  <PlatformBadges platforms={entry.game.platforms} />
                </td>
                <td>{formatPlaytime(entry.total_playtime_s)}</td>
                <td>{entry.last_played_at ? new Date(entry.last_played_at).toLocaleString("pt-AO") : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
