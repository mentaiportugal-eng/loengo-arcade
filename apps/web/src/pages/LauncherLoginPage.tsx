/**
 * Entrar no Loengo Launcher pelo browser (o launcher abre esta página no browser do sistema).
 *
 * /launcher-login?code_challenge=…&port=…&state=…
 *
 * Aqui o jogador entra como na web (email ou Google) e confirma. A web pede um código de uso
 * único ligado ao code_challenge e manda-o ao launcher, que espera em http://127.0.0.1:{port}.
 * Só o launcher tem o code_verifier: o código sozinho não serve a ninguém.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { LoengoLogo } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { authHref } from "./AuthPages";
import { usePrivatePage } from "../seo";

export function LauncherLoginPage() {
  usePrivatePage("Entrar no Loengo Launcher");
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user, ready } = useAuth();
  const [status, setStatus] = useState<"idle" | "busy" | "done" | "error">("idle");
  const askedLogin = useRef(false);

  const challenge = params.get("code_challenge") ?? "";
  const state = params.get("state") ?? "";
  const port = Number(params.get("port"));
  const valid =
    /^[A-Za-z0-9_-]{43}$/.test(challenge) &&
    /^[A-Za-z0-9_-]{16,64}$/.test(state) &&
    Number.isInteger(port) &&
    port >= 1024 &&
    port <= 65535;

  // Sem sessão: abre logo o login (com "Continuar com o Google").
  useEffect(() => {
    if (!valid || !ready || user || askedLogin.current || params.has("auth")) return;
    askedLogin.current = true;
    void navigate(authHref(location, "login"), { replace: true });
  }, [valid, ready, user, params, location, navigate]);

  async function connect() {
    setStatus("busy");
    const { data } = await api.POST("/v1/auth/launcher/code", { body: { code_challenge: challenge } });
    if (!data) {
      setStatus("error");
      return;
    }
    const target = new URL(`http://127.0.0.1:${port}/callback`);
    target.searchParams.set("code", data.code);
    target.searchParams.set("state", state);
    setStatus("done");
    window.location.assign(target.href);
  }

  return (
    <section className="authorize">
      <LoengoLogo tagline />
      {!valid ? (
        <>
          <h1>Ligação inválida</h1>
          <p role="alert">Abre o Loengo Launcher e escolhe outra vez “Continuar com o Google”.</p>
          <Link to="/">Ir para o Loengo</Link>
        </>
      ) : !ready ? (
        <p className="muted">A carregar…</p>
      ) : !user ? (
        <>
          <h1>Entrar no Loengo Launcher</h1>
          <p>Entra na tua conta Loengo (com o Google ou com email) para continuar no launcher.</p>
          <div className="actions">
            <Link to={authHref(location, "login")} className="btn btn-primary">
              Entrar
            </Link>
            <Link to={authHref(location, "register")} className="btn">
              Criar conta
            </Link>
          </div>
        </>
      ) : status === "done" ? (
        <>
          <h1>Pronto!</h1>
          <p>Já podes voltar ao Loengo Launcher. Esta página pode ser fechada.</p>
        </>
      ) : (
        <>
          <h1>Entrar no Loengo Launcher</h1>
          <p>
            O Loengo Launcher neste computador vai entrar como <strong>{user.display_name}</strong> ({user.email}).
          </p>
          <p className="muted">Se não foste tu a abrir esta página a partir do launcher, cancela.</p>
          {status === "error" && <p role="alert">Não foi possível ligar o launcher. Tenta outra vez.</p>}
          <div className="actions">
            <button type="button" className="btn-primary" disabled={status === "busy"} onClick={() => void connect()}>
              Continuar como {user.display_name}
            </button>
            <Link className="btn btn-ghost" to="/">
              Cancelar
            </Link>
          </div>
        </>
      )}
    </section>
  );
}
