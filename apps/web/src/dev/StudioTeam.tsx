/**
 * Equipas de estúdio: o dono aceita ou recusa pedidos e tira membros; qualquer criador pede para
 * entrar num estúdio pelo identificador e vê o estado dos seus pedidos.
 */
import { useState, type FormEvent } from "react";

import { api } from "../api";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";

/** Membros e pedidos de um estúdio (só o dono vê). */
export function StudioMembers({ studioId, onChange }: { studioId: string; onChange: () => void }) {
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/dev/studios/{studio_id}/members", {
      params: { path: { studio_id: studioId } },
    });
    if (!data) throw new Error("load_failed");
    return data;
  }, [studioId, version], { keepPrevious: true });

  async function decide(userId: string, action: "accept" | "deny" | "remove") {
    setBusy(userId);
    const params = { params: { path: { studio_id: studioId, user_id: userId } } };
    const { error: err } =
      action === "remove"
        ? await api.DELETE("/v1/dev/studios/{studio_id}/members/{user_id}", params)
        : action === "accept"
          ? await api.POST("/v1/dev/studios/{studio_id}/members/{user_id}/accept", params)
          : await api.POST("/v1/dev/studios/{studio_id}/members/{user_id}/deny", params);
    setBusy(null);
    setError(err ? errorText(apiDetail(err)) : null);
    setVersion((v) => v + 1);
    onChange();
  }

  if (state.status === "loading") return <p className="muted">A carregar membros…</p>;
  if (state.status === "error") return <p role="alert">Não foi possível carregar os membros.</p>;
  const members = state.data;
  return (
    <div className="studio-members">
      {error && <p role="alert">{error}</p>}
      {members.length === 0 ? (
        <p className="muted">
          Ainda sem membros. Para entrar, outros criadores pedem acesso com o identificador do estúdio.
        </p>
      ) : (
        <ul>
          {members.map((m) => (
            <li key={m.user_id} aria-busy={busy === m.user_id}>
              <div>
                <strong>{m.display_name}</strong> <span className="muted">{m.email}</span>{" "}
                <span className={`studio-status studio-status-${m.status}`}>
                  {m.status === "active" ? "Membro" : label(m.status)}
                </span>
                {m.message && <p className="subtle">“{m.message}”</p>}
              </div>
              <div className="studio-member-actions">
                {m.status !== "active" && (
                  <button type="button" className="btn-primary" disabled={busy !== null} onClick={() => decide(m.user_id, "accept")}>
                    Aceitar
                  </button>
                )}
                {m.status === "pending" && (
                  <button type="button" disabled={busy !== null} onClick={() => decide(m.user_id, "deny")}>
                    Recusar
                  </button>
                )}
                {m.status === "active" && (
                  <button type="button" disabled={busy !== null} onClick={() => decide(m.user_id, "remove")}>
                    Remover
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Pedir para entrar num estúdio e acompanhar os pedidos. */
export function JoinStudio({ onChange }: { onChange: () => void }) {
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/dev/memberships");
    if (!data) throw new Error("load_failed");
    return data;
  }, [version], { keepPrevious: true });

  async function request(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const { data, error: err } = await api.POST("/v1/dev/memberships", {
      body: { studio_slug: String(form.get("studio_slug")).trim(), message: String(form.get("message") ?? "") },
    });
    if (err || !data) {
      setSent(null);
      setError(errorText(apiDetail(err) ?? "invalid_input"));
      return;
    }
    setError(null);
    setSent(`Pedido enviado a ${data.studio.name}. O dono do estúdio vai aceitar ou recusar.`);
    formEl.reset();
    setVersion((v) => v + 1);
  }

  async function leave(studioId: string) {
    await api.DELETE("/v1/dev/memberships/{studio_id}", { params: { path: { studio_id: studioId } } });
    setVersion((v) => v + 1);
    onChange();
  }

  // Os membros ativos aparecem na lista de estúdios; aqui ficam os pedidos por decidir e recusados.
  const requests = state.status === "ok" ? state.data.filter((m) => m.status !== "active") : [];
  return (
    <>
      {requests.length > 0 && (
        <ul className="studio-requests">
          {requests.map((m) => (
            <li key={m.studio.id}>
              {m.studio.name} <span className="muted">({m.studio.slug})</span>{" "}
              <span className={`studio-status studio-status-${m.status}`}>{label(m.status)}</span>{" "}
              <button type="button" className="link" onClick={() => leave(m.studio.id)}>
                {m.status === "pending" ? "Cancelar pedido" : "Apagar"}
              </button>
            </li>
          ))}
        </ul>
      )}
      <form className="stack-form dev-studio-form" onSubmit={request}>
        <label>
          Identificador do estúdio <span className="subtle">(pede-o ao dono, ex.: kianda-lab)</span>
          <input name="studio_slug" required pattern="[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?" />
        </label>
        <label>
          Mensagem para o dono <span className="subtle">(opcional)</span>
          <input name="message" maxLength={500} placeholder="Quem és e o que fazes no estúdio" />
        </label>
        <button type="submit">Pedir para entrar</button>
        {error && <p role="alert">{error}</p>}
        {sent && <p role="status">{sent}</p>}
      </form>
    </>
  );
}
