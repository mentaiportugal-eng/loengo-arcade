import { useEffect, useState } from "react";

import type { Schemas } from "@loengo/api-client";
import { formatPlaytime } from "@loengo/core";
import { AppLink, EmptyState, GameGrid, GameGridSkeleton, plural } from "@loengo/ui";

import { api } from "./api";
import type { Launcher } from "./useLauncher";


type GameSummary = Schemas["GameSummary"];

/**
 * Biblioteca: jogos da conta + jogos instalados neste computador (um jogo instalado
 * aparece sempre, mesmo que nunca tenha sido adicionado à biblioteca da conta).
 */
export function LibraryView({ launcher }: { launcher: Launcher }) {
  const [entries, setEntries] = useState<Schemas["LibraryEntryOut"][] | null>(null);
  const [installedGames, setInstalledGames] = useState<GameSummary[]>([]);

  useEffect(() => {
    void api.GET("/v1/library").then(({ data }) => setEntries(data ?? []));
  }, [launcher.installed]);

  useEffect(() => {
    const ids = new Set(launcher.installed.map((g) => g.gameId));
    if (ids.size === 0) return; // jogos já desinstalados são filtrados abaixo
    let cancelled = false;
    void findGames(ids).then((found) => {
      if (!cancelled) setInstalledGames(found);
    });
    return () => {
      cancelled = true;
    };
  }, [launcher.installed]);

  const installedIds = new Set(launcher.installed.map((g) => g.gameId));
  const games = entries
    ? mergeById(
        entries.map((e) => e.game),
        installedGames.filter((g) => installedIds.has(g.id)),
      )
    : [];

  return (
    <section>
      <div className="page-head">
        <h1>Biblioteca</h1>
        <span className="subtle">
          {plural(launcher.installed.length, "instalado", "instalados")} neste computador
        </span>
      </div>
      {entries === null ? (
        <GameGridSkeleton count={4} />
      ) : (
        <>
          {games.length === 0 ? (
            <EmptyState
              title="Ainda não tens jogos aqui"
              action={
                <AppLink to="/" className="btn btn-primary">
                  Explorar jogos
                </AppLink>
              }
            >
              Os jogos que instalas, compras ou jogas aparecem aqui, com o teu tempo de jogo.
            </EmptyState>
          ) : (
            <GameGrid games={games} />
          )}
          {entries.length > 0 && (
            <>
              <h2 className="baga-section">Tempo de jogo</h2>
              <table>
                <thead>
                  <tr>
                    <th>Jogo</th>
                    <th>Tempo</th>
                    <th>Última vez</th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((e) => (
                    <tr key={e.game.id}>
                      <td>{e.game.title}</td>
                      <td>{formatPlaytime(e.total_playtime_s)}</td>
                      <td>{e.last_played_at ? new Date(e.last_played_at).toLocaleString("pt-AO") : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </>
      )}
    </section>
  );
}

function mergeById(a: GameSummary[], b: GameSummary[]): GameSummary[] {
  const seen = new Set(a.map((g) => g.id));
  return [...a, ...b.filter((g) => !seen.has(g.id))];
}

/** Procura no catálogo (páginas de 50) até encontrar todos os jogos instalados. */
async function findGames(ids: Set<string>): Promise<GameSummary[]> {
  const found: GameSummary[] = [];
  for (let offset = 0; found.length < ids.size; offset += 50) {
    const { data } = await api.GET("/v1/games", { params: { query: { platform: "desktop", limit: 50, offset } } });
    if (!data) break;
    found.push(...data.items.filter((g) => ids.has(g.id)));
    if (offset + data.items.length >= data.total) break;
  }
  return found;
}
