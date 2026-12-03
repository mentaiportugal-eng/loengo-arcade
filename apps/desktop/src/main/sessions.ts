/**
 * Sessões de jogo (analytics). Falhas aqui nunca impedem o jogador de jogar.
 */
import { apiRequest } from "./api";
import type { AuthService } from "./auth/auth-service";
import { currentOs } from "./env";

type Client = "desktop_webview" | "desktop_native";
type EndReason = "quit" | "crash" | "killed";

export interface TrackedSession {
  end(reason: EndReason, exitCode?: number | null): void;
}

export async function trackSession(auth: AuthService, releaseId: string, client: Client, version: string): Promise<TrackedSession> {
  let sessionId: string | null = null;
  let timer: NodeJS.Timeout | undefined;
  try {
    const token = await auth.getAccessToken();
    const started = await apiRequest<{ id: string; heartbeat_interval_s: number }>("/v1/sessions", {
      method: "POST",
      token,
      body: { release_id: releaseId, client, client_version: version.slice(0, 32), os: currentOs() },
    });
    sessionId = started.id;
    timer = setInterval(() => {
      apiRequest(`/v1/sessions/${started.id}/heartbeat`, { method: "POST" }).catch((err: unknown) => {
        if (err && typeof err === "object" && "status" in err && [404, 409].includes(Number(err.status))) {
          clearInterval(timer);
        }
      });
    }, started.heartbeat_interval_s * 1000);
  } catch {
    /* sem sessão registada: o jogo continua */
  }

  let ended = false;
  return {
    end(reason, exitCode) {
      if (ended) return;
      ended = true;
      clearInterval(timer);
      if (!sessionId) return;
      apiRequest(`/v1/sessions/${sessionId}/end`, {
        method: "POST",
        body: { reason, exit_code: exitCode ?? null },
      }).catch(() => undefined);
    },
  };
}
