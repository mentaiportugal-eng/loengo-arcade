import { detectOperatingSystem } from "@anhara/core";

import { api } from "../api";
import { API_URL } from "../config";

export interface PlaySessionHandle {
  id: string;
  /** Fecha a sessão. Seguro para chamar várias vezes. */
  end(): void;
}

/**
 * Abre uma sessão de jogo e mantém-na viva com heartbeats.
 *
 * O fecho usa `fetch(..., {keepalive: true})` sem corpo nem headers: sobrevive ao fecho
 * da página e é um pedido CORS simples (sem preflight). Se nem isso chegar ao servidor,
 * o reaper da API fecha a sessão por timeout.
 */
export async function startPlaySession(releaseId: string): Promise<PlaySessionHandle | null> {
  const { data } = await api.POST("/v1/sessions", {
    body: {
      release_id: releaseId,
      client: "web",
      os: detectOperatingSystem(navigator.userAgent, navigator.maxTouchPoints),
    },
  });
  if (!data) return null;

  const base = `${API_URL}/v1/sessions/${data.id}`;
  let ended = false;

  const timer = window.setInterval(async () => {
    const res = await fetch(`${base}/heartbeat`, { method: "POST", credentials: "omit" }).catch(() => null);
    // 404/409: sessão fechada pelo servidor (ex.: timeout após suspensão) → parar.
    if (res && (res.status === 404 || res.status === 409)) stop();
  }, data.heartbeat_interval_s * 1000);

  function stop() {
    ended = true;
    window.clearInterval(timer);
    window.removeEventListener("pagehide", end);
  }

  function end() {
    if (ended) return;
    stop();
    void fetch(`${base}/end`, { method: "POST", keepalive: true, credentials: "omit" }).catch(() => undefined);
  }

  window.addEventListener("pagehide", end);
  return { id: data.id, end };
}
