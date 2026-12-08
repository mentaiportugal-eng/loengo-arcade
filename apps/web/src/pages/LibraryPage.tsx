import { Link } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "./AuthPages";
import { GameAccessList } from "./GameAccess";
import { useAsync } from "../hooks/useAsync";
import { formatPlaytime } from "@loengo/core";
import { EmptyState, GameGrid, GameGridSkeleton, Loading } from "@loengo/ui";
import { usePrivatePage } from "../seo";


export function LibraryPage() {
  usePrivatePage("Biblioteca");
  const { user, ready } = useAuth();
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired message="Entra para veres a tua biblioteca." />;
  return <LibraryList />;
}

function LibraryList() {
  const state = useAsync(async (signal) => {
    const { data, error } = await api.GET("/v1/library", { signal });
    if (!data) throw new Error(JSON.stringify(error));
    return data;
  }, []);

  if (state.status === "loading") return <GameGridSkeleton count={4} />;
  if (state.status === "error") return <p role="alert">Não foi possível carregar a biblioteca.</p>;

  return (
    <section>
      <div className="page-head">
        <h1>Biblioteca</h1>
        <span className="subtle">{state.data.length === 1 ? "1 jogo" : `${state.data.length} jogos`}</span>
      </div>
      {state.data.length === 0 ? (
        <EmptyState
          title="Ainda não guardaste jogos"
          action={
            <Link to="/" className="btn btn-primary">
              Explorar jogos
            </Link>
          }
        >
          Os jogos que adicionas, compras ou jogas aparecem aqui, com o teu tempo de jogo.
        </EmptyState>
      ) : (
        <>
        <GameGrid games={state.data.map((e) => e.game)} />
        <h2 className="baga-section">Tempo de jogo</h2>
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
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
                <td>{formatPlaytime(entry.total_playtime_s)}</td>
                <td>{entry.last_played_at ? new Date(entry.last_played_at).toLocaleString("pt-AO") : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </>
      )}
      <GameAccessList />
    </section>
  );
}
