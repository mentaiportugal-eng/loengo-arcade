/**
 * Admin: jogos que usam "Entrar com Loengo". O client_id é o id do jogo e não há segredos
 * (PKCE), por isso não há credenciais a gerir: o admin vê quem usa o login e pode cortá-lo.
 */
import { useState } from "react";
import { Loading } from "../Shell";

import type { Schemas } from "@loengo/api-client";
import { formatPlaytime } from "@loengo/core";

import { api, usePortal } from "./env";
import { AppLink } from "../runtime";
import { ReasonForm } from "./ReasonForm";
import { useAsync } from "./useAsync";
import { AdminGate } from "./AdminGate";
import { apiDetail, errorText, label } from "./labels";

type Row = Schemas["GameLoginAdminOut"];

const dateFormat = new Intl.DateTimeFormat("pt-PT", { dateStyle: "medium", timeStyle: "short" });

export function AdminGameLoginPage() {
  usePortal().usePageTitle("Entrar com Loengo");
  return (
    <AdminGate>
      <GameLoginList />
    </AdminGate>
  );
}

function GameLoginList() {
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState<string | null>(null);
  const [suspending, setSuspending] = useState<string | null>(null);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/admin/game-login");
    if (!data) throw new Error("load_failed");
    return data;
  }, [version], { keepPrevious: true });

  async function suspend(row: Row, reason: string) {
    setSuspending(null);
    const { error } = await api.POST("/v1/admin/games/{game_id}/login/suspend", {
      params: { path: { game_id: row.game_id } },
      body: { reason },
    });
    setMessage(error ? errorText(apiDetail(error)) : `Login de ${row.game_title} suspenso.`);
    setVersion((v) => v + 1);
  }

  async function restore(row: Row) {
    if (!window.confirm(`Voltar a permitir o login em ${row.game_title}?`)) return;
    const { error } = await api.POST("/v1/admin/games/{game_id}/login/restore", {
      params: { path: { game_id: row.game_id } },
    });
    setMessage(error ? errorText(apiDetail(error)) : `Login de ${row.game_title} reposto.`);
    setVersion((v) => v + 1);
  }

  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <p role="alert">Não foi possível carregar a lista.</p>;
  const rows = state.data;

  return (
    <section className="admin-login">
      <h1>Entrar com Loengo</h1>
      <p className="muted">
        Jogos que usam o login do Loengo. O client_id é o id do jogo e não há segredos, por isso não há credenciais a
        gerir. Se um jogo abusar (tempo de jogo inflacionado, redirects suspeitos), suspende o login: os tokens já
        emitidos deixam de valer e as sessões abertas fecham.
      </p>
      {message && <p role="status">{message}</p>}
      {rows.length === 0 ? (
        <p>Nenhum jogo usa o login ainda.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
              <th>Redirect URIs</th>
              <th className="num">Jogadores</th>
              <th className="num" title="Tempo enviado pelo jogo nos últimos 30 dias">
                Tempo reportado (30 dias)
              </th>
              <th>Estado</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.game_id} className={row.suspended_at ? "is-suspended" : undefined}>
                <td>
                  <AppLink to={`/games/${row.game_slug}`}>{row.game_title}</AppLink>
                  <div className="muted">
                    {row.studio_name} · {label(row.game_status)}
                  </div>
                  <code className="admin-login-id">{row.game_id}</code>
                </td>
                <td>
                  {row.redirect_uris.length === 0 ? (
                    <span className="muted">Nenhum</span>
                  ) : (
                    <ul className="admin-login-uris">
                      {row.redirect_uris.map((uri) => (
                        <li key={uri}>
                          <code>{uri}</code>
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="num">{row.players}</td>
                <td className="num">
                  {row.studio_sessions_30d === 0 ? (
                    <span className="muted">—</span>
                  ) : (
                    <>
                      {formatPlaytime(row.studio_playtime_s_30d)}
                      <div className="muted">
                        {row.studio_sessions_30d} {row.studio_sessions_30d === 1 ? "sessão" : "sessões"}
                      </div>
                    </>
                  )}
                </td>
                <td>
                  {row.suspended_at ? (
                    <>
                      <span className="admin-login-badge">Suspenso</span>
                      <div className="muted">{dateFormat.format(new Date(row.suspended_at))}</div>
                      <div>{row.suspended_reason}</div>
                    </>
                  ) : (
                    "Ativo"
                  )}
                </td>
                <td>
                  {row.suspended_at ? (
                    <button type="button" onClick={() => void restore(row)}>
                      Repor
                    </button>
                  ) : suspending === row.game_id ? (
                    <ReasonForm
                      label="Motivo (o estúdio vê-o no portal). Os jogadores deixam de conseguir entrar e as sessões abertas fecham."
                      confirmLabel="Suspender"
                      onSubmit={(reason) => suspend(row, reason)}
                      onCancel={() => setSuspending(null)}
                    />
                  ) : (
                    <button type="button" className="btn-danger" onClick={() => setSuspending(row.game_id)}>
                      Suspender
                    </button>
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
