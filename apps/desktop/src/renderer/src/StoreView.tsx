import { useEffect, useState } from "react";

import type { Schemas } from "@anhara/api-client";

import { api } from "./api";

export function StoreView({ onOpen }: { onOpen: (slug: string) => void }) {
  const [q, setQ] = useState("");
  const [games, setGames] = useState<Schemas["GameSummary"][] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api
      .GET("/v1/games", { params: { query: { q: q || undefined, limit: 50 } }, signal: controller.signal })
      .then(({ data }) => {
        setGames(data?.items ?? []);
        setError(!data);
      })
      .catch(() => !controller.signal.aborted && setError(true));
    return () => controller.abort();
  }, [q]);

  return (
    <section>
      <h1>Loja</h1>
      <input type="search" placeholder="Pesquisar jogos" value={q} onChange={(e) => setQ(e.target.value)} />
      {error && <p role="alert">Não foi possível carregar o catálogo.</p>}
      {games === null ? (
        <p>A carregar…</p>
      ) : (
        <ul className="game-list">
          {games.map((g) => (
            <li key={g.id}>
              <button type="button" className="link" onClick={() => onOpen(g.slug)}>
                <strong>{g.title}</strong>
              </button>
              <p>{g.short_description}</p>
              <small>{g.platforms.join(" · ")}</small>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
