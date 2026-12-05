import { useEffect, useState, type ReactNode } from "react";

import type { WindowState } from "@loengo/core";
import { LoengoMark, LoengoWordmark } from "@loengo/ui";

// No macOS a janela mantém os semáforos nativos (titleBarStyle "hiddenInset"): só se reserva espaço.
const IS_MAC = navigator.userAgent.includes("Mac OS X");

function useWindowState(): WindowState {
  const [state, setState] = useState<WindowState>({ maximized: false, fullscreen: false });
  useEffect(() => {
    void window.loengo.window.state().then(setState);
    return window.loengo.onEvent((event) => {
      if (event.type === "window-state") setState(event.state);
    });
  }, []);
  return state;
}

const glyph = { width: 10, height: 10, viewBox: "0 0 10 10", fill: "none", stroke: "currentColor", strokeWidth: 1, "aria-hidden": true };

function WindowControls({ maximized }: { maximized: boolean }) {
  return (
    <div className="titlebar-controls">
      <button type="button" className="titlebar-btn" aria-label="Minimizar" title="Minimizar" onClick={() => void window.loengo.window.minimize()}>
        <svg {...glyph}>
          <path d="M0 5.5h10" />
        </svg>
      </button>
      <button
        type="button"
        className="titlebar-btn"
        aria-label={maximized ? "Restaurar" : "Maximizar"}
        title={maximized ? "Restaurar" : "Maximizar"}
        onClick={() => void window.loengo.window.toggleMaximize()}
      >
        {maximized ? (
          <svg {...glyph}>
            <path d="M2.5 2.5V.5h7v7h-2" />
            <rect x=".5" y="2.5" width="7" height="7" />
          </svg>
        ) : (
          <svg {...glyph}>
            <rect x=".5" y=".5" width="9" height="9" />
          </svg>
        )}
      </button>
      <button
        type="button"
        className="titlebar-btn titlebar-close"
        aria-label="Fechar"
        title="Fechar"
        onClick={() => void window.loengo.window.close()}
      >
        <svg {...glyph}>
          <path d="M.5.5l9 9M9.5.5l-9 9" />
        </svg>
      </button>
    </div>
  );
}

/**
 * Barra de título do launcher (a janela não tem moldura nativa).
 * A zona vazia arrasta a janela; duplo clique maximiza (tratado pelo SO).
 * `children`: controlos à esquerda (ex.: voltar). `title`: secção atual.
 */
export function TitleBar({ title, children }: { title?: string; children?: ReactNode }) {
  const { maximized, fullscreen } = useWindowState();
  if (fullscreen) return null;
  return (
    <header className={`titlebar${IS_MAC ? " titlebar--mac" : ""}`}>
      <div className="titlebar-left">
        {!IS_MAC && <LoengoMark size={18} />}
        <LoengoWordmark className="loengo-wordmark titlebar-wordmark" />
        {children}
      </div>
      {title && <div className="titlebar-title">{title}</div>}
      {!IS_MAC && <WindowControls maximized={maximized} />}
    </header>
  );
}

/** Janela completa: barra de título + área com scroll própria (o Baga shell vive aqui dentro). */
export function WindowFrame({ title, controls, children }: { title?: string; controls?: ReactNode; children: ReactNode }) {
  return (
    <div className="window">
      <TitleBar title={title}>{controls}</TitleBar>
      <div className="window-body">{children}</div>
    </div>
  );
}
