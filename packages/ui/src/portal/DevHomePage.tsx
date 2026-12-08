import { useEffect, useState, type FormEvent } from "react";

import { CoverArt } from "../Cover";
import { IconImage, IconPlus } from "../icons";
import { Loading } from "../Shell";

import { api } from "./env";
import { useAsync } from "./useAsync";
import { apiDetail, errorText, label } from "./labels";
import { IMAGE_SPECS, uploadGameImage, type ImageKind } from "./images";
import { JoinStudio, StudioMembers } from "./StudioTeam";
import { AppLink } from "../runtime";
import { usePortal } from "./env";

export function DevHomePage() {
  const { user, ready, LoginRequired, usePageTitle } = usePortal();
  usePageTitle("Portal de criadores");
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired message="Entra para publicares os teus jogos." />;
  return <DevHome />;
}

function DevHome() {
  const { user, navigate, docsHref } = usePortal();
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [openMembers, setOpenMembers] = useState<string | null>(null);
  const [creating, setCreating] = useState<boolean | null>(null);
  const state = useAsync(async () => {
    const [studios, games] = await Promise.all([api.GET("/v1/dev/studios"), api.GET("/v1/dev/games")]);
    if (!studios.data || !games.data) throw new Error("load_failed");
    return { studios: studios.data, games: games.data };
  }, [version], { keepPrevious: true });

  if (state.status === "loading") return <Loading />;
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
    const releases = releasesFromForm(form);
    for (const platform of ["desktop", "mobile"] as const) {
      if (form.get(`platform_${platform}`) && !releases.some((r) => r.platform === platform)) {
        setFormError(
          platform === "desktop"
            ? "Desktop: indica o link de download de pelo menos um sistema."
            : "Mobile: indica o link de pelo menos uma loja.",
        );
        return;
      }
    }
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
      setFormError(errorText(apiDetail(err) ?? "invalid_input"));
      return;
    }
    setFormError(null);
    // Imagens escolhidas já no formulário (também se podem juntar depois, na página do jogo).
    const problems: string[] = [];
    // Plataformas escolhidas no formulário (também se podem juntar depois).
    for (const release of releases) {
      const { error: releaseError } = await api.POST("/v1/dev/games/{game_id}/releases", {
        params: { path: { game_id: data.id } },
        body: release,
      });
      if (releaseError) problems.push(`${releaseLabel(release)}: ${errorText(apiDetail(releaseError) ?? "invalid_input")}`);
    }
    for (const kind of ["cover", "banner"] as const) {
      const file = form.get(kind);
      if (file instanceof File && file.size > 0) {
        const imageError = await uploadGameImage(data.id, kind, file);
        if (imageError) problems.push(`${IMAGE_SPECS[kind].label}: ${errorText(imageError)}`);
      }
    }
    navigate(`/dev/games/${data.id}`, problems.length ? { notice: problems.join(" ") } : undefined);
  }

  return (
    <section className="dev-home">
      <header className="dev-head">
        <div>
          <h1>Portal de criadores</h1>
          <p className="muted">Publica e gere os teus jogos no Loengo: na web, no PC e nas lojas.</p>
        </div>
        <div className="dev-head-actions">
          <AppLink to={docsHref} className="btn">
            Documentação
          </AppLink>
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
          error={formError}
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
              <AppLink to={`/dev/games/${g.id}`} className="dev-game">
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
              </AppLink>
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

type NewRelease = { platform: "web" | "desktop" | "mobile"; os: "any" | "windows" | "macos" | "linux" | "android" | "ios"; store_url?: string };

const DESKTOP_OSES = [
  { os: "windows", label: "Windows", placeholder: "https://…/Jogo-Setup.exe" },
  { os: "macos", label: "macOS", placeholder: "https://…/Jogo.dmg" },
  { os: "linux", label: "Linux", placeholder: "https://…/Jogo.AppImage" },
] as const;

const MOBILE_OSES = [
  { os: "android", label: "Android", placeholder: "https://play.google.com/store/apps/details?id=…" },
  { os: "ios", label: "iOS", placeholder: "https://apps.apple.com/app/id…" },
] as const;

const OS_LABEL: Record<string, string> = Object.fromEntries(
  [...DESKTOP_OSES, ...MOBILE_OSES].map((o) => [o.os, o.label]),
);

function releaseLabel(r: NewRelease): string {
  return r.platform === "web" ? "Web" : `${PLATFORM_LABEL[r.platform]} · ${OS_LABEL[r.os] ?? r.os}`;
}

/** As plataformas marcadas no formulário "Novo jogo" (Desktop e Mobile: uma por link preenchido). */
function releasesFromForm(form: FormData): NewRelease[] {
  const out: NewRelease[] = [];
  const link = (name: string) => String(form.get(name) ?? "").trim();
  if (form.get("platform_web")) {
    // Com endereço: o jogo está no site do estúdio. Sem ele: envia-se o .zip na página do jogo.
    const url = link("web_url");
    out.push(url ? { platform: "web", os: "any", store_url: url } : { platform: "web", os: "any" });
  }
  if (form.get("platform_desktop")) {
    for (const { os } of DESKTOP_OSES) {
      const url = link(`desktop_${os}`);
      if (url) out.push({ platform: "desktop", os, store_url: url });
    }
  }
  if (form.get("platform_mobile")) {
    for (const { os } of MOBILE_OSES) {
      const url = link(`mobile_${os}`);
      if (url) out.push({ platform: "mobile", os, store_url: url });
    }
  }
  return out;
}

/** Onde se joga: Web (browser), Desktop (PC, link por sistema) e/ou Mobile (lojas). */
function PlatformPicker() {
  const [web, setWeb] = useState(false);
  const [desktop, setDesktop] = useState(false);
  const [mobile, setMobile] = useState(false);
  return (
    <fieldset className="dev-platforms">
      <legend>
        Plataformas <span className="subtle">(podes juntar mais depois)</span>
      </legend>
      <div className="dev-platform-options">
        <label className={web ? "dev-platform-option is-on" : "dev-platform-option"}>
          <input type="checkbox" name="platform_web" checked={web} onChange={(e) => setWeb(e.target.checked)} />
          <span>
            <strong>Web (browser)</strong>
            <span className="subtle">Joga-se no browser e no launcher: no teu site ou alojado no Loengo (.zip).</span>
          </span>
        </label>
        <label className={desktop ? "dev-platform-option is-on" : "dev-platform-option"}>
          <input
            type="checkbox"
            name="platform_desktop"
            checked={desktop}
            onChange={(e) => setDesktop(e.target.checked)}
          />
          <span>
            <strong>Desktop (PC)</strong>
            <span className="subtle">Windows, macOS ou Linux, com o link de download do instalador.</span>
          </span>
        </label>
        <label className={mobile ? "dev-platform-option is-on" : "dev-platform-option"}>
          <input type="checkbox" name="platform_mobile" checked={mobile} onChange={(e) => setMobile(e.target.checked)} />
          <span>
            <strong>Mobile (lojas)</strong>
            <span className="subtle">Android ou iOS, com o link da Google Play ou da App Store.</span>
          </span>
        </label>
      </div>
      {web && (
        <div className="dev-platform-links">
          <label>
            <span>Endereço</span>
            <input name="web_url" type="url" pattern="https://.*" placeholder="https://o-teu-site.ao/jogo/" />
          </label>
          <p className="subtle">
            O jogo abre dentro do Loengo. O teu site tem de permitir <code>frame-ancestors https://loengo.app</code>.
            Deixa vazio se vais enviar o .zip na página do jogo.
          </p>
        </div>
      )}
      {desktop && (
        <div className="dev-platform-links">
          <p className="subtle">Preenche o link de cada sistema que o jogo suporta (pelo menos um).</p>
          {DESKTOP_OSES.map(({ os, label: name, placeholder }) => (
            <label key={os}>
              <span>{name}</span>
              <input name={`desktop_${os}`} type="url" pattern="https://.*" placeholder={placeholder} />
            </label>
          ))}
        </div>
      )}
      {mobile && (
        <div className="dev-platform-links">
          <p className="subtle">Preenche o link de cada loja onde o jogo está (pelo menos um).</p>
          {MOBILE_OSES.map(({ os, label: name, placeholder }) => (
            <label key={os}>
              <span>{name}</span>
              <input name={`mobile_${os}`} type="url" pattern="https://.*" placeholder={placeholder} />
            </label>
          ))}
        </div>
      )}
    </fieldset>
  );
}

/** Novo jogo: dados à esquerda, capa e banner (com pré-visualização) à direita. */
function NewGameForm({
  personalName,
  teams,
  onSubmit,
  onCancel,
  error,
}: {
  personalName: string;
  teams: { id: string; name: string; role?: string | null }[];
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  onCancel?: () => void;
  error?: string | null;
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
      <PlatformPicker />
      {error && (
        <p role="alert" className="dev-form-error">
          {error}
        </p>
      )}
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
