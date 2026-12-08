/** Conta: dados básicos e palavra-passe (mudar, ou definir numa conta criada com Google). */
import { useState, type FormEvent } from "react";
import { Loading } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useAsync } from "../hooks/useAsync";
import { usePrivatePage } from "../seo";
import { LoginRequired } from "./AuthPages";

const MIN_PASSWORD = 10;

export function AccountPage() {
  usePrivatePage("Conta");
  const { user, ready } = useAuth();
  if (!ready) return <Loading />;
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
      <GenresForm />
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

/** Sugestões para quando ainda há poucos jogos publicados (juntam-se aos géneros do catálogo). */
const SUGGESTED = ["ação", "aventura", "arcade", "corrida", "desporto", "educativo", "estratégia", "futebol", "puzzle", "rpg"];

const display = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);

function GenresForm() {
  const [saved, setSaved] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const state = useAsync(async () => {
    const [genres, prefs] = await Promise.all([api.GET("/v1/genres"), api.GET("/v1/me/preferences")]);
    if (!genres.data || !prefs.data) throw new Error("load_failed");
    return { genres: genres.data, favorites: prefs.data.favorite_genres };
  }, []);

  if (state.status !== "ok") {
    return state.status === "error" ? <p role="alert">Não foi possível carregar os géneros.</p> : null;
  }
  const chosen = picked ?? new Set(state.data.favorites);
  const options = [...new Set([...state.data.genres.map((g) => g.name), ...SUGGESTED, ...state.data.favorites])];

  function toggle(name: string) {
    const next = new Set(chosen);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setPicked(next);
    setSaved(null);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { data } = await api.PUT("/v1/me/preferences", { body: { favorite_genres: [...chosen] } });
    if (!data) {
      setError("Não foi possível guardar. Tenta novamente.");
      return;
    }
    setError(null);
    setPicked(new Set(data.favorite_genres));
    setSaved(
      data.favorite_genres.length
        ? "Guardado. Avisamos quando sair um jogo novo destes géneros."
        : "Guardado. Sem géneros escolhidos, só recebes avisos dos estúdios que segues.",
    );
  }

  return (
    <form id="generos" className="stack-form account-genres" onSubmit={save}>
      <h2>Géneros favoritos</h2>
      <p className="muted">Recebes uma notificação quando sair um jogo novo de um destes géneros.</p>
      <div className="genre-chips" role="group" aria-label="Géneros">
        {options.map((name) => (
          <label key={name} className={chosen.has(name) ? "genre-chip on" : "genre-chip"}>
            <input type="checkbox" checked={chosen.has(name)} onChange={() => toggle(name)} />
            {display(name)}
          </label>
        ))}
      </div>
      <button type="submit">Guardar géneros</button>
      {error && <p role="alert">{error}</p>}
      {saved && <p role="status">{saved}</p>}
    </form>
  );
}
