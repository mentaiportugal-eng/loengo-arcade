import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";

import { useAuth } from "../auth/AuthProvider";

/** Só caminhos internos: evita open redirect via ?next=https://evil. */
function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
}

export function LoginPage() {
  const { user, login } = useAuth();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const next = safeNext(params.get("next"));

  if (user) return <Navigate to={next} replace />;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const err = await login(String(form.get("email")), String(form.get("password")));
    setBusy(false);
    if (err) setError(err);
    else navigate(next, { replace: true });
  }

  return (
    <section className="auth">
      <h1>Entrar</h1>
      <form onSubmit={onSubmit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Palavra-passe
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          Entrar
        </button>
      </form>
      <p>
        Não tens conta? <Link to={`/register?next=${encodeURIComponent(next)}`}>Criar conta</Link>
      </p>
    </section>
  );
}

export function RegisterPage() {
  const { user, register } = useAuth();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const next = safeNext(params.get("next"));

  if (user) return <Navigate to={next} replace />;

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
    else navigate(next, { replace: true });
  }

  return (
    <section className="auth">
      <h1>Criar conta</h1>
      <form onSubmit={onSubmit}>
        <label>
          Nome
          <input name="display_name" autoComplete="nickname" minLength={2} maxLength={64} required />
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
          Criar conta
        </button>
      </form>
      <p>
        Já tens conta? <Link to={`/login?next=${encodeURIComponent(next)}`}>Entrar</Link>
      </p>
    </section>
  );
}
