import { useEffect, useState, type FormEvent } from "react";

import type { AuthUser, OsAuthMethod, Result, SavedLogin } from "@loengo/core";
import { LoengoLogo } from "@loengo/ui";

import { describeError } from "./api";

const OS_AUTH_LABEL: Record<OsAuthMethod, string> = {
  "touch-id": "Touch ID",
  "windows-hello": "Windows Hello",
  polkit: "a palavra-passe do sistema",
};

export function LoginView({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<SavedLogin | null>(null);
  /** Mostra o formulário mesmo havendo palavra-passe guardada ("Usar outra conta"). */
  const [useForm, setUseForm] = useState(false);
  const [remember, setRemember] = useState(true);
  const [savePassword, setSavePassword] = useState(false);

  useEffect(() => {
    void window.loengo.auth.savedLogin().then((info) => {
      setSaved(info);
      setSavePassword(info.hasPassword);
    });
  }, []);

  async function finish(pending: Promise<Result<AuthUser>>) {
    setBusy(true);
    setError(null);
    const result = await pending;
    setBusy(false);
    if (result.ok) onAuthenticated(result.value);
    else {
      setError(describeError(result.error));
      if (result.error === "saved_password_invalid" || result.error === "no_saved_password") {
        setSaved(await window.loengo.auth.savedLogin());
        setUseForm(true);
      }
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    const options = { rememberEmail: remember, savePassword: remember && savePassword };
    void finish(
      mode === "login"
        ? window.loengo.auth.login(email, password, options)
        : window.loengo.auth.register(email, password, String(form.get("display_name")), options),
    );
  }

  async function forget() {
    await window.loengo.auth.forgetSaved();
    setSaved(await window.loengo.auth.savedLogin());
    setSavePassword(false);
    setUseForm(true);
  }

  if (!saved) return null;
  const quick = mode === "login" && !useForm && saved.hasPassword && saved.email && saved.osAuth;

  return (
    <section className="auth">
      <h1 className="baga-brand">
        <LoengoLogo tagline />
      </h1>

      {quick ? (
        <div className="saved-login">
          <span className="baga-avatar" aria-hidden="true">
            {saved.email![0]!.toUpperCase()}
          </span>
          <div>
            <h2>Bem-vindo de volta</h2>
            <p className="subtle">{saved.email}</p>
          </div>
          {error && <p role="alert">{error}</p>}
          <button type="button" className="btn-primary" disabled={busy} onClick={() => void finish(window.loengo.auth.loginSaved())}>
            {busy ? "A aguardar confirmação…" : `Entrar com ${OS_AUTH_LABEL[saved.osAuth!]}`}
          </button>
          <div className="saved-login-links">
            <button type="button" className="link" onClick={() => setUseForm(true)}>
              Usar palavra-passe
            </button>
            <button type="button" className="link" onClick={() => void forget()}>
              Esquecer esta conta
            </button>
          </div>
        </div>
      ) : (
        <>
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
              <input
                name="email"
                type="email"
                required
                autoComplete="email"
                defaultValue={mode === "login" ? (saved.email ?? "") : ""}
                autoFocus={!saved.email}
              />
            </label>
            <label>
              Palavra-passe
              <input
                name="password"
                type="password"
                required
                minLength={mode === "register" ? 10 : 1}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                autoFocus={Boolean(saved.email)}
              />
            </label>

            <label className="check">
              <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
              <span>Lembrar utilizador</span>
            </label>
            {saved.canSavePassword && saved.osAuth && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={remember && savePassword}
                  disabled={!remember}
                  onChange={(e) => setSavePassword(e.target.checked)}
                />
                <span>
                  Guardar palavra-passe
                  <small>
                    Cifrada pelo sistema. Para a usares, confirmas com {OS_AUTH_LABEL[saved.osAuth]}.
                  </small>
                </span>
              </label>
            )}

            {error && <p role="alert">{error}</p>}
            <button type="submit" disabled={busy}>
              {mode === "login" ? "Entrar" : "Criar conta"}
            </button>
          </form>
          {saved.hasPassword && saved.osAuth && mode === "login" && (
            <button type="button" className="link" onClick={() => setUseForm(false)}>
              Entrar com {OS_AUTH_LABEL[saved.osAuth]}
            </button>
          )}
        </>
      )}

      <button
        type="button"
        className="link"
        onClick={() => {
          setError(null);
          setMode(mode === "login" ? "register" : "login");
        }}
      >
        {mode === "login" ? "Não tens conta? Criar conta" : "Já tens conta? Entrar"}
      </button>
    </section>
  );
}
