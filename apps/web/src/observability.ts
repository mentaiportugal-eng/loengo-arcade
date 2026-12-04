/**
 * Sentry no browser, só se VITE_SENTRY_DSN estiver definido no build (carregado à parte:
 * sem DSN, o SDK nem é descarregado). Sem PII: sem IP, sem query strings (tokens de
 * pré-visualização, URLs pré-assinados) e sem dados de formulários.
 */
const DSN = import.meta.env.VITE_SENTRY_DSN;

const stripQuery = (url: string | undefined) => url?.split("?")[0];

export function initObservability(): void {
  if (!DSN) return;
  void import("@sentry/react").then((Sentry) => {
    Sentry.init({
      dsn: DSN,
      release: import.meta.env.VITE_APP_VERSION ? `anhara@${import.meta.env.VITE_APP_VERSION}` : undefined,
      environment: import.meta.env.MODE,
      // Tudo o que pode identificar o jogador ou conter tokens fica de fora.
      dataCollection: {
        userInfo: false,
        cookies: false,
        httpHeaders: false,
        httpBodies: [],
        urlQueryParams: false,
        stackFrameVariables: false,
      },
      tracesSampleRate: 0,
      beforeSend(event) {
        if (event.request) {
          event.request.url = stripQuery(event.request.url);
          delete event.request.query_string;
          delete event.request.cookies;
          delete event.request.data;
        }
        delete event.user;
        return event;
      },
      beforeBreadcrumb(crumb) {
        if (crumb.data && typeof crumb.data["url"] === "string") crumb.data["url"] = stripQuery(crumb.data["url"]);
        if (crumb.data && typeof crumb.data["to"] === "string") crumb.data["to"] = stripQuery(crumb.data["to"]);
        if (crumb.data && typeof crumb.data["from"] === "string") crumb.data["from"] = stripQuery(crumb.data["from"]);
        return crumb;
      },
    });
  });
}
