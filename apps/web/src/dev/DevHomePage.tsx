import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "../pages/AuthPages";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";
import { IMAGE_SPECS, uploadGameImage } from "./images";
import { JoinStudio, StudioMembers } from "./StudioTeam";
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
  const { user } = useAuth();
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [openMembers, setOpenMembers] = useState<string | null>(null);
  const state = useAsync(async () => {
    const [studios, games] = await Promise.all([api.GET("/v1/dev/studios"), api.GET("/v1/dev/games")]);
    if (!studios.data || !games.data) throw new Error("load_failed");
    return { studios: studios.data, games: games.data };
  }, [version], { keepPrevious: true });

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Não foi possível carregar o portal.</p>;
  const { studios, games } = state.data;
  const personal = studios.find((s) => s.personal);
  const teams = studios.filter((s) => !s.personal);
  const reload = () => setVersion((v) => v + 1);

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
    // Vazio = em nome próprio (a API cria o estúdio pessoal no primeiro jogo).
    const studioId = String(form.get("studio_id") ?? "");
    const { data, error: err } = await api.POST("/v1/dev/games", {
      body: {
        studio_id: studioId || null,
        slug: String(form.get("slug")),
        title: String(form.get("title")),
        short_description: String(form.get("short_description") ?? ""),
      },
    });
    if (!data) {
      setError(errorText(apiDetail(err) ?? "invalid_input"));
      return;
    }
    // Imagens escolhidas já no formulário (também se podem juntar depois, na página do jogo).
    const problems: string[] = [];
    for (const kind of ["cover", "banner"] as const) {
      const file = form.get(kind);
      if (file instanceof File && file.size > 0) {
        const imageError = await uploadGameImage(data.id, kind, file);
        if (imageError) problems.push(`${IMAGE_SPECS[kind].label}: ${errorText(imageError)}`);
      }
    }
    navigate(`/dev/games/${data.id}`, problems.length ? { state: { notice: problems.join(" ") } } : undefined);
  }

  return (
    <section>
      <div className="page-head">
        <h1>Portal de criadores</h1>
        <Link to="/dev/docs">Documentação</Link>
      </div>
      {error && <p role="alert">{error}</p>}

      {games.length === 0 && (
        <ol className="dev-steps">
          <li>
            <strong>Escolhe em nome de quem publicas</strong>: em nome próprio, num estúdio teu ou num
            estúdio onde entraste (o dono aceita o teu pedido).
          </li>
          <li>
            <strong>Cria o jogo</strong> e envia a versão Web (.zip com index.html), Desktop ou os links das lojas.
          </li>
          <li>
            <strong>Submete para revisão.</strong> Depois de aprovado, o jogo aparece no Hub.
          </li>
        </ol>
      )}

      <h2>Jogos</h2>
      {games.length === 0 ? (
        <p>Ainda não tens jogos.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Jogo</th>
              <th>Publicado por</th>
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
                <td>{g.studio.personal ? `${g.studio.name} (nome próprio)` : g.studio.name}</td>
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
          Publicar em nome de
          <select name="studio_id" defaultValue="">
            <option value="">{personal?.name ?? user?.display_name ?? "Eu"} (nome próprio)</option>
            {teams.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} {s.role === "member" ? "(membro)" : ""}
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
        <label>
          {IMAGE_SPECS.cover.label} <span className="subtle">({IMAGE_SPECS.cover.hint})</span>
          <input name="cover" type="file" accept="image/jpeg,image/png,image/webp" />
        </label>
        <label>
          {IMAGE_SPECS.banner.label} <span className="subtle">({IMAGE_SPECS.banner.hint})</span>
          <input name="banner" type="file" accept="image/jpeg,image/png,image/webp" />
        </label>
        <button type="submit">Criar jogo (rascunho)</button>
      </form>

      <h2>Estúdios</h2>
      <p className="muted">
        Um estúdio junta vários criadores: todos os membros publicam e gerem os jogos do estúdio; só o dono
        aceita ou recusa quem pede para entrar.
      </p>
      {teams.length > 0 && (
        <ul className="dev-studio-list">
          {teams.map((s) => (
            <li key={s.id}>
              <div className="studio-row">
                <span>
                  <strong>{s.name}</strong> <span className="muted">({s.slug})</span>{" "}
                  <span className="studio-status">{label(s.role)}</span>
                </span>
                {s.role === "owner" && (
                  <button
                    type="button"
                    className="link"
                    aria-expanded={openMembers === s.id}
                    onClick={() => setOpenMembers(openMembers === s.id ? null : s.id)}
                  >
                    Membros
                    {(s.pending_requests ?? 0) > 0 && (
                      <span className="studio-pending">
                        {s.pending_requests} {s.pending_requests === 1 ? "pedido" : "pedidos"}
                      </span>
                    )}
                  </button>
                )}
                {s.role === "member" && (
                  <button
                    type="button"
                    className="link"
                    onClick={async () => {
                      if (!confirm(`Sair de ${s.name}? Os jogos ficam no estúdio.`)) return;
                      await api.DELETE("/v1/dev/memberships/{studio_id}", { params: { path: { studio_id: s.id } } });
                      reload();
                    }}
                  >
                    Sair
                  </button>
                )}
              </div>
              {openMembers === s.id && <StudioMembers studioId={s.id} onChange={reload} />}
            </li>
          ))}
        </ul>
      )}
      <div className="studio-forms">
        <div>
          <h3>Criar um estúdio</h3>
          <StudioForm onSubmit={createStudio} first={teams.length === 0} />
        </div>
        <div>
          <h3>Entrar num estúdio</h3>
          <JoinStudio onChange={reload} />
        </div>
      </div>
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
      <button type="submit">
        {first ? "Criar estúdio" : "Criar outro estúdio"}
      </button>
    </form>
  );
}
