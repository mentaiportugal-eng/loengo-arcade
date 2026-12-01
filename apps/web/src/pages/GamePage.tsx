import { useState } from "react";
import { Link, useLocation, useParams } from "react-router";

import type { Schemas } from "@anhara/api-client";
import { detectMobileOs, orderByPreferredOs } from "@anhara/core";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { NotFoundError, useAsync } from "../hooks/useAsync";

type Release = Schemas["GameDetail"]["releases"][number];
type WebRelease = Extract<Release, { platform: "web" }>;
type DesktopRelease = Extract<Release, { platform: "desktop" }>;
type MobileRelease = Extract<Release, { platform: "mobile" }>;

const OS_LABEL: Record<string, string> = {
  windows: "Windows",
  linux: "Linux",
  macos: "macOS",
  android: "Android",
  ios: "iOS",
  any: "Todas",
};
const STORE_LABEL: Record<MobileRelease["store"], string> = {
  google_play: "Google Play",
  app_store: "App Store",
  external: "Download externo",
};

export async function loadGame(slug: string, signal: AbortSignal): Promise<Schemas["GameDetail"]> {
  const { data, response } = await api.GET("/v1/games/{slug}", { params: { path: { slug } }, signal });
  if (response.status === 404 || response.status === 422) throw new NotFoundError(slug);
  if (!data) throw new Error(`HTTP ${response.status}`);
  return data;
}

export function GamePage() {
  const { slug = "" } = useParams();
  const state = useAsync((signal) => loadGame(slug, signal), [slug]);

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") {
    return <p role="alert">{state.error.includes("NotFound") ? "Jogo não encontrado." : "Erro ao carregar o jogo."}</p>;
  }

  const game = state.data;
  const web = game.releases.filter((r): r is WebRelease => r.platform === "web");
  const desktop = game.releases.filter((r): r is DesktopRelease => r.platform === "desktop");
  const mobile = game.releases.filter((r): r is MobileRelease => r.platform === "mobile");

  return (
    <article>
      <h1>{game.title}</h1>
      <p className="muted">
        por {game.studio.name}
        {game.genres.length > 0 && <> · {game.genres.join(", ")}</>}
      </p>
      <p>{game.description || game.short_description}</p>
      <LibraryButton gameId={game.id} />

      {web.length > 0 && <WebSection slug={game.slug} release={web[0]!} />}
      {desktop.length > 0 && <DesktopSection releases={desktop} />}
      {mobile.length > 0 && <MobileSection releases={mobile} />}
      {game.releases.length === 0 && <p>Este jogo ainda não tem versões disponíveis.</p>}
    </article>
  );
}

function LibraryButton({ gameId }: { gameId: string }) {
  const { user } = useAuth();
  const location = useLocation();
  const [status, setStatus] = useState<"idle" | "saving" | "added" | "error">("idle");

  if (!user) {
    return (
      <p>
        <Link to={`/login?next=${encodeURIComponent(location.pathname)}`}>Entra</Link> para adicionar à tua
        biblioteca.
      </p>
    );
  }
  return (
    <p>
      <button
        type="button"
        disabled={status === "saving" || status === "added"}
        onClick={async () => {
          setStatus("saving");
          const { response } = await api.PUT("/v1/library/{game_id}", { params: { path: { game_id: gameId } } });
          setStatus(response.ok ? "added" : "error");
        }}
      >
        {status === "added" ? "Na biblioteca ✓" : "Adicionar à biblioteca"}
      </button>
      {status === "error" && <span role="alert"> Não foi possível adicionar.</span>}
    </p>
  );
}

function WebSection({ slug, release }: { slug: string; release: WebRelease }) {
  return (
    <section>
      <h2>Jogar no browser</h2>
      {release.play_url ? (
        <p>
          <Link to={`/play/${slug}`} className="button">
            ▶ Jogar agora
          </Link>{" "}
          <span className="muted">v{release.version}</span>
        </p>
      ) : (
        <p>A versão web ainda não está disponível.</p>
      )}
    </section>
  );
}

function DesktopSection({ releases }: { releases: DesktopRelease[] }) {
  return (
    <section>
      <h2>Desktop</h2>
      <p>
        Disponível através do cliente Desktop AnharaArcade para {releases.map((r) => OS_LABEL[r.os]).join(", ")}.
      </p>
      {releases.map((r) =>
        r.min_requirements ? (
          <details key={r.id}>
            <summary>Requisitos mínimos ({OS_LABEL[r.os]})</summary>
            <dl className="requirements">
              {Object.entries(r.min_requirements).map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{String(value)}</dd>
                </div>
              ))}
            </dl>
          </details>
        ) : null,
      )}
    </section>
  );
}

function MobileSection({ releases }: { releases: MobileRelease[] }) {
  const preferred = detectMobileOs(navigator.userAgent, navigator.maxTouchPoints);
  const ordered = orderByPreferredOs(releases, preferred);
  return (
    <section>
      <h2>Mobile</h2>
      <ul className="store-links">
        {ordered.map((r) => (
          <li key={r.id}>
            <a href={r.redirect_url} target="_blank" rel="noopener noreferrer">
              {STORE_LABEL[r.store]} ({OS_LABEL[r.os]})
            </a>
            {preferred === r.os && <span className="muted"> — recomendado para este dispositivo</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
