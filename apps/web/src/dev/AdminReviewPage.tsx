import { useState } from "react";
import { Navigate } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";

export function AdminReviewPage() {
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <Navigate to="/login?next=%2Fadmin%2Freview" replace />;
  if (user.role !== "admin") return <p role="alert">Acesso reservado a administradores.</p>;
  return <ReviewQueue />;
}

function ReviewQueue() {
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState<string | null>(null);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/admin/review");
    if (!data) throw new Error("load_failed");
    return data;
  }, [version], { keepPrevious: true });

  async function decide(kind: "game" | "build", id: string, decision: "approve" | "reject") {
    const note = decision === "reject" ? window.prompt("Motivo da rejeição (visível para o criador):") : null;
    if (decision === "reject" && !note) return;
    const body = { decision, note: note ?? undefined, activate: true };
    const { error } =
      kind === "game"
        ? await api.POST("/v1/admin/games/{game_id}/review", { params: { path: { game_id: id } }, body })
        : await api.POST("/v1/admin/builds/{build_id}/review", { params: { path: { build_id: id } }, body });
    setMessage(error ? errorText(apiDetail(error)) : decision === "approve" ? "Aprovado." : "Rejeitado.");
    setVersion((v) => v + 1);
  }

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Não foi possível carregar a fila.</p>;
  const { games, builds } = state.data;

  return (
    <section>
      <h1>Revisão</h1>
      {message && <p role="status">{message}</p>}

      <h2>Jogos submetidos ({games.length})</h2>
      {games.length === 0 ? (
        <p>Nada para rever.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
              <th>Estúdio / criador</th>
              <th>Plataformas</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {games.map((g) => (
              <tr key={g.id} data-testid={`review-game-${g.slug}`}>
                <td>{g.title}</td>
                <td>
                  {g.studio.name} · {g.owner_email}
                </td>
                <td>{g.platforms.join(", ")}</td>
                <td>
                  <button type="button" onClick={() => void decide("game", g.id, "approve")}>
                    Aprovar
                  </button>{" "}
                  <button type="button" onClick={() => void decide("game", g.id, "reject")}>
                    Rejeitar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Builds pendentes ({builds.length})</h2>
      {builds.length === 0 ? (
        <p>Nada para rever.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
              <th>Plataforma</th>
              <th>Versão</th>
              <th>Antivírus</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {builds.map((item) => (
              <tr key={item.build.id} data-testid={`review-build-${item.game_slug}-${item.platform}-${item.build.version}`}>
                <td>{item.game_title}</td>
                <td>
                  {item.platform} · {item.os}
                </td>
                <td>
                  {item.build.version}
                  {item.build.channel === "beta" && <span className="muted"> (beta)</span>}
                </td>
                <td>
                  {label(item.build.scan_status)}
                  {item.build.scan_status === "pending" && <span className="muted"> (não verificado)</span>}
                </td>
                <td>
                  {item.build.preview_url && (
                    <a href={item.build.preview_url} target="_blank" rel="noopener noreferrer">
                      testar
                    </a>
                  )}{" "}
                  <button type="button" onClick={() => void decide("build", item.build.id, "approve")}>
                    Aprovar e ativar
                  </button>{" "}
                  <button type="button" onClick={() => void decide("build", item.build.id, "reject")}>
                    Rejeitar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
