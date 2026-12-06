import { setConsent, useConsent, useConsentPrompt } from "../consent";

/** Aviso de cookies, em baixo, sem bloquear a página. As duas opções têm o mesmo peso. */
export function CookieBanner() {
  const open = useConsentPrompt();
  const consent = useConsent();
  if (!open) return null;
  return (
    <section className="cookie-banner" role="region" aria-labelledby="cookie-title">
      <div className="cookie-text">
        <h2 id="cookie-title">Cookies</h2>
        <p>
          Usamos cookies essenciais para manter a tua sessão iniciada; estes não se podem desligar. Com a tua
          autorização, carregamos também o serviço da Google para <b>Continuar com Google</b>, que pode guardar
          cookies da Google.
        </p>
        {consent && (
          <p className="subtle">Escolha atual: {consent === "all" ? "todos os cookies" : "só os essenciais"}.</p>
        )}
      </div>
      <div className="cookie-actions">
        <button type="button" className="btn-primary" onClick={() => setConsent("all")}>
          Aceitar todos
        </button>
        <button type="button" className="btn-primary" onClick={() => setConsent("essential")}>
          Só essenciais
        </button>
      </div>
    </section>
  );
}
