/**
 * Entrar com Loengo: o ecrã onde o jogador autoriza um jogo a saber quem é.
 *
 * GET /oauth/authorize?response_type=code&client_id=…&redirect_uri=…&code_challenge=…
 *     &code_challenge_method=S256&state=…
 *
 * Se o jogo ou o redirect forem inválidos, NUNCA se redireciona (não se manda o jogador para
 * um sítio que o estúdio não registou): mostra-se o erro aqui.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router";

import type { Schemas } from "@loengo/api-client";
import { LoengoLogo } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { authHref } from "./AuthPages";
import { usePrivatePage } from "../seo";

type Client = Schemas["LoginClientOut"];

function backWithError(redirectUri: string, state: string | null): string {
  const url = new URL(redirectUri);
  url.searchParams.set("error", "access_denied");
  if (state) url.searchParams.set("state", state);
  return url.href;
}

export function AuthorizePage() {
  usePrivatePage("Autorizar");
  const [params] = useSearchParams();
  const location = useLocation();
  const { user, ready } = useAuth();
  const clientId = params.get("client_id") ?? "";
  const redirectUri = params.get("redirect_uri") ?? "";
  const challenge = params.get("code_challenge") ?? "";
  const state = params.get("state");
  const [client, setClient] = useState<Client | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const autoApproved = useRef(false);

  const badRequest =
    params.get("response_type") !== "code"
      ? "Pedido inválido: falta response_type=code."
      : (params.get("code_challenge_method") ?? "S256") !== "S256" || !/^[A-Za-z0-9_-]{43}$/.test(challenge)
        ? "Pedido inválido: é preciso PKCE (code_challenge com S256)."
        : null;

  useEffect(() => {
    if (badRequest || !ready || !/^[0-9a-f-]{36}$/.test(clientId)) return;
    let cancelled = false;
    void api
      .GET("/v1/oauth/clients/{client_id}", { params: { path: { client_id: clientId }, query: { redirect_uri: redirectUri } } })
      .then(({ data, response }) => {
        if (cancelled) return;
        if (data) setClient(data);
        else
          setProblem(
            response.status === 400
              ? "Este endereço de retorno não está registado pelo jogo."
              : response.status === 403
                ? "O login com Loengo está suspenso neste jogo."
                : "Jogo não encontrado.",
          );
      });
    return () => {
      cancelled = true;
    };
  }, [badRequest, ready, user, clientId, redirectUri]);

  async function approve() {
    setBusy(true);
    const { data } = await api.POST("/v1/oauth/authorize", {
      body: { client_id: clientId, redirect_uri: redirectUri, code_challenge: challenge, code_challenge_method: "S256", state },
    });
    if (data) {
      window.location.assign(data.redirect_to);
      return;
    }
    setBusy(false);
    setProblem("Não foi possível autorizar. Tenta outra vez.");
  }

  // Já autorizado antes: volta ao jogo sem perguntar outra vez.
  useEffect(() => {
    if (client?.granted && user && !autoApproved.current) {
      autoApproved.current = true;
      void approve();
    }
  });

  const error = badRequest ?? (!/^[0-9a-f-]{36}$/.test(clientId) ? "Pedido inválido: client_id em falta." : problem);

  return (
    <section className="authorize">
      <LoengoLogo tagline />
      {error ? (
        <>
          <h1>Não foi possível entrar</h1>
          <p role="alert">{error}</p>
          <Link to="/">Ir para o Loengo</Link>
        </>
      ) : !client || !ready ? (
        <p className="muted">A carregar…</p>
      ) : !user ? (
        <>
          <h1>Entrar em {client.game_title}</h1>
          <p>Entra na tua conta Loengo para continuar.</p>
          <Link to={authHref(location, "login")} className="btn btn-primary">
            Entrar
          </Link>
        </>
      ) : client.granted ? (
        <p className="muted">A voltar a {client.game_title}…</p>
      ) : (
        <>
          <h1>Entrar em {client.game_title}</h1>
          <p>
            <strong>{client.game_title}</strong>, de {client.studio_name}, quer saber quem és.
          </p>
          <ul className="authorize-scope">
            <li>O teu nome no Loengo ({user.display_name})</li>
            <li>Um identificador teu, só para este jogo</li>
          </ul>
          <p className="muted">
            O jogo não fica a saber o teu email, a tua senha nem os outros jogos que jogas. Voltas para {client.redirect_host}.
          </p>
          <div className="actions">
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void approve()}>
              Continuar como {user.display_name}
            </button>
            <a className="btn btn-ghost" href={backWithError(redirectUri, state)}>
              Cancelar
            </a>
          </div>
        </>
      )}
    </section>
  );
}
