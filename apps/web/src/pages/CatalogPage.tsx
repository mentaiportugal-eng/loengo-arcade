import { Link, useSearchParams } from "react-router";

import type { Schemas } from "@anhara/api-client";
import { PLATFORMS, type Platform } from "@anhara/core";

import { api } from "../api";
import { useAsync } from "../hooks/useAsync";
import { PlatformBadges } from "./PlatformBadges";

export function CatalogPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const platformParam = params.get("platform");
  const platform = PLATFORMS.find((p) => p === platformParam);

  const state = useAsync(
    async (signal) => {
      const { data, error } = await api.GET("/v1/games", {
        params: { query: { q: q || undefined, platform, limit: 24 } },
        signal,
      });
      if (!data) throw new Error(JSON.stringify(error));
      return data;
    },
    [q, platform],
  );

  function update(next: { q?: string; platform?: Platform | "" }) {
    const merged = new URLSearchParams(params);
    for (const [key, value] of Object.entries(next)) {
      if (value) merged.set(key, value);
      else merged.delete(key);
    }
    setParams(merged, { replace: true });
  }

  return (
    <section>
      <h1>Catálogo</h1>
      <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
        <input
          type="search"
          placeholder="Pesquisar jogos"
          defaultValue={q}
          onChange={(e) => update({ q: e.target.value })}
          aria-label="Pesquisar jogos"
        />
        <select
          value={platform ?? ""}
          onChange={(e) => update({ platform: e.target.value as Platform | "" })}
          aria-label="Plataforma"
        >
          <option value="">Todas as plataformas</option>
          <option value="web">Web</option>
          <option value="desktop">Desktop</option>
          <option value="mobile">Mobile</option>
        </select>
      </form>

      {state.status === "loading" && <p>A carregar…</p>}
      {state.status === "error" && <p role="alert">Não foi possível carregar o catálogo.</p>}
      {state.status === "ok" && <GameList games={state.data.items} total={state.data.total} />}
    </section>
  );
}

function GameList({ games, total }: { games: Schemas["GameSummary"][]; total: number }) {
  if (games.length === 0) return <p>Nenhum jogo encontrado.</p>;
  return (
    <>
      <p className="muted">{total} jogo(s)</p>
      <ul className="game-list">
        {games.map((game) => (
          <li key={game.id}>
            <Link to={`/games/${game.slug}`}>
              <strong>{game.title}</strong>
            </Link>
            <p>{game.short_description}</p>
            <PlatformBadges platforms={game.platforms} />
          </li>
        ))}
      </ul>
    </>
  );
}
