import { detectOperatingSystem } from "@loengo/core";

import { api } from "../api";
import { API_URL } from "../config";

export interface PlaySessionHandle {
  /** Fecha a sessão. Seguro para chamar várias vezes. */
  end(): void;
}

const DEFAULT_INTERVAL_S = 60;

/**
 * Mantém uma sessão de jogo viva enquanto a página do jogo estiver aberta (base do tempo de jogo).
 *
 * - Heartbeat periódico. Se a API já fechou a sessão (404/409, ex.: portátil suspenso mais tempo
 *   que o timeout) ou se não foi possível abri-la (sem rede), abre-se outra no ciclo seguinte:
 *   o jogo continua aberto, por isso o tempo continua a contar. O tempo offline não conta.
 * - O fecho usa `fetch(..., {keepalive: true})` sem corpo nem headers: sobrevive ao fecho da
 *   página e é um pedido CORS simples (sem preflight). Se nem isso chegar, o reaper da API fecha
 *   a sessão no último heartbeat.
 */
export function startPlaySession(releaseId: string): PlaySessionHandle {
  let sessionId: string | null = null;
  let intervalS = DEFAULT_INTERVAL_S;
  let ended = false;
  let timer: number | undefined;

  async function open() {
    const { data } = await api
      .POST("/v1/sessions", {
        body: {
          release_id: releaseId,
          client: "web",
          os: detectOperatingSystem(navigator.userAgent, navigator.maxTouchPoints),
        },
      })
      .catch(() => ({ data: undefined }));
    if (!data) return;
    if (ended) {
      void fetch(`${API_URL}/v1/sessions/${data.id}/end`, { method: "POST", keepalive: true, credentials: "omit" });
      return;
    }
    sessionId = data.id;
    if (data.heartbeat_interval_s !== intervalS) {
      intervalS = data.heartbeat_interval_s;
      schedule();
    }
  }

  async function tick() {
    if (ended) return;
    if (!sessionId) return open();
    const current = sessionId;
    const res = await fetch(`${API_URL}/v1/sessions/${current}/heartbeat`, { method: "POST", credentials: "omit" }).catch(
      () => null,
    );
    if (res && (res.status === 404 || res.status === 409) && sessionId === current) {
      sessionId = null;
      await open();
    }
  }

  function schedule() {
    window.clearInterval(timer);
    timer = window.setInterval(() => void tick(), intervalS * 1000);
  }

  function end() {
    if (ended) return;
    ended = true;
    window.clearInterval(timer);
    window.removeEventListener("pagehide", end);
    if (sessionId) {
      void fetch(`${API_URL}/v1/sessions/${sessionId}/end`, { method: "POST", keepalive: true, credentials: "omit" }).catch(
        () => undefined,
      );
    }
  }

  window.addEventListener("pagehide", end);
  void open();
  schedule();
  return { end };
}
