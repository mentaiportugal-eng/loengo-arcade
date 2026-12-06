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
          <button type="button" className="auth-google-start" onClick={() => setConsent("all")}>
            <GoogleLogo /> {mode === "register" ? "Registar com o Google" : "Continuar com o Google"}
          </button>
          <p className="subtle">
            Ao carregar, autorizas o serviço da Google (pode guardar cookies da Google) e aparece o botão para
            escolheres a conta.
          </p>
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

/** O "G" da Google, nas cores oficiais (o botão antes do consentimento imita o da Google). */
function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}
