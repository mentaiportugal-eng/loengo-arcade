/**
 * Sessões de jogo: base do tempo de jogo do jogador e das métricas dos estúdios.
 * Falhas aqui nunca impedem o jogador de jogar.
 *
 * Enquanto o jogo estiver aberto há sempre uma sessão viva: se a API fechar a sessão (rede em
 * baixo ou PC suspenso mais tempo que o timeout → 404/409), ou se não foi possível abri-la ao
 * lançar (sem rede), abre-se outra no heartbeat seguinte. Só o tempo realmente offline se perde:
 * o servidor nunca aceita tempos declarados pelo cliente.
 */
import { apiRequest } from "./api";
import type { AuthService } from "./auth/auth-service";
import { currentOs } from "./env";

type Client = "desktop_webview" | "desktop_native";
type EndReason = "quit" | "crash" | "killed";

export interface TrackedSession {
  end(reason: EndReason, exitCode?: number | null): void;
}

const DEFAULT_INTERVAL_S = 60;

function isGone(err: unknown): boolean {
  return Boolean(err && typeof err === "object" && "status" in err && [404, 409].includes(Number(err.status)));
}

export async function trackSession(
  auth: AuthService,
  releaseId: string,
  client: Client,
  version: string,
  request: typeof apiRequest = apiRequest,
): Promise<TrackedSession> {
  let sessionId: string | null = null;
  let intervalS = DEFAULT_INTERVAL_S;
  let ended = false;
  let timer: NodeJS.Timeout | undefined;

  async function open(): Promise<void> {
    try {
      const token = await auth.getAccessToken();
      const started = await request<{ id: string; heartbeat_interval_s: number }>("/v1/sessions", {
        method: "POST",
        token,
        body: { release_id: releaseId, client, client_version: version.slice(0, 32), os: currentOs() },
      });
      if (ended) {
        // O jogo fechou enquanto a sessão abria: fecha-a já.
        await request(`/v1/sessions/${started.id}/end`, { method: "POST", body: { reason: "quit" } }).catch(() => undefined);
        return;
      }
      sessionId = started.id;
      if (started.heartbeat_interval_s !== intervalS) {
        intervalS = started.heartbeat_interval_s;
        schedule();
      }
    } catch {
      /* sem rede/API: tenta de novo no próximo ciclo */
    }
  }

  async function tick(): Promise<void> {
    if (ended) return;
    if (!sessionId) return open();
    const current = sessionId;
    try {
      await request(`/v1/sessions/${current}/heartbeat`, { method: "POST" });
    } catch (err) {
      // Sessão fechada pelo servidor, mas o jogo continua aberto: continua numa sessão nova.
      if (isGone(err) && sessionId === current) {
        sessionId = null;
        await open();
      }
    }
  }

  function schedule(): void {
    clearInterval(timer);
    timer = setInterval(() => void tick(), intervalS * 1000);
  }

  await open();
  schedule();

  return {
    end(reason, exitCode) {
      if (ended) return;
      ended = true;
      clearInterval(timer);
      if (!sessionId) return;
      request(`/v1/sessions/${sessionId}/end`, {
        method: "POST",
        body: { reason, exit_code: exitCode ?? null },
      }).catch(() => undefined);
    },
  };
}
