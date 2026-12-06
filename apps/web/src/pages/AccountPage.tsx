/** Conta: dados básicos e palavra-passe (mudar, ou definir numa conta criada com Google). */
import { useState, type FormEvent } from "react";

import { useAuth } from "../auth/AuthProvider";
import { usePrivatePage } from "../seo";
import { LoginRequired } from "./AuthPages";

const MIN_PASSWORD = 10;

export function AccountPage() {
  usePrivatePage("Conta");
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <LoginRequired message="Entra para gerires a tua conta." />;
  return (
    <section className="account-page">
      <h1>Conta</h1>
      <dl className="account-info">
        <dt>Nome</dt>
        <dd>{user.display_name}</dd>
        <dt>Email</dt>
        <dd>{user.email}</dd>
      </dl>
      <PasswordForm hasPassword={user.has_password ?? false} />
    </section>
  );
}

function PasswordForm({ hasPassword }: { hasPassword: boolean }) {
  const { changePassword } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const next = String(form.get("new_password"));
    if (next !== String(form.get("confirm"))) {
      setDone(null);
      setError("As duas palavras-passe novas não são iguais.");
      return;
    }
    setBusy(true);
    const err = await changePassword(hasPassword ? String(form.get("current_password")) : null, next);
    setBusy(false);
    if (err) {
      setDone(null);
      setError(err);
      return;
    }
    setError(null);
    setDone(
      hasPassword
        ? "Palavra-passe alterada. As sessões noutros dispositivos foram terminadas."
        : "Palavra-passe definida. Já podes entrar também com email e palavra-passe.",
    );
    formEl.reset();
  }

  return (
    <form className="stack-form account-password" onSubmit={submit} aria-busy={busy}>
      <h2>{hasPassword ? "Mudar palavra-passe" : "Definir palavra-passe"}</h2>
      {!hasPassword && (
        <p className="muted">
          Entras com Google. Define uma palavra-passe para poderes entrar também com o email.
        </p>
      )}
      {hasPassword && (
        <label>
          Palavra-passe atual
          <input name="current_password" type="password" autoComplete="current-password" required />
        </label>
      )}
      <label>
        Nova palavra-passe <span className="subtle">(pelo menos {MIN_PASSWORD} caracteres)</span>
        <input name="new_password" type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} maxLength={128} />
      </label>
      <label>
        Repete a nova palavra-passe
        <input name="confirm" type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} maxLength={128} />
      </label>
      <button type="submit" className="btn-primary" disabled={busy}>
        {busy ? "A guardar…" : hasPassword ? "Mudar palavra-passe" : "Definir palavra-passe"}
      </button>
      {error && <p role="alert">{error}</p>}
      {done && <p role="status">{done}</p>}
    </form>
  );
}
