import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router";

import type { Schemas } from "@anhara/api-client";

import { useAsync } from "../hooks/useAsync";
import { startPlaySession, type PlaySessionHandle } from "../play/playSession";
import { loadGame } from "./GamePage";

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
  const state = useAsync((signal) => loadGame(slug, signal), [slug]);

  if (state.status === "loading") return <p>A carregar…</p>;
  if (state.status === "error") return <p role="alert">Jogo não encontrado.</p>;

  const release = state.data.releases.find((r): r is WebRelease => r.platform === "web");
  if (!release?.play_url) {
    return (
      <p>
        Este jogo não tem versão web disponível. <Link to={`/games/${slug}`}>Voltar</Link>
      </p>
    );
  }
  return <GameFrame title={state.data.title} slug={slug} release={release} playUrl={release.play_url} />;
}

function GameFrame({
  title,
  slug,
  release,
  playUrl,
}: {
  title: string;
  slug: string;
  release: WebRelease;
  playUrl: string;
}) {
  const frameRef = useRef<HTMLIFrameElement>(null);

  useEffect(() => {
    // Em dev o StrictMode monta duas vezes: abre e fecha uma sessão extra de ~0s. Em produção, uma só.
    let handle: PlaySessionHandle | null = null;
    let cancelled = false;
    void startPlaySession(release.id).then((h) => {
      if (cancelled) h?.end();
      else handle = h;
    });
    return () => {
      cancelled = true;
      handle?.end();
    };
  }, [release.id]);

  return (
    <section className="play">
      <div className="play-bar">
        <Link to={`/games/${slug}`}>← {title}</Link>
        <button type="button" onClick={() => void frameRef.current?.requestFullscreen()}>
          Ecrã inteiro
        </button>
      </div>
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
