import { useCallback, useEffect, useState, type CSSProperties } from "react";

import type { Schemas } from "@loengo/api-client";
import type { AppInfo, VerifyReport } from "@loengo/core";
import { AppLink, coverColors, GameBadges, safeImage, StageArt, GamePlaytimeLine, GameRating, RatingScore, IconCheck, IconDownload, IconPlay, IconStop, VerifiedBadge, Loading } from "@loengo/ui";

import { api, describeError, formatBytes } from "./api";
import { BuyPanel } from "./Purchase";
import type { Launcher } from "./useLauncher";

type Release = Schemas["GameDetail"]["releases"][number];
type DesktopRelease = Extract<Release, { platform: "desktop" }>;

const OS_LABEL: Record<string, string> = { windows: "Windows", linux: "Linux", macos: "macOS", android: "Android", ios: "iOS" };

export function GameView({
  slug,
  appInfo,
  launcher,
  signedIn,
}: {
  slug: string;
  appInfo: AppInfo;
  launcher: Launcher;
  /** Sem conta: vê-se e joga-se na web, mas instalar e comprar pedem login. */
  signedIn: boolean;
}) {
  const [game, setGame] = useState<Schemas["GameDetail"] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [owned, setOwned] = useState<boolean | null>(null);
  const markOwned = useCallback(() => setOwned(true), []);

  useEffect(() => {
    void api.GET("/v1/games/{slug}", { params: { path: { slug } } }).then(({ data }) => setGame(data ?? null));
  }, [slug]);

  const gameId = game?.id;
  const paid = (game?.price_minor ?? 0) > 0;
  useEffect(() => {
    if (!gameId || !paid || !signedIn) return;
    void api.GET("/v1/library").then(({ data }) => setOwned(data?.some((e) => e.game.id === gameId) ?? false));
  }, [gameId, paid, signedIn]);

  if (!game) return <Loading />;
  // Jogos pagos: até a compra estar confirmada, não se instala nem se joga.
  const locked = paid && owned !== true;

  const web = game.releases.find((r) => r.platform === "web");
  const desktop = game.releases.filter((r): r is DesktopRelease => r.platform === "desktop");
  const mobile = game.releases.filter((r) => r.platform === "mobile");
  const ownDesktop = desktop.find((r) => r.os === appInfo.os);
  const installedRecord = launcher.installed.find((g) => g.gameId === game.id);

  async function run(action: () => Promise<{ ok: boolean; error?: string }>) {
    setMessage(null);
    const result = await action();
    if (!result.ok) setMessage(describeError(result.error ?? "unknown"));
  }

  const banner = safeImage(game.banner_url);
  return (
    <article className="game-view">
      {/* Como na web: o banner largo (5:2) quando existe; senão, a capa sobre a cor do jogo. */}
      <header
        className={banner ? "baga-stage baga-stage--game baga-stage--banner" : "baga-stage baga-stage--game"}
        style={{ "--stage-bg": coverColors(game.slug).bg } as CSSProperties}
      >
        <StageArt game={game} banner={banner} />
        <div className="baga-stage-content">
          <span className="baga-eyebrow">{game.studio.name}</span>
          <h1>{game.title}</h1>
          <div className="baga-stage-facts">
            <GameBadges
              game={{ platforms: [...new Set(game.releases.map((r) => r.platform))], price_minor: game.price_minor, currency: game.currency }}
              runtime="desktop"
              installed={installedRecord ? { gameId: game.id, version: installedRecord.version, channel: installedRecord.channel, verified: true } : undefined}
              progress={launcher.progress[game.slug]}
            />
            {installedRecord && <VerifiedBadge />}
            <RatingScore rating={game.rating} />
            {paid && owned && (
              <span className="confirm">
                <IconCheck width={16} height={16} /> Comprado
              </span>
            )}
          </div>
        </div>
      </header>
      <div className="game-body">
      <GamePlaytimeLine client={api} gameId={game.id} />
      <p className="game-description">{game.description || game.short_description}</p>
      {message && <p role="alert">{message}</p>}
      {paid && !signedIn && (
        <p className="muted">
          <AppLink to="/login">Entra</AppLink> para comprar este jogo.
        </p>
      )}
      {paid && signedIn && owned === false && <BuyPanel game={game} onPaid={markOwned} />}

      {web?.platform === "web" && web.external_url && (
        <section>
          <h2>Web (Browser)</h2>
          <button type="button" className="btn-primary" onClick={() => run(() => window.loengo.games.playWeb(game.slug))}>
            <IconPlay width={16} height={16} /> Jogar
          </button>
          <p className="muted">
            Abre numa janela do launcher, com o site do estúdio ({web.external_host}), e conta para o teu tempo de jogo. A
            conta e o progresso do jogo ficam no site.
          </p>
        </section>
      )}

      {web?.platform === "web" && (paid ? web.version : web.play_url) && !locked && (
        <section>
          <h2>Web (Sandbox)</h2>
          <button type="button" className="btn-primary" onClick={() => run(() => window.loengo.games.playWeb(game.slug))}>
            <IconPlay width={16} height={16} /> Jogar numa janela isolada
          </button>
        </section>
      )}

      {desktop.length > 0 && (
        <section>
          <h2>Desktop (PC)</h2>
          {ownDesktop?.download_url ? (
            <>
              <button
                type="button"
                className="btn-primary"
                onClick={() => void window.loengo.openExternal(ownDesktop.download_url ?? "")}
              >
                <IconDownload width={16} height={16} /> Baixar para {OS_LABEL[ownDesktop.os]}
              </button>
              <p className="muted">
                O instalador é do estúdio e abre no browser ({ownDesktop.download_host}). O Loengo não o verifica nem o
                atualiza.
              </p>
            </>
          ) : ownDesktop && !signedIn && !launcher.installed.some((g) => g.gameId === game.id) ? (
            <p>
              <AppLink to="/login" className="btn btn-primary">
                Entrar para instalar
              </AppLink>
            </p>
          ) : locked && !launcher.installed.some((g) => g.gameId === game.id) ? (
            <p className="muted">Compra o jogo para o instalar.</p>
          ) : ownDesktop ? (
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
                    <button type="button" className="btn" onClick={() => void window.loengo.openExternal(r.redirect_url)}>
                      {r.store === "google_play" ? "Google Play" : r.store === "app_store" ? "App Store" : "Download"} (
                      {OS_LABEL[r.os]})
                    </button>
                  </li>
                ),
            )}
          </ul>
        </section>
      )}

      <GameRating
        client={api}
        gameId={game.id}
        initial={game.rating}
        signedIn
        onSummary={(rating) => setGame((g) => (g ? { ...g, rating } : g))}
      />
      </div>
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
    const result = await window.loengo.games.verify(game.id);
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
          className="btn-primary"
          disabled={!release.version}
          // Erros de instalação chegam pelo evento install-finished (lastError).
          onClick={() => void window.loengo.games.install(game.slug)}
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
          <button type="button" className="btn-danger" onClick={() => run(async () => window.loengo.games.stop(game.id))}>
            <IconStop width={16} height={16} /> Fechar jogo
          </button>
        ) : (
          <button type="button" className="btn-primary" onClick={() => run(() => window.loengo.games.launch(game.id))}>
            <IconPlay width={16} height={16} /> Jogar
          </button>
        )}
        {updateAvailable && (
          <button type="button" disabled={running} onClick={() => void window.loengo.games.install(game.slug)}>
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
        {/* Destrutivo: discreto, longe da ação principal. */}
        <button
          type="button"
          className="btn-ghost"
          disabled={running}
          onClick={() => run(() => window.loengo.games.uninstall(game.id))}
        >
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
