/**
 * Entrar / Criar conta num modal por cima da página atual (fundo desfocado).
 *
 * O modal é controlado pelo URL (`?auth=login` ou `?auth=register`): funciona com o botão
 * "voltar", pode ser partilhado e não tira o utilizador da página onde estava. `next`
 * (opcional) é para onde ir depois de entrar; sem ele, fica-se na mesma página.
 * As rotas antigas /login e /register redirecionam para aqui.
 */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams, type Location } from "react-router";

import { LoengoLogo } from "@loengo/ui";

import { useAuth } from "../auth/AuthProvider";
import { GoogleButton } from "../auth/GoogleButton";

export type AuthMode = "login" | "register";

/** Só caminhos internos: evita open redirect via ?next=https://evil. */
function safeNext(raw: string | null): string | null {
  return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : null;
}

/** Link para abrir o modal por cima da página atual. */
export function authHref(location: Pick<Location, "pathname" | "search">, mode: AuthMode): string {
  const params = new URLSearchParams(location.search);
  params.set("auth", mode);
  return `${location.pathname}?${params}`;
}

function withoutAuth(location: Pick<Location, "pathname" | "search" | "hash">): string {
  const params = new URLSearchParams(location.search);
  params.delete("auth");
  params.delete("next");
  const qs = params.toString();
  return `${location.pathname}${qs ? `?${qs}` : ""}${location.hash}`;
}

/** Rotas antigas /login?next=… e /register?next=…: abrem o modal na página de destino. */
export function AuthRedirect({ mode }: { mode: AuthMode }) {
  const [params] = useSearchParams();
  const target = safeNext(params.get("next")) ?? "/";
  const url = new URL(target, window.location.origin);
  return <Navigate to={authHref(url, mode) + url.hash} replace />;
}

/**
 * Para páginas que precisam de sessão: mostra um aviso e abre o modal por cima.
 * Depois de entrar, a própria página aparece (sem redirecionamentos).
 */
export function LoginRequired({ message = "Entra para continuar." }: { message?: string }) {
  const location = useLocation();
  const navigate = useNavigate();
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current) return; // só ao chegar: fechar o modal não o volta a abrir
    opened.current = true;
    if (!new URLSearchParams(location.search).has("auth")) navigate(authHref(location, "login"), { replace: true });
  }, [location, navigate]);
  return (
    <div className="baga-empty login-required">
      <p>{message}</p>
      <Link to={authHref(location, "login")} className="btn btn-primary">
        Entrar
      </Link>
    </div>
  );
}

/** Montado no Layout: aparece quando o URL tem ?auth=login|register. */
export function AuthModal() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const params = new URLSearchParams(location.search);
  const raw = params.get("auth");
  const mode: AuthMode | null = raw === "login" || raw === "register" ? raw : null;
  const next = safeNext(params.get("next"));
  const dialog = useRef<HTMLDialogElement>(null);

  const close = () => navigate(withoutAuth(location), { replace: true });
  const done = () => navigate(next ?? withoutAuth(location), { replace: true });

  // Já com sessão (ex.: noutro separador): o modal não faz sentido.
  useEffect(() => {
    if (mode && user) done();
  });

  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (mode && !user && !el.open) el.showModal();
    if ((!mode || user) && el.open) el.close();
  }, [mode, user]);

  return (
    <dialog
      ref={dialog}
      className="auth-modal"
      aria-labelledby="auth-title"
      onCancel={(e) => {
        e.preventDefault(); // Esc: fecha pelo URL (o estado vem sempre do URL)
        close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close(); // clique fora do cartão
      }}
    >
      {mode && !user && (
        <div className="auth-card">
          <button type="button" className="auth-close" aria-label="Fechar" onClick={close}>
            ×
          </button>
          <div className="baga-brand">
            <LoengoLogo tagline />
          </div>
          {mode === "login" ? <LoginForm onDone={done} /> : <RegisterForm onDone={done} />}
          <p className="auth-switch">
            {mode === "login" ? (
              <>
                Não tens conta? <Link to={authHref(location, "register")} replace>Criar conta</Link>
              </>
            ) : (
              <>
                Já tens conta? <Link to={authHref(location, "login")} replace>Entrar</Link>
              </>
            )}
          </p>
        </div>
      )}
    </dialog>
  );
}

function LoginForm({ onDone }: { onDone: () => void }) {
  const { login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const err = await login(String(form.get("email")), String(form.get("password")));
    setBusy(false);
    if (err) setError(err);
    else onDone();
  }

  return (
    <>
      <h1 id="auth-title">Entrar</h1>
      <GoogleButton mode="login" onDone={onDone} />
      <form onSubmit={onSubmit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required autoFocus />
        </label>
        <label>
          Palavra-passe
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          {busy ? "A entrar…" : "Entrar"}
        </button>
      </form>
    </>
  );
}

function RegisterForm({ onDone }: { onDone: () => void }) {
  const { register } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const err = await register(
      String(form.get("email")),
      String(form.get("password")),
      String(form.get("display_name")),
    );
    setBusy(false);
    if (err) setError(err);
    else onDone();
  }

  return (
    <>
      <h1 id="auth-title">Criar conta</h1>
      <GoogleButton mode="register" onDone={onDone} />
      <form onSubmit={onSubmit}>
        <label>
          Nome
          <input name="display_name" autoComplete="nickname" minLength={2} maxLength={64} required autoFocus />
        </label>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Palavra-passe (mín. 10 caracteres)
          <input name="password" type="password" autoComplete="new-password" minLength={10} maxLength={128} required />
        </label>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          {busy ? "A criar conta…" : "Criar conta"}
        </button>
      </form>
    </>
  );
}
