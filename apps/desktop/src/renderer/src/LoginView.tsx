import { useState, type FormEvent } from "react";

import type { AuthUser } from "@anhara/core";

import { describeError } from "./api";

export function LoginView({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    setBusy(true);
    const result =
      mode === "login"
        ? await window.anhara.auth.login(email, password)
        : await window.anhara.auth.register(email, password, String(form.get("display_name")));
    setBusy(false);
    if (result.ok) onAuthenticated(result.value);
    else setError(describeError(result.error));
  }

  return (
    <section className="auth">
      <h1>AnharaArcade</h1>
      <h2>{mode === "login" ? "Entrar" : "Criar conta"}</h2>
      <form onSubmit={onSubmit}>
        {mode === "register" && (
          <label>
            Nome
            <input name="display_name" required minLength={2} maxLength={64} />
          </label>
        )}
        <label>
          Email
          <input name="email" type="email" required autoComplete="email" />
        </label>
        <label>
          Palavra-passe
          <input
            name="password"
            type="password"
            required
            minLength={mode === "register" ? 10 : 1}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          {mode === "login" ? "Entrar" : "Criar conta"}
        </button>
      </form>
      <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "Não tens conta? Criar conta" : "Já tens conta? Entrar"}
      </button>
    </section>
  );
}
