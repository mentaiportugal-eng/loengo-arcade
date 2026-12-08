import { useState, type FormEvent } from "react";

import type { Schemas } from "@loengo/api-client";

import { AppLink } from "../runtime";
import { api, usePortal } from "./env";
import { apiDetail } from "./labels";

/** Entrar com Loengo: o client_id do jogo e os redirect URIs autorizados. */
export function GameLoginSettings({ game, onSaved }: { game: Schemas["DevGameOut"]; onSaved: () => void }) {
  const { docsHref } = usePortal();
  const [text, setText] = useState(game.login_redirect_uris.join("\n"));
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | string>("idle");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus("saving");
    const redirect_uris = text
      .split(/\s+/)
      .map((u) => u.trim())
      .filter(Boolean);
    const { error } = await api.PUT("/v1/dev/games/{game_id}/login", {
      params: { path: { game_id: game.id } },
      body: { redirect_uris },
    });
    if (error) return setStatus(apiDetail(error) ?? "URI inválido: usa https (ou http://localhost), sem # no fim.");
    setStatus("saved");
    onSaved();
  }

  return (
    <section className="dev-login">
      <h2>Entrar com Loengo</h2>
      <p className="muted">
        Deixa os jogadores entrarem no teu jogo com a conta Loengo. Jogos alojados no Loengo não precisam de redirect URIs.
        Vê a <AppLink to={`${docsHref}/login`}>documentação</AppLink>.
      </p>
      {game.login_suspended && (
        <p className="dev-login-suspended" role="alert">
          <strong>Login suspenso pela equipa Loengo.</strong> Os jogadores não conseguem entrar no jogo com a conta Loengo
          e o tempo de jogo enviado pelo jogo não conta.
          {game.login_suspended_reason && <> Motivo: {game.login_suspended_reason}</>}
        </p>
      )}
      <dl className="telemetry">
        <div>
          <dt>client_id</dt>
          <dd>
            <code>{game.id}</code>
          </dd>
        </div>
      </dl>
      <form onSubmit={(e) => void save(e)}>
        <label>
          Redirect URIs (um por linha; https, ou http://localhost para testes)
          <textarea
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="https://o-teu-jogo.ao/auth/loengo"
            spellCheck={false}
          />
        </label>
        <button type="submit" disabled={status === "saving"}>
          Guardar
        </button>{" "}
        {status === "saved" && <span className="confirm">Guardado.</span>}
        {status !== "idle" && status !== "saving" && status !== "saved" && <span role="alert">{status}</span>}
      </form>
    </section>
  );
}
