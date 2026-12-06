/**
 * Botão "Continuar com Google" (Google Identity Services).
 *
 * O script da Google só é carregado quando o botão aparece (modal de entrar/criar conta).
 * A Google devolve um ID token, que a API valida e troca por uma sessão Loengo.
 * Sem VITE_GOOGLE_CLIENT_ID o botão não aparece. O script da Google (que pode guardar cookies da
 * Google) só é carregado com consentimento: sem ele, mostra-se um botão que pede essa autorização.
 */
import { useEffect, useEffectEvent, useRef, useState } from "react";

import { setConsent, useConsent } from "../consent";
import { useAuth } from "./AuthProvider";

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;
const SCRIPT_URL = "https://accounts.google.com/gsi/client";

interface GoogleCredentialResponse {
  credential: string;
}

interface GoogleIdApi {
  initialize(config: {
    client_id: string;
    callback: (response: GoogleCredentialResponse) => void;
    ux_mode?: "popup" | "redirect";
    context?: "signin" | "signup" | "use";
    itp_support?: boolean;
  }): void;
  renderButton(
    parent: HTMLElement,
    options: {
      type?: "standard" | "icon";
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      text?: "signin_with" | "signup_with" | "continue_with" | "signin";
      shape?: "rectangular" | "pill" | "circle" | "square";
      logo_alignment?: "left" | "center";
      width?: number;
      locale?: string;
    },
  ): void;
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleIdApi } };
  }
}

let scriptPromise: Promise<GoogleIdApi> | null = null;

function loadGoogle(): Promise<GoogleIdApi> {
  scriptPromise ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT_URL;
    script.async = true;
    script.onload = () => (window.google ? resolve(window.google.accounts.id) : reject(new Error("gsi")));
    script.onerror = () => {
      scriptPromise = null; // permite tentar de novo
      reject(new Error("gsi"));
    };
    document.head.append(script);
  });
  return scriptPromise;
}

export function GoogleButton({ mode, onDone }: { mode: "login" | "register"; onDone: () => void }) {
  const { loginWithGoogle } = useAuth();
  const allowed = useConsent() === "all";
  const container = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // O callback da Google é registado uma vez; usa sempre as props mais recentes.
  const onCredential = useEffectEvent(async (credential: string) => {
    setBusy(true);
    setError(null);
    const err = await loginWithGoogle(credential);
    setBusy(false);
    if (err) setError(err);
    else onDone();
  });

  useEffect(() => {
    if (!CLIENT_ID || !allowed) return;
    let cancelled = false;
    loadGoogle()
      .then((gsi) => {
        if (cancelled || !container.current) return;
        gsi.initialize({
          client_id: CLIENT_ID,
          ux_mode: "popup",
          context: mode === "register" ? "signup" : "signin",
          itp_support: true,
          callback: ({ credential }) => void onCredential(credential),
        });
        gsi.renderButton(container.current, {
          theme: "outline",
          size: "large",
          text: mode === "register" ? "signup_with" : "continue_with",
          shape: "pill",
          logo_alignment: "center",
          width: Math.min(container.current.clientWidth || 320, 400),
          locale: "pt-PT",
        });
      })
      .catch(() => {
        if (!cancelled) setError("Não foi possível carregar o login com Google.");
      });
    return () => {
      cancelled = true;
    };
  }, [mode, allowed]);

  if (!CLIENT_ID) return null;
  return (
    <div className="auth-google" aria-busy={busy}>
      {allowed ? (
        <div ref={container} className="auth-google-button" />
      ) : (
        <div className="auth-google-consent">
          <button type="button" className="btn-block" onClick={() => setConsent("all")}>
            Ativar &ldquo;Continuar com Google&rdquo;
          </button>
          <p className="subtle">Carrega o serviço da Google, que pode guardar cookies da Google.</p>
        </div>
      )}
      {busy && <p className="auth-google-status">A entrar…</p>}
      {error && <p role="alert">{error}</p>}
      <p className="auth-divider">
        <span>ou com email</span>
      </p>
    </div>
  );
}
