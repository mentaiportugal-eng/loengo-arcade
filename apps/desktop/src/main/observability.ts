/**
 * Sentry no main process do launcher (erros JS do main e crashes nativos de main/renderers
 * via minidumps), só se MAIN_VITE_SENTRY_DSN estiver definido no build. Tem de ser
 * chamado antes do "ready". Sem PII: sem IP, emails, caminhos do utilizador nem query strings.
 */
import { homedir } from "node:os";

import * as Sentry from "@sentry/electron/main";
import { app } from "electron";

const DSN = import.meta.env.MAIN_VITE_SENTRY_DSN;

const HOME = homedir();
const scrubText = (text: string) => text.split(HOME).join("~");

export function initObservability(): void {
  if (!DSN || !app.isPackaged) return;
  Sentry.init({
    dsn: DSN,
    release: `loengo-launcher@${app.getVersion()}`,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      stackFrameVariables: false,
    },
    beforeSend(event) {
      delete event.user;
      delete event.server_name;
      // Caminhos absolutos incluem o nome de utilizador do SO.
      for (const ex of event.exception?.values ?? []) {
        if (ex.value) ex.value = scrubText(ex.value);
        for (const frame of ex.stacktrace?.frames ?? []) {
          if (frame.filename) frame.filename = scrubText(frame.filename);
          if (frame.abs_path) frame.abs_path = scrubText(frame.abs_path);
        }
      }
      if (event.message) event.message = scrubText(event.message);
      return event;
    },
    beforeBreadcrumb(crumb) {
      if (crumb.data && typeof crumb.data["url"] === "string") crumb.data["url"] = crumb.data["url"].split("?")[0];
      if (crumb.message) crumb.message = scrubText(crumb.message);
      return crumb;
    },
  });
}
