import { useEffect, useState } from "react";
import { Link } from "react-router";

import type { Schemas } from "@loengo/api-client";

import { api } from "../api";

/** Jogos a que o jogador deu acesso com "Entrar com Loengo" (e o botão para o retirar). */
export function GameAccessList() {
  const [grants, setGrants] = useState<Schemas["GrantOut"][] | null>(null);

  useEffect(() => {
    void api.GET("/v1/oauth/grants").then(({ data }) => setGrants(data ?? []));
  }, []);

  async function revoke(gameId: string) {
    const { response } = await api.DELETE("/v1/oauth/grants/{game_id}", { params: { path: { game_id: gameId } } });
    if (response.ok) setGrants((list) => list?.filter((g) => g.game_id !== gameId) ?? null);
  }

  if (!grants || grants.length === 0) return null;
  return (
    <section className="baga-section">
      <h2>Jogos com acesso à tua conta</h2>
      <p className="muted">
        Estes jogos sabem o teu nome no Loengo e um identificador teu, só deles. Não sabem o teu email.
      </p>
      <ul className="game-access">
        {grants.map((g) => (
          <li key={g.game_id}>
            <Link to={`/games/${g.game_slug}`}>{g.game_title}</Link>
            <span className="subtle">desde {new Date(g.granted_at).toLocaleDateString("pt-AO")}</span>
            <button type="button" className="btn-ghost btn-sm" onClick={() => void revoke(g.game_id)}>
              Retirar acesso
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
