import { useEffect, useRef } from "react";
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
const ALLOW = "fullscreen; gamepad; autoplay";

export function PlayPage() {
  const { slug = "" } = useParams();
  usePrivatePage("A jogar");
  const state = useAsync((signal) => loadGame(slug, signal), [slug]);

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Jogo não encontrado.</p>;

  const release = state.data.releases.find((r): r is WebRelease => r.platform === "web");
  if (release && state.data.price_minor > 0 && release.version !== null) {
    return <PaidGame title={state.data.title} slug={slug} gameId={state.data.id} release={release} />;
  }
  if (release?.external_url) {
    // O site do estúdio não deixa ser embebido: joga-se lá.
    return (
      <p>
        {state.data.title} joga-se no site do estúdio:{" "}
        <a href={release.external_url} target="_blank" rel="noopener noreferrer">
          abrir {release.external_host}
        </a>
        . <Link to={`/games/${slug}`}>Voltar</Link>
      </p>
    );
  }
  if (!release?.play_url) {
    return (
      <p>
        Este jogo não tem versão web disponível. <Link to={`/games/${slug}`}>Voltar</Link>
      </p>
    );
  }
  return <GameFrame title={state.data.title} slug={slug} gameId={state.data.id} release={release} playUrl={release.play_url} />;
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
  const frameRef = useRef<HTMLIFrameElement>(null);
  const login = useLoginBridge(frameRef, playUrl, gameId);

  useEffect(() => {
    // Em dev o StrictMode monta duas vezes: abre e fecha uma sessão extra de ~0s. Em produção, uma só.
    const handle = startPlaySession(release.id);
    return () => handle.end();
  }, [release.id]);

  return (
    <section className="play">
      <div className="play-bar">
        <Link to={`/games/${slug}`} className="back-link">
          <IconBack width={16} height={16} /> {title}
        </Link>
        <button type="button" onClick={() => void frameRef.current?.requestFullscreen()}>
          Ecrã inteiro
        </button>
      </div>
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
        sandbox={SANDBOX}
        allow={ALLOW}
        referrerPolicy="no-referrer"
        className="game-frame"
      />
    </section>
  );
}
