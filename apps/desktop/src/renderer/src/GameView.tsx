import { useEffect, useState } from "react";

import type { Schemas } from "@anhara/api-client";
import type { AppInfo, VerifyReport } from "@anhara/core";

import { api, describeError, formatBytes } from "./api";
import type { Launcher } from "./useLauncher";

type Release = Schemas["GameDetail"]["releases"][number];
type DesktopRelease = Extract<Release, { platform: "desktop" }>;

const OS_LABEL: Record<string, string> = { windows: "Windows", linux: "Linux", macos: "macOS", android: "Android", ios: "iOS" };

export function GameView({
  slug,
  appInfo,
  launcher,
  onBack,
}: {
  slug: string;
  appInfo: AppInfo;
  launcher: Launcher;
  onBack: () => void;
}) {
  const [game, setGame] = useState<Schemas["GameDetail"] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    void api.GET("/v1/games/{slug}", { params: { path: { slug } } }).then(({ data }) => setGame(data ?? null));
  }, [slug]);

  if (!game) return <p>A carregar…</p>;

  const web = game.releases.find((r) => r.platform === "web");
  const desktop = game.releases.filter((r): r is DesktopRelease => r.platform === "desktop");
  const mobile = game.releases.filter((r) => r.platform === "mobile");
  const ownDesktop = desktop.find((r) => r.os === appInfo.os);

  async function run(action: () => Promise<{ ok: boolean; error?: string }>) {
    setMessage(null);
    const result = await action();
    if (!result.ok) setMessage(describeError(result.error ?? "unknown"));
  }

  return (
    <article>
      <button type="button" className="link" onClick={onBack}>
        ← Voltar
      </button>
      <h1>{game.title}</h1>
      <p className="muted">por {game.studio.name}</p>
      <p>{game.description || game.short_description}</p>
      {message && <p role="alert">{message}</p>}

      {web?.platform === "web" && web.play_url && (
        <section>
          <h2>Web</h2>
          <button type="button" onClick={() => run(() => window.anhara.games.playWeb(game.slug))}>
            ▶ Jogar (janela do launcher)
          </button>
        </section>
      )}

      {desktop.length > 0 && (
        <section>
          <h2>Desktop</h2>
          {ownDesktop ? (
            <DesktopActions game={game} release={ownDesktop} launcher={launcher} run={run} setMessage={setMessage} />
          ) : (
            <p>
              Disponível para {desktop.map((r) => OS_LABEL[r.os]).join(", ")}, mas não para o teu sistema (
              {appInfo.os ? OS_LABEL[appInfo.os] : appInfo.platform}).
            </p>
          )}
        </section>
      )}

      {mobile.length > 0 && (
        <section>
          <h2>Mobile</h2>
          <ul>
            {mobile.map(
              (r) =>
                r.platform === "mobile" && (
                  <li key={r.id}>
                    <button type="button" className="link" onClick={() => void window.anhara.openExternal(r.redirect_url)}>
                      {r.store === "google_play" ? "Google Play" : r.store === "app_store" ? "App Store" : "Download"} (
                      {OS_LABEL[r.os]})
                    </button>
                  </li>
                ),
            )}
          </ul>
        </section>
      )}
    </article>
  );
}

function DesktopActions({
  game,
  release,
  launcher,
  run,
  setMessage,
}: {
  game: Schemas["GameDetail"];
  release: DesktopRelease;
  launcher: Launcher;
  run: (action: () => Promise<{ ok: boolean; error?: string }>) => Promise<void>;
  setMessage: (m: string | null) => void;
}) {
  const installed = launcher.installed.find((g) => g.gameId === game.id);
  const progress = launcher.progress[game.slug];
  const state = launcher.runState[game.id];
  const running = state === "starting" || state === "running";
  const error = launcher.lastError[game.slug];
  const [target, setTarget] = useState<Schemas["ReleaseTargetOut"] | null>(null);
  const [betaOptIn, setBetaOptIn] = useState<boolean | null>(null);
  const [checkKey, setCheckKey] = useState(0);
  const installedBuild = installed?.buildId;

  // A versão a instalar depende do jogador (opt-in beta): pergunta-se à API.
  useEffect(() => {
    if (!installedBuild) return;
    void api
      .GET("/v1/releases/{release_id}/target", { params: { path: { release_id: release.id } } })
      .then(({ data }) => setTarget(data ?? null));
    void api.GET("/v1/library").then(({ data }) => {
      setBetaOptIn(data?.find((e) => e.game.id === game.id)?.beta_opt_in ?? false);
    });
  }, [release.id, game.id, installedBuild, checkKey]);

  async function toggleBeta(enabled: boolean) {
    setBetaOptIn(enabled); // otimista; reverte se a API falhar
    const { error: err } = await api.PUT("/v1/library/{game_id}/beta", {
      params: { path: { game_id: game.id } },
      body: { enabled },
    });
    if (err) {
      setBetaOptIn(!enabled);
      return setMessage(describeError("network_error"));
    }
    setCheckKey((k) => k + 1);
  }

  const updateAvailable = installed && target && target.build_id !== installed.buildId;

  async function verify() {
    setMessage("A verificar ficheiros…");
    const result = await window.anhara.games.verify(game.id);
    if (!result.ok) return setMessage(describeError(result.error));
    const report: VerifyReport = result.value;
    setMessage(
      report.corrupted.length === 0
        ? `Todos os ${report.checked} ficheiros estão íntegros.`
        : `Reparados ${report.corrupted.length} ficheiro(s): ${report.corrupted.join(", ")}`,
    );
  }

  if (progress) {
    const pct = progress.bytesTotal ? Math.floor((progress.bytesDone / progress.bytesTotal) * 100) : 0;
    return (
      <p data-testid="install-progress">
        {progress.phase === "downloading"
          ? `A descarregar… ${pct}% (${formatBytes(progress.bytesDone)} de ${formatBytes(progress.bytesTotal)})`
          : progress.phase === "finalizing"
            ? "A finalizar instalação…"
            : "A preparar…"}
      </p>
    );
  }

  if (!installed) {
    return (
      <>
        {error && <p role="alert">{describeError(error)}</p>}
        <button
          type="button"
          disabled={!release.version}
          // Erros de instalação chegam pelo evento install-finished (lastError).
          onClick={() => void window.anhara.games.install(game.slug)}
        >
          Instalar{release.download_size ? ` (${formatBytes(release.download_size)})` : ""}
        </button>
        {!release.version && <p className="muted">Ainda sem versão instalável.</p>}
      </>
    );
  }

  return (
    <>
      <p data-testid="install-status">
        Instalado: v{installed.version}
        {installed.channel === "beta" && " (beta)"} · {formatBytes(installed.sizeBytes)}
        {state && <> · estado: {state}</>}
      </p>
      {error && <p role="alert">{describeError(error)}</p>}
      <div className="actions">
        {running ? (
          <button type="button" onClick={() => run(async () => window.anhara.games.stop(game.id))}>
            ■ Fechar jogo
          </button>
        ) : (
          <button type="button" onClick={() => run(() => window.anhara.games.launch(game.id))}>
            ▶ Jogar
          </button>
        )}
        {updateAvailable && (
          <button type="button" disabled={running} onClick={() => void window.anhara.games.install(game.slug)}>
            {target.channel === "beta"
              ? `Atualizar para a beta v${target.version}`
              : installed.channel === "beta"
                ? `Voltar à versão estável v${target.version}`
                : `Atualizar para v${target.version}`}
          </button>
        )}
        <button type="button" disabled={running} onClick={() => void verify()}>
          Verificar ficheiros
        </button>
        <button type="button" disabled={running} onClick={() => run(() => window.anhara.games.uninstall(game.id))}>
          Desinstalar
        </button>
      </div>
      {betaOptIn !== null && (release.beta_version || betaOptIn) && (
        <label>
          <input
            type="checkbox"
            checked={betaOptIn}
            onChange={(e) => void toggleBeta(e.currentTarget.checked)}
            data-testid="beta-opt-in"
          />{" "}
          Receber versões beta{release.beta_version && ` (atual: v${release.beta_version})`}
        </label>
      )}
    </>
  );
}
