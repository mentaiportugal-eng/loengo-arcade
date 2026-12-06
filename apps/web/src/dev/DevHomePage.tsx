import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "../pages/AuthPages";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";
import { usePrivatePage } from "../seo";

export function DevHomePage() {
  usePrivatePage("Portal de criadores");
  const { user, ready } = useAuth();
  if (!ready) return <p>A carregar…</p>;
  if (!user) return <LoginRequired message="Entra para publicares os teus jogos." />;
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
      <div className="page-head">
        <h1>Portal de criadores</h1>
        <Link to="/dev/docs">Documentação</Link>
      </div>
      {error && <p role="alert">{error}</p>}

      {studios.length === 0 && (
        <ol className="dev-steps">
          <li>
            <strong>Cria o teu estúdio</strong> — o nome que os jogadores veem nos teus jogos.
          </li>
          <li>
            <strong>Cria o jogo</strong> e envia a versão Web (.zip com index.html), Desktop ou os links das lojas.
          </li>
          <li>
            <strong>Submete para revisão.</strong> Depois de aprovado, o jogo aparece no Hub.
          </li>
        </ol>
      )}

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
      <StudioForm onSubmit={createStudio} first={studios.length === 0} />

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

/** Identificador a partir do nome: "Estúdio Kianda" → "estudio-kianda". */
function slugify(name: string): string {
  return name
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 63);
}

function StudioForm({ onSubmit, first }: { onSubmit: (event: FormEvent<HTMLFormElement>) => void; first: boolean }) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  return (
    <form className="stack-form dev-studio-form" onSubmit={onSubmit}>
      <label>
        Nome do estúdio
        <input
          name="name"
          required
          minLength={2}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            if (!slugEdited) setSlug(slugify(e.target.value));
          }}
        />
      </label>
      <label>
        Identificador <span className="subtle">(usado nos URLs; só minúsculas, números e hífenes)</span>
        <input
          name="slug"
          required
          pattern="[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?"
          value={slug}
          onChange={(e) => {
            setSlug(e.target.value);
            setSlugEdited(true);
          }}
        />
      </label>
      <button type="submit" className={first ? "btn-primary" : ""}>
        {first ? "Criar o meu estúdio" : "Criar outro estúdio"}
      </button>
    </form>
  );
}
