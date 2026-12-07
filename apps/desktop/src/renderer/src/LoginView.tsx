import { useEffect, useState, type FormEvent } from "react";

import type { AuthUser, OsAuthMethod, Result, SavedLogin } from "@loengo/core";
import { LoengoLogo } from "@loengo/ui";

import { describeError } from "./api";

const OS_AUTH_LABEL: Record<OsAuthMethod, string> = {
  "touch-id": "Touch ID",
  "windows-hello": "Windows Hello",
  polkit: "a palavra-passe do sistema",
};

export function LoginView({
  onAuthenticated,
  initialMode = "login",
  embedded = false,
}: {
  onAuthenticated: (user: AuthUser) => void;
  initialMode?: "login" | "register";
  /** Dentro do popup (AuthModal): sem as margens da página inteira. */
  embedded?: boolean;
}) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<SavedLogin | null>(null);
  /** Mostra o formulário mesmo havendo palavra-passe guardada ("Usar outra conta"). */
  const [useForm, setUseForm] = useState(false);
  const [remember, setRemember] = useState(true);
  const [savePassword, setSavePassword] = useState(false);
  /** À espera do login no browser (Google ou email na página da web). */
  const [inBrowser, setInBrowser] = useState(false);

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

  async function loginWithBrowser() {
    setInBrowser(true);
    setError(null);
    const result = await window.loengo.auth.loginWithBrowser();
    setInBrowser(false);
    if (result.ok) onAuthenticated(result.value);
    else if (result.error !== "browser_login_cancelled") setError(describeError(result.error));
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
    <section className={embedded ? "auth auth--embedded" : "auth"}>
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
          {inBrowser ? (
            <div className="browser-login" role="status">
              <p>
                <strong>Continua no browser.</strong> Abrimos a página do Loengo: entra com o Google (ou com o email)
                e confirma. Depois voltas aqui automaticamente.
              </p>
              <button type="button" className="link" onClick={() => void window.loengo.auth.cancelBrowserLogin()}>
                Cancelar
              </button>
            </div>
          ) : (
            <button type="button" className="google-login" disabled={busy} onClick={() => void loginWithBrowser()}>
              <GoogleLogo /> Continuar com o Google
            </button>
          )}
          <p className="auth-divider">
            <span>ou com email</span>
          </p>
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

/** O "G" da Google, nas cores oficiais. */
function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}
