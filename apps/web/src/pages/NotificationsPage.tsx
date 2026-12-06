/** Avisos: jogos novos de estúdios que segue ou dos géneros de que gosta. */
import { useEffect } from "react";
import { Link } from "react-router";

import { CoverArt } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useAsync } from "../hooks/useAsync";
import { usePrivatePage } from "../seo";
import { setUnread } from "../social";
import { LoginRequired } from "./AuthPages";

const WHEN = new Intl.DateTimeFormat("pt-PT", { dateStyle: "medium", timeStyle: "short" });

export function NotificationsPage() {
  usePrivatePage("Notificações");
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <LoginRequired message="Entra para veres as tuas notificações." />;
  return <Notifications />;
}

function Notifications() {
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/me/notifications", { params: { query: { limit: 50 } } });
    if (!data) throw new Error("load_failed");
    return data;
  }, []);

  // Abrir a página marca tudo como lido (os novos continuam destacados nesta visita).
  const unread = state.status === "ok" ? state.data.unread : 0;
  useEffect(() => {
    if (unread === 0) return;
    void api.POST("/v1/me/notifications/read", { body: {} }).then(() => setUnread(0));
  }, [unread]);

  return (
    <section className="notifications-page">
      <div className="page-head">
        <h1>Notificações</h1>
        <Link to="/account#generos">Géneros favoritos</Link>
      </div>
      {state.status === "loading" && <p className="muted">A carregar…</p>}
      {state.status === "error" && <p role="alert">Não foi possível carregar as notificações.</p>}
      {state.status === "ok" &&
        (state.data.items.length === 0 ? (
          <div className="baga-empty">
            <p>Ainda não tens notificações.</p>
            <p className="muted">
              Segue estúdios em <Link to="/studios">Estúdios</Link> e escolhe os teus{" "}
              <Link to="/account#generos">géneros favoritos</Link>: avisamos quando sair um jogo novo.
            </p>
          </div>
        ) : (
          <ul className="notification-list">
            {state.data.items.map((n) => (
              <li key={n.id} className={n.read ? "" : "unread"}>
                <Link to={`/games/${n.game_slug}`} className="notification">
                  <span className="notification-cover">
                    <CoverArt slug={n.game_slug} title={n.game_title} coverUrl={n.cover_url} showTitle={false} />
                  </span>
                  <span className="notification-body">
                    <strong>
                      {n.studio_name} publicou {n.game_title}
                    </strong>
                    <span className="subtle">{reasonText(n.reasons, n.genres)}</span>
                    <span className="subtle">{WHEN.format(new Date(n.created_at))}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ))}
    </section>
  );
}

function reasonText(reasons: string[], genres: string[]): string {
  const parts: string[] = [];
  if (reasons.includes("studio")) parts.push("Segues este estúdio");
  if (reasons.includes("genre")) parts.push(`Jogo de ${genres.join(", ")}`);
  return parts.join(" · ");
}
