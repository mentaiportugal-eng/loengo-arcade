import { useState, type FormEvent } from "react";

import type { Schemas } from "@loengo/api-client";
import { formatPrice, parseKwanza } from "@loengo/core";
import { IconBack, IconCheck } from "../icons";
import { Loading } from "../Shell";

import { api } from "./env";
import { GameImages } from "./GameImages";
import { useAsync } from "./useAsync";
import { GameLoginSettings } from "./GameLoginSettings";
import { GameStats } from "./GameStats";
import { apiDetail, errorText, label } from "./labels";
import { uploadBuild, waitForProcessing } from "./uploadBuild";
import { AppLink } from "../runtime";
import { usePortal } from "./env";

type Game = Schemas["DevGameOut"];
type Release = Game["releases"][number];

/** Iguais às validações do backend (MIN_PRICE_MINOR / limite em GameUpdateIn). */
const MIN_PRICE_MINOR = 5_000;
const MAX_PRICE_MINOR = 100_000_000;

export function DevGamePage({ id }: { id: string }) {
  const { user, ready, LoginRequired, usePageTitle } = usePortal();
  usePageTitle("Portal de criadores");
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired />;
  return <DevGame id={id} />;
}

function DevGame({ id }: { id: string }) {
  const [version, setVersion] = useState(0);
  const reload = () => setVersion((v) => v + 1);
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/dev/games/{game_id}", { params: { path: { game_id: id } } });
    if (!data) throw new Error("not_found");
    return data;
  }, [id, version], { keepPrevious: true });

  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <p role="alert">Jogo não encontrado.</p>;
  return <GameEditor game={state.data} reload={reload} />;
}

function GameEditor({ game, reload }: { game: Game; reload: () => void }) {
  // Aviso vindo do formulário "Novo jogo" (ex.: uma imagem que não foi aceite).
  const { user, navState } = usePortal();
  const notice = navState?.notice ?? null;
  const [message, setMessage] = useState<string | null>(notice);
  const draft = game.status === "draft";

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const csv = (key: string) =>
      String(form.get(key) ?? "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    const price = parseKwanza(String(form.get("price") ?? ""));
    if (price === null || price > MAX_PRICE_MINOR || (price > 0 && price < MIN_PRICE_MINOR)) {
      setMessage(`Preço inválido: 0 (grátis) ou entre ${formatPrice(MIN_PRICE_MINOR)} e ${formatPrice(MAX_PRICE_MINOR)}.`);
      return;
    }
    const { error } = await api.PATCH("/v1/dev/games/{game_id}", {
      params: { path: { game_id: game.id } },
      body: {
        title: String(form.get("title")),
        short_description: String(form.get("short_description")),
        description: String(form.get("description")),
        genres: csv("genres"),
        tags: csv("tags"),
        price_minor: price,
      },
    });
    setMessage(error ? errorText(apiDetail(error)) : "Guardado.");
    if (!error) reload();
  }

  async function submit() {
    const { error } = await api.POST("/v1/dev/games/{game_id}/submit", { params: { path: { game_id: game.id } } });
    setMessage(error ? errorText(apiDetail(error)) : "Submetido para revisão.");
    if (!error) reload();
  }

  return (
    <article>
      <p>
        <AppLink to="/dev" className="back-link">
          <IconBack width={16} height={16} /> Portal
        </AppLink>
      </p>
      <h1>{game.title}</h1>
      <p>
        Preço: <strong data-testid="game-price">{formatPrice(game.price_minor, game.currency)}</strong> · Estado:{" "}
        <strong data-testid="game-status">{label(game.status)}</strong>
        {game.status === "published" && (
          <>
            {" "}
            · <AppLink to={`/games/${game.slug}`}>ver página pública</AppLink>
          </>
        )}
      </p>
      {game.review_note && <p role="note">Nota da revisão: {game.review_note}</p>}
      {message && <p role="status">{message}</p>}

      <details open={draft}>
        <summary>Informação do jogo</summary>
        <form className="stack-form" onSubmit={save}>
          <fieldset disabled={!draft}>
            <label>
              Título
              <input name="title" defaultValue={game.title} required minLength={2} maxLength={120} />
            </label>
            <label>
              Descrição curta
              <input name="short_description" defaultValue={game.short_description} maxLength={280} />
            </label>
            <label>
              Descrição
              <textarea name="description" defaultValue={game.description} rows={5} maxLength={10000} />
            </label>
            <label>
              Géneros (separados por vírgulas)
              <input name="genres" defaultValue={game.genres.join(", ")} />
            </label>
            <label>
              Etiquetas (separadas por vírgulas)
              <input name="tags" defaultValue={game.tags.join(", ")} />
            </label>
            <label>
              Preço em Kwanza (0 = grátis)
              <input
                name="price"
                inputMode="decimal"
                defaultValue={game.price_minor > 0 ? String(game.price_minor / 100).replace(".", ",") : "0"}
              />
              <span className="muted">
                Jogos pagos são vendidos por Multicaixa Express. A versão web deixa de ser pública: só quem compra
                recebe acesso.
              </span>
            </label>
            <button type="submit">Guardar</button>
          </fieldset>
        </form>
      </details>

      <GameImages
        gameId={game.id}
        coverUrl={game.cover_url}
        bannerUrl={game.banner_url}
        // Em rascunho; um admin pode trocar as imagens de um jogo já publicado.
        editable={draft || user?.role === "admin"}
        onChange={reload}
      />

      <h2>Plataformas</h2>
      {game.releases.length === 0 && <p>Ainda sem plataformas.</p>}
      {game.releases.map((r) => (
        <ReleaseCard key={r.id} release={r} onChange={reload} />
      ))}
      {draft && <NewRelease gameId={game.id} onCreated={reload} />}

      {draft && (
        <p>
          <button type="button" onClick={() => void submit()}>
            Submeter para revisão
          </button>
        </p>
      )}

      <GameLoginSettings game={game} onSaved={reload} />

      {game.status === "published" && <GameStats gameId={game.id} />}
    </article>
  );
}

function NewRelease({ gameId, onCreated }: { gameId: string; onCreated: () => void }) {
  const [platform, setPlatform] = useState<"web" | "desktop" | "mobile">("web");
  const [error, setError] = useState<string | null>(null);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const os = platform === "web" ? "any" : String(form.get("os"));
    const storeUrl = String(form.get("store_url") ?? "") || undefined;
    const { error: err } = await api.POST("/v1/dev/games/{game_id}/releases", {
      params: { path: { game_id: gameId } },
      body: { platform, os: os as never, store_url: storeUrl },
    });
    if (err) setError(errorText(apiDetail(err) ?? "invalid_input"));
    else {
      setError(null);
      onCreated();
    }
  }

  return (
    <form className="inline-form" onSubmit={create}>
      <select value={platform} onChange={(e) => setPlatform(e.target.value as typeof platform)} aria-label="Plataforma">
        <option value="web">Web</option>
        <option value="desktop">Desktop</option>
        <option value="mobile">Mobile</option>
      </select>
      {platform === "web" && (
        <input
          name="store_url"
          type="url"
          pattern="https://.*"
          placeholder="https://… (endereço do jogo; vazio = enviar .zip)"
          aria-label="Endereço do jogo"
        />
      )}
      {platform === "desktop" && (
        <>
          <select name="os" aria-label="Sistema operativo">
            <option value="windows">Windows</option>
            <option value="macos">macOS</option>
            <option value="linux">Linux</option>
          </select>
          <input
            name="store_url"
            type="url"
            pattern="https://.*"
            placeholder="https://… (link de download do instalador)"
            aria-label="Link de download"
            required
          />
        </>
      )}
      {platform === "mobile" && (
        <>
          <select name="os" aria-label="Sistema">
            <option value="android">Android</option>
            <option value="ios">iOS</option>
          </select>
          <input name="store_url" type="url" placeholder="https://play.google.com/store/apps/details?id=…" required />
        </>
      )}
      <button type="submit">Adicionar plataforma</button>
      {error && <span role="alert"> {error}</span>}
      {platform === "web" && (
        <p className="muted dev-hint">
          Com endereço, o jogo abre dentro do Loengo a partir do teu site (que tem de permitir{" "}
          <code>frame-ancestors https://loengo.app</code>). Sem endereço, envias o .zip depois de adicionar a plataforma.
        </p>
      )}
      {platform === "desktop" && (
        <p className="muted dev-hint">
          Um link por sistema operativo: o instalador (.exe, .dmg, .AppImage, .deb…) no teu site, no GitHub Releases ou no
          itch.io. Adiciona a plataforma outra vez para cada sistema. Os jogadores veem primeiro o botão do sistema deles.
        </p>
      )}
    </form>
  );
}

function ReleaseCard({ release, onChange }: { release: Release; onChange: () => void }) {
  const title =
    release.platform === "web"
      ? "Web"
      : `${release.platform === "desktop" ? "Desktop" : "Mobile"} · ${OS_NAME[release.os] ?? release.os}`;
  return (
    <section className="card" data-testid={`release-${release.platform}-${release.os}`}>
      <h3>
        {title} <span className="muted">({label(release.status)})</span>
      </h3>
      {release.platform === "mobile" ? (
        <p>
          Loja:{" "}
          <a href={release.store_url ?? "#"} target="_blank" rel="noopener noreferrer">
            {release.store_url}
          </a>
        </p>
      ) : release.store_url ? (
        <DownloadLink release={release} onChange={onChange} />
      ) : (
        <>
          <BuildsTable release={release} onChange={onChange} />
          <UploadForm release={release} onDone={onChange} />
        </>
      )}
    </section>
  );
}

const OS_NAME: Record<string, string> = { windows: "Windows", macos: "macOS", linux: "Linux", android: "Android", ios: "iOS" };

/** Web com endereço ou Desktop com link de download: mostra o link e deixa corrigi-lo. */
function DownloadLink({ release, onChange }: { release: Release; onChange: () => void }) {
  const web = release.platform === "web";
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const url = String(new FormData(event.currentTarget).get("store_url") ?? "");
    const { error: err } = await api.PATCH("/v1/dev/releases/{release_id}", {
      params: { path: { release_id: release.id } },
      body: { store_url: url },
    });
    if (err) setError(errorText(apiDetail(err) ?? "invalid_input"));
    else {
      setError(null);
      setEditing(false);
      onChange();
    }
  }

  return editing ? (
    <form className="inline-form" onSubmit={save}>
      <input
        name="store_url"
        type="url"
        pattern="https://.*"
        defaultValue={release.store_url ?? ""}
        required
        aria-label={web ? "Endereço do jogo" : "Link de download"}
      />
      <button type="submit">Guardar</button>
      <button type="button" className="btn-ghost" onClick={() => setEditing(false)}>
        Cancelar
      </button>
      {error && <span role="alert"> {error}</span>}
    </form>
  ) : (
    <p>
      {web ? "Site do jogo" : "Download"}:{" "}
      <a href={release.store_url ?? "#"} target="_blank" rel="noopener noreferrer">
        {release.store_url}
      </a>{" "}
      <button type="button" className="link" onClick={() => setEditing(true)}>
        Alterar
      </button>
    </p>
  );
}

function BuildsTable({ release, onChange }: { release: Release; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  if (release.builds.length === 0 && release.uploads.length === 0) return <p>Ainda sem builds.</p>;

  async function act(action: "activate" | "promote", buildId: string) {
    const params = { params: { path: { build_id: buildId } } };
    const { error: err } =
      action === "activate"
        ? await api.POST("/v1/dev/builds/{build_id}/activate", params)
        : await api.POST("/v1/dev/builds/{build_id}/promote", params);
    if (err) setError(errorText(apiDetail(err)));
    else onChange();
  }

  const failedUploads = release.uploads.filter((u) => u.status !== "ready");
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {release.builds.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Versão</th>
              <th>Canal</th>
              <th>Antivírus</th>
              <th>Revisão</th>
              <th>Ativa</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {release.builds.map((b) => (
              <tr key={b.id} data-testid={`build-${b.version}`}>
                <td>{b.version}</td>
                <td>{label(b.channel)}</td>
                <td>{label(b.scan_status)}</td>
                <td>
                  {label(b.review_status)}
                  {b.review_note && <span className="muted"> — {b.review_note}</span>}
                </td>
                <td>{b.is_current ? <IconCheck width={16} height={16} aria-label="versão atual" /> : ""}</td>
                <td>
                  {b.preview_url && (
                    <a href={b.preview_url} target="_blank" rel="noopener noreferrer">
                      testar
                    </a>
                  )}{" "}
                  {b.review_status === "approved" && !b.is_current && (
                    <button type="button" onClick={() => void act("activate", b.id)}>
                      Ativar
                    </button>
                  )}{" "}
                  {b.review_status === "approved" && b.channel === "beta" && (
                    <button type="button" onClick={() => void act("promote", b.id)}>
                      Promover a estável
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {failedUploads.length > 0 && (
        <ul className="muted">
          {failedUploads.map((u) => (
            <li key={u.id} data-testid={`upload-${u.version}`}>
              Upload {u.version}: {label(u.status)}
              {u.error && <> — {errorText(u.error)}</>}
              {u.detail && <> ({u.detail})</>}
              {u.status === "pending_upload" && (
                <>
                  {" "}
                  <button
                    type="button"
                    onClick={async () => {
                      await api.DELETE("/v1/dev/uploads/{upload_id}", { params: { path: { upload_id: u.id } } });
                      onChange();
                    }}
                  >
                    Cancelar envio
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function UploadForm({ release, onDone }: { release: Release; onDone: () => void }) {
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const desktop = release.platform === "desktop";

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) return setError("Escolhe um ficheiro .zip.");
    setError(null);
    setProgress("A preparar envio…");
    try {
      const params = desktop
        ? {
            executable: String(form.get("executable")),
            args: String(form.get("args") ?? "")
              .split("\n")
              .map((a) => a.trim())
              .filter(Boolean),
            arch: String(form.get("arch")) as "x86_64" | "aarch64",
            channel: String(form.get("channel")) as "stable" | "beta",
          }
        : { entry_path: String(form.get("entry_path") || "index.html") };
      const upload = await uploadBuild(release.id, file, String(form.get("version")), params, (sent, total, resumed) =>
        setProgress(`${resumed ? "A retomar envio" : "A enviar"}… ${Math.floor((sent / total) * 100)}%`),
      );
      setProgress("Enviado. A verificar (antivírus e validação)…");
      const result = await waitForProcessing(upload.id);
      setProgress(result.status === "ready" ? "Build pronta: aguarda revisão." : null);
      if (result.status !== "ready") setError(`${errorText(result.error)}${result.detail ? ` (${result.detail})` : ""}`);
      formEl.reset();
      onDone();
    } catch (err) {
      setProgress(null);
      // fetch lança TypeError em falhas de rede; o envio pode ser retomado.
      setError(errorText(err instanceof TypeError ? "network_error" : err instanceof Error ? err.message : String(err)));
    }
  }

  return (
    <form className="inline-form" onSubmit={onSubmit} data-testid={`upload-form-${release.platform}`}>
      <input name="version" placeholder="versão (ex.: 1.0.0)" required pattern="[0-9A-Za-z][0-9A-Za-z.+\-]{0,63}" />
      {desktop ? (
        <>
          <input name="executable" placeholder="executável (ex.: bin/MeuJogo.exe)" required />
          <select name="arch" aria-label="Arquitetura">
            <option value="x86_64">x86_64</option>
            <option value="aarch64">aarch64</option>
          </select>
          <select name="channel" aria-label="Canal">
            <option value="stable">estável</option>
            <option value="beta">beta (só para quem ativar)</option>
          </select>
          <textarea name="args" placeholder="argumentos (um por linha)" rows={1} />
        </>
      ) : (
        <input name="entry_path" placeholder="index.html" />
      )}
      <input name="file" type="file" accept=".zip,application/zip" required aria-label="Ficheiro zip" />
      <button type="submit" disabled={progress?.startsWith("A enviar") ?? false}>
        Enviar build
      </button>
      {progress && <span role="status"> {progress}</span>}
      {error && <span role="alert"> {error}</span>}
    </form>
  );
}
