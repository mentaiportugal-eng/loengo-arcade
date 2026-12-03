import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";

export function DevHomePage() {
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <Navigate to="/login?next=%2Fdev" replace />;
  return <DevHome />;
}

function DevHome() {
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const state = useAsync(async () => {
    const [studios, games] = await Promise.all([api.GET("/v1/dev/studios"), api.GET("/v1/dev/games")]);
    if (!studios.data || !games.data) throw new Error("load_failed");
    return { studios: studios.data, games: games.data };
  }, [version], { keepPrevious: true });

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Não foi possível carregar o portal.</p>;
  const { studios, games } = state.data;

  async function createStudio(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const { error: err } = await api.POST("/v1/dev/studios", {
      body: { name: String(form.get("name")), slug: String(form.get("slug")) },
    });
    if (err) setError(errorText(apiDetail(err) ?? "invalid_input"));
    else {
      setError(null);
      setVersion((v) => v + 1);
    }
  }

  async function createGame(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const { data, error: err } = await api.POST("/v1/dev/games", {
      body: {
        studio_id: String(form.get("studio_id")),
        slug: String(form.get("slug")),
        title: String(form.get("title")),
        short_description: String(form.get("short_description") ?? ""),
      },
    });
    if (data) navigate(`/dev/games/${data.id}`);
    else setError(errorText(apiDetail(err) ?? "invalid_input"));
  }

  return (
    <section>
      <h1>Portal de criadores</h1>
      {error && <p role="alert">{error}</p>}

      <h2>Estúdios</h2>
      {studios.length > 0 && (
        <ul>
          {studios.map((s) => (
            <li key={s.id}>
              {s.name} <span className="muted">({s.slug})</span>
            </li>
          ))}
        </ul>
      )}
      <form className="inline-form" onSubmit={createStudio}>
        <input name="name" placeholder="Nome do estúdio" required minLength={2} />
        <input name="slug" placeholder="identificador (ex.: meu-estudio)" required pattern="[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?" />
        <button type="submit">Criar estúdio</button>
      </form>

      {studios.length > 0 && (
        <>
          <h2>Jogos</h2>
          {games.length === 0 ? (
            <p>Ainda não tens jogos.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Jogo</th>
                  <th>Estúdio</th>
                  <th>Plataformas</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {games.map((g) => (
                  <tr key={g.id}>
                    <td>
                      <Link to={`/dev/games/${g.id}`}>{g.title}</Link>
                    </td>
                    <td>{g.studio.name}</td>
                    <td>{g.platforms.join(", ") || "—"}</td>
                    <td>{label(g.status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <h3>Novo jogo</h3>
          <form className="stack-form" onSubmit={createGame}>
            <label>
              Estúdio
              <select name="studio_id">
                {studios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Título
              <input name="title" required minLength={2} maxLength={120} />
            </label>
            <label>
              Identificador (usado no URL e no subdomínio do jogo)
              <input name="slug" required pattern="[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?" />
            </label>
            <label>
              Descrição curta
              <input name="short_description" maxLength={280} />
            </label>
            <button type="submit">Criar jogo (rascunho)</button>
          </form>
        </>
      )}
    </section>
  );
}
