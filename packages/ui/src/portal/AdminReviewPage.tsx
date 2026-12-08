import { useState } from "react";
import { Loading } from "../Shell";

import { api, usePortal } from "./env";
import { useAsync } from "./useAsync";
import { AdminGate } from "./AdminGate";
import { apiDetail, errorText, label } from "./labels";
import { ReasonForm } from "./ReasonForm";

export function AdminReviewPage() {
  usePortal().usePageTitle("Revisão");
  return (
    <AdminGate>
      <ReviewQueue />
    </AdminGate>
  );
}

function ReviewQueue() {
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState<string | null>(null);
  // Rejeição em curso: pede o motivo na própria linha.
  const [rejecting, setRejecting] = useState<{ kind: "game" | "build"; id: string } | null>(null);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/admin/review");
    if (!data) throw new Error("load_failed");
    return data;
  }, [version], { keepPrevious: true });

  async function decide(kind: "game" | "build", id: string, decision: "approve" | "reject", note?: string) {
    setRejecting(null);
    const body = { decision, note, activate: true };
    const { error } =
      kind === "game"
        ? await api.POST("/v1/admin/games/{game_id}/review", { params: { path: { game_id: id } }, body })
        : await api.POST("/v1/admin/builds/{build_id}/review", { params: { path: { build_id: id } }, body });
    setMessage(error ? errorText(apiDetail(error)) : decision === "approve" ? "Aprovado." : "Rejeitado.");
    setVersion((v) => v + 1);
  }

  if (state.status === "loading") return <Loading />;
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
                  {rejecting?.id === g.id ? (
                    <ReasonForm
                      label="Motivo da rejeição (o criador vê-o)"
                      confirmLabel="Rejeitar"
                      onSubmit={(note) => decide("game", g.id, "reject", note)}
                      onCancel={() => setRejecting(null)}
                    />
                  ) : (
                    <>
                      <button type="button" onClick={() => void decide("game", g.id, "approve")}>
                        Aprovar
                      </button>{" "}
                      <button type="button" onClick={() => setRejecting({ kind: "game", id: g.id })}>
                        Rejeitar
                      </button>
                    </>
                  )}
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
                  {rejecting?.id === item.build.id ? (
                    <ReasonForm
                      label="Motivo da rejeição (o criador vê-o)"
                      confirmLabel="Rejeitar"
                      onSubmit={(note) => decide("build", item.build.id, "reject", note)}
                      onCancel={() => setRejecting(null)}
                    />
                  ) : (
                    <>
                      <button type="button" onClick={() => void decide("build", item.build.id, "approve")}>
                        Aprovar e ativar
                      </button>{" "}
                      <button type="button" onClick={() => setRejecting({ kind: "build", id: item.build.id })}>
                        Rejeitar
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
