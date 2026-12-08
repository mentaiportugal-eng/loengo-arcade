import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { CoverArt, IconImage, IconPlus } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "../pages/AuthPages";
import { useAsync } from "../hooks/useAsync";
import { apiDetail, errorText, label } from "./labels";
import { IMAGE_SPECS, uploadGameImage, type ImageKind } from "./images";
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
  const [creating, setCreating] = useState<boolean | null>(null);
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
  // Sem jogos, o formulário já vem aberto.
  const showForm = creating ?? games.length === 0;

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
    <section className="dev-home">
      <header className="dev-head">
        <div>
          <h1>Portal de criadores</h1>
          <p className="muted">Publica e gere os teus jogos no Loengo: na web, no PC e nas lojas.</p>
        </div>
        <div className="dev-head-actions">
          <Link to="/dev/docs" className="btn">
            Documentação
          </Link>
          {!showForm && (
            <button type="button" className="btn-primary" onClick={() => setCreating(true)}>
              <IconPlus width={16} height={16} /> Novo jogo
            </button>
          )}
        </div>
      </header>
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

      {showForm && (
        <NewGameForm
          personalName={`${personal?.name ?? user?.display_name ?? "Eu"} (nome próprio)`}
          teams={teams}
          onSubmit={createGame}
          onCancel={games.length > 0 ? () => setCreating(false) : undefined}
        />
      )}

      <div className="dev-section-head">
        <h2>Os teus jogos</h2>
        {games.length > 0 && <span className="subtle">{games.length === 1 ? "1 jogo" : `${games.length} jogos`}</span>}
      </div>
      {games.length === 0 ? (
        <p className="muted">Ainda não tens jogos. Cria o primeiro acima.</p>
      ) : (
        <ul className="dev-games">
          {games.map((g) => (
            <li key={g.id}>
              <Link to={`/dev/games/${g.id}`} className="dev-game">
                <span className="dev-game-cover">
                  <CoverArt slug={g.slug} title={g.title} coverUrl={g.cover_url} showTitle={false} />
                </span>
                <span className="dev-game-body">
                  <strong>{g.title}</strong>
                  <span className="muted">{g.studio.personal ? "Em nome próprio" : g.studio.name}</span>
                  <span className="dev-game-meta">
                    <span className={`dev-status dev-status--${g.status}`}>{label(g.status)}</span>
                    {g.platforms.length === 0 ? (
                      <span className="subtle">Sem plataformas</span>
                    ) : (
                      g.platforms.map((p) => (
                        <span key={p} className="dev-platform">
                          {PLATFORM_LABEL[p] ?? p}
                        </span>
                      ))
                    )}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      <div className="dev-section-head">
        <h2>Estúdios</h2>
      </div>
      <p className="muted dev-lead">
        Um estúdio junta vários criadores: todos os membros publicam e gerem os jogos do estúdio; só o dono
        aceita ou recusa quem pede para entrar.
      </p>
      {teams.length > 0 && (
        <ul className="dev-studio-list">
          {teams.map((s) => (
            <li key={s.id}>
              <div className="studio-row">
                <span className="studio-name">
                  <span className="baga-avatar" aria-hidden="true">
                    {s.name.slice(0, 2).toUpperCase()}
                  </span>
                  <span>
                    <strong>{s.name}</strong> <span className="muted">@{s.slug}</span>
                  </span>
                  <span className="studio-status">{label(s.role)}</span>
                </span>
                {s.role === "owner" && (
                  <button
                    type="button"
                    className="btn-sm"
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
                    className="btn-sm btn-ghost"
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
        <div className="dev-panel">
          <h3>Criar um estúdio</h3>
          <StudioForm onSubmit={createStudio} first={teams.length === 0} />
        </div>
        <div className="dev-panel">
          <h3>Entrar num estúdio</h3>
          <JoinStudio onChange={reload} />
        </div>
      </div>
    </section>
  );
}

const PLATFORM_LABEL: Record<string, string> = { web: "Web", desktop: "Desktop", mobile: "Mobile" };

/** Novo jogo: dados à esquerda, capa e banner (com pré-visualização) à direita. */
function NewGameForm({
  personalName,
  teams,
  onSubmit,
  onCancel,
}: {
  personalName: string;
  teams: { id: string; name: string; role?: string | null }[];
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  onCancel?: () => void;
}) {
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <form
      className="dev-panel dev-new-game"
      onSubmit={async (e) => {
        setBusy(true);
        try {
          await onSubmit(e);
        } finally {
          setBusy(false);
        }
      }}
    >
      <h2>Novo jogo</h2>
      <div className="dev-new-game-grid">
        <div className="stack-form">
          <label>
            Publicar em nome de
            <select name="studio_id" defaultValue="">
              <option value="">{personalName}</option>
              {teams.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} {s.role === "member" ? "(membro)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Título
            <input
              name="title"
              required
              minLength={2}
              maxLength={120}
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                if (!slugEdited) setSlug(slugify(e.target.value));
              }}
            />
          </label>
          <label>
            Identificador
            <span className="subtle">Usado no URL (loengo.app/games/{slug || "o-teu-jogo"}). Não muda depois.</span>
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
          <label>
            Descrição curta
            <span className="subtle">Uma frase: aparece nos cartões e nas partilhas.</span>
            <textarea name="short_description" maxLength={280} rows={3} />
          </label>
        </div>
        <div className="dev-images">
          <ImagePick kind="cover" />
          <ImagePick kind="banner" />
        </div>
      </div>
      <div className="dev-form-actions">
        <button type="submit" disabled={busy}>
          {busy ? "A criar…" : "Criar jogo (rascunho)"}
        </button>
        {onCancel && (
          <button type="button" className="btn-ghost" onClick={onCancel}>
            Cancelar
          </button>
        )}
      </div>
    </form>
  );
}

/** Escolher uma imagem, com pré-visualização no formato final. */
function ImagePick({ kind }: { kind: ImageKind }) {
  const spec = IMAGE_SPECS[kind];
  const [preview, setPreview] = useState<string | null>(null);
  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview]);
  return (
    <label className={`dev-image dev-image--${kind}`}>
      <span>
        {spec.label} <span className="subtle">(opcional)</span>
      </span>
      <span className="dev-image-drop" style={{ aspectRatio: `${spec.width} / ${spec.height}` }}>
        {preview ? (
          <img src={preview} alt="" />
        ) : (
          <span className="subtle">
            <IconImage width={20} height={20} />
            <br />
            Escolher imagem
          </span>
        )}
      </span>
      <span className="subtle dev-image-hint">{spec.hint}</span>
      <input
        name={kind}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="visually-hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          setPreview(file ? URL.createObjectURL(file) : null);
        }}
      />
    </label>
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
