/**
 * Entrar / Criar conta num popup por cima da página atual (como na web): fundo desfocado,
 * fecha com Esc, clique fora ou ×. Depois de entrar, fica-se na mesma página.
 */
import { useEffect, useRef } from "react";

import type { AuthUser } from "@loengo/core";

import { LoginView } from "./LoginView";

export type AuthMode = "login" | "register";

export function AuthModal({
  mode,
  onClose,
  onAuthenticated,
}: {
  mode: AuthMode | null;
  onClose: () => void;
  onAuthenticated: (user: AuthUser) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (mode && !el.open) el.showModal();
    if (!mode && el.open) el.close();
  }, [mode]);

  const close = () => {
    void window.loengo.auth.cancelBrowserLogin(); // se estava à espera do browser, desiste
    onClose();
  };

  return (
    <dialog
      ref={dialog}
      className="auth-modal"
      aria-label={mode === "register" ? "Criar conta" : "Entrar"}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close(); // clique fora do cartão
      }}
    >
      {mode && (
        <div className="auth-card">
          <button type="button" className="auth-close" aria-label="Fechar" onClick={close}>
            ×
          </button>
          <LoginView key={mode} initialMode={mode} embedded onAuthenticated={onAuthenticated} />
        </div>
      )}
    </dialog>
  );
}
