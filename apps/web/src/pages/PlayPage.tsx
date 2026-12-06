import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";

import type { Schemas } from "@loengo/api-client";
import { paymentErrorText } from "@loengo/core";
import { IconBack } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { apiDetail } from "../dev/labels";
import { useAsync } from "../hooks/useAsync";
import { useLoginBridge } from "../play/loginBridge";
import { startPlaySession } from "../play/playSession";
import { loadGame } from "./GamePage";
import { authHref } from "./AuthPages";
import { usePrivatePage } from "../seo";

type WebRelease = Extract<Schemas["GameDetail"]["releases"][number], { platform: "web" }>;

/**
 * Sandbox do iframe:
 * - allow-scripts: o jogo precisa de JS;
 * - allow-same-origin: o jogo pode usar localStorage/IndexedDB da SUA origem
 *   (<slug>.play.<cdn>). É seguro porque essa origem é de outro site, sem acesso à plataforma;
 * - allow-pointer-lock / allow-orientation-lock: controlos de jogo.
 * Sem allow-top-navigation, allow-popups, allow-forms, allow-modals.
 */
const SANDBOX = "allow-scripts allow-same-origin allow-pointer-lock allow-orientation-lock";
/**
 * Jogos no site do estúdio (outra origem, com a sua própria conta): também precisam de
 * formulários e de abrir janelas (ex.: login do estúdio). Continua sem allow-top-navigation:
 * o jogo não pode tirar o jogador do Loengo.
 */
const SANDBOX_EXTERNAL = `${SANDBOX} allow-forms allow-popups allow-popups-to-escape-sandbox`;
const ALLOW = "fullscreen; gamepad; autoplay";

export function PlayPage() {
  const { slug = "" } = useParams();
  usePrivatePage("A jogar");
  const { ready } = useAuth();
  const state = useAsync((signal) => loadGame(slug, signal), [slug]);

  if (state.status === "loading" || !ready) return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Jogo não encontrado.</p>;

  const game = state.data;
  const release = game.releases.find((r): r is WebRelease => r.platform === "web");
  const paid = game.price_minor > 0 && release?.version != null;
  if (!release || (!paid && !release.external_url && !release.play_url)) {
    return (
      <p>
        Este jogo não tem versão web disponível. <Link to={`/games/${slug}`}>Voltar</Link>
      </p>
    );
  }
  if (paid) return <PaidGame title={game.title} slug={slug} gameId={game.id} release={release} />;
  const playUrl = release.external_url ?? release.play_url;
  if (!playUrl) return null;
  return <GameFrame title={game.title} slug={slug} gameId={game.id} release={release} playUrl={playUrl} />;
}

/** Jogos pagos: a API devolve um URL assinado e temporário só a quem tem o jogo. */
function PaidGame({ title, slug, gameId, release }: { title: string; slug: string; gameId: string; release: WebRelease }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  const access = useAsync(
    async (signal) => {
      if (!user) return null;
      const { data, error, response } = await api.GET("/v1/games/{slug}/play", {
        params: { path: { slug } },
        signal,
      });
      if (data) return data;
      throw new Error(apiDetail(error) ?? `HTTP ${response.status}`);
    },
    [slug, user?.id],
  );

  if (!ready || access.status === "loading") return <p>A carregar…</p>;
  if (!user) {
    return (
      <p>
        <Link to={authHref(location, "login")}>Entra</Link> para jogar.
      </p>
    );
  }
  if (access.status === "error" || !access.data) {
    const code = access.status === "error" ? access.error.replace(/^Error: /, "") : null;
    return (
      <p role="alert">
        {code === "payment_required" ? paymentErrorText(code) : "Não foi possível abrir o jogo."}{" "}
        <Link to={`/games/${slug}`}>Ver o jogo</Link>
      </p>
    );
  }
  return <GameFrame title={title} slug={slug} gameId={gameId} release={release} playUrl={access.data.play_url} />;
}

function GameFrame({
  title,
  slug,
  gameId,
  release,
  playUrl,
}: {
  title: string;
  slug: string;
  gameId: string;
  release: WebRelease;
  playUrl: string;
}) {
  const { user } = useAuth();
  const location = useLocation();
  const frameRef = useRef<HTMLIFrameElement>(null);
  const login = useLoginBridge(frameRef, playUrl, gameId);
  const [maximized, setMaximized] = useState(false);
  const external = Boolean(release.external_url);

  useEffect(() => {
    if (!maximized) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMaximized(false);
    window.addEventListener("keydown", onKey);
    document.body.classList.add("play-maximized");
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.classList.remove("play-maximized");
    };
  }, [maximized]);

  useEffect(() => {
    // Em dev o StrictMode monta duas vezes: abre e fecha uma sessão extra de ~0s. Em produção, uma só.
    // Quem entrar a meio do jogo passa a ter o tempo guardado: fecha a sessão anónima e abre outra.
    const handle = startPlaySession(release.id);
    return () => handle.end();
  }, [release.id, user?.id]);

  return (
    <section className={maximized ? "play play--max" : "play"}>
      <div className="play-bar">
        <Link to={`/games/${slug}`} className="back-link">
          <IconBack width={16} height={16} /> {title}
        </Link>
        <div className="play-bar-actions">
          {external && (
            <a
              href={playUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-ghost btn-sm"
              title="No site do estúdio o Loengo não guarda o teu tempo de jogo"
            >
              Abrir em {release.external_host}
            </a>
          )}
          <button type="button" className="btn-sm" aria-pressed={maximized} onClick={() => setMaximized((m) => !m)}>
            {maximized ? "Restaurar" : "Maximizar"}
          </button>
          <button type="button" className="btn-sm" onClick={() => void frameRef.current?.requestFullscreen()}>
            Ecrã inteiro
          </button>
        </div>
      </div>
      {!user && (
        <p className="play-guest" role="note">
          Estás a jogar sem conta: o teu tempo de jogo e o teu histórico não ficam guardados.{" "}
          <Link to={authHref(location, "login")}>Entrar</Link> ou{" "}
          <Link to={authHref(location, "register")}>criar conta</Link> para os guardar.
        </p>
      )}
      {login.asking && (
        <div className="play-consent" role="dialog" aria-label="Entrar com Loengo">
          <p>
            <strong>{title}</strong> quer saber quem és: o teu nome no Loengo e um identificador só para este jogo. Não
            partilha o teu email.
          </p>
          <button type="button" className="btn-primary btn-sm" onClick={login.allow}>
            Permitir
          </button>
          <button type="button" className="btn-ghost btn-sm" onClick={login.deny}>
            Agora não
          </button>
        </div>
      )}
      {release.requires_cross_origin_isolation && (
        <p role="alert">
          Este jogo requer cross-origin isolation (threads/SharedArrayBuffer), ainda não suportado nesta versão.
        </p>
      )}
      <iframe
        ref={frameRef}
        src={playUrl}
        title={title}
        sandbox={external ? SANDBOX_EXTERNAL : SANDBOX}
        allow={ALLOW}
        referrerPolicy="no-referrer"
        className="game-frame"
      />
    </section>
  );
}
