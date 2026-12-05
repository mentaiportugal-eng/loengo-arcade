/**
 * Entrar com Loengo para jogos alojados no Loengo (iframe sandbox).
 *
 * O jogo pede:   parent.postMessage({ type: "loengo:login", id }, "*")
 * O Loengo responde só à iframe do jogo, na origem do jogo:
 *   { type: "loengo:login", id, ok: true, access_token, expires_in, player_id, display_name }
 *   { type: "loengo:login", id, ok: false, error: "not_signed_in" | "denied" | "unavailable" }
 *
 * Na primeira vez, o jogador vê um pedido de autorização na barra do jogo.
 */
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

import { api } from "../api";
import { apiDetail } from "../dev/labels";
import { useAuth } from "../auth/AuthProvider";

type Reply = { ok: true; access_token: string; expires_in: number; player_id: string; display_name: string } | { ok: false; error: "not_signed_in" | "denied" | "unavailable" };

export function useLoginBridge(frameRef: RefObject<HTMLIFrameElement | null>, playUrl: string, gameId: string) {
  const { user } = useAuth();
  const origin = new URL(playUrl).origin;
  // Pedidos à espera de o jogador decidir (o jogo pode pedir mais que uma vez).
  const waiting = useRef<string[]>([]);
  const [asking, setAsking] = useState(false);

  const reply = useCallback(
    (id: string, body: Reply) => {
      frameRef.current?.contentWindow?.postMessage({ type: "loengo:login", id, ...body }, origin);
    },
    [frameRef, origin],
  );

  const issue = useCallback(
    async (consent: boolean): Promise<Reply | "consent_required"> => {
      const { data, error } = await api.POST("/v1/oauth/game-token", { body: { game_id: gameId, consent } });
      if (data) return { ok: true, access_token: data.access_token, expires_in: data.expires_in, player_id: data.player_id, display_name: data.display_name };
      // "login_suspended" (suspenso pela equipa Loengo) responde como indisponível.
      if (apiDetail(error) === "consent_required") return "consent_required";
      return { ok: false, error: "unavailable" };
    },
    [gameId],
  );

  useEffect(() => {
    async function onMessage(event: MessageEvent) {
      // Só o jogo desta página, na sua origem, com o formato esperado.
      if (event.source !== frameRef.current?.contentWindow || event.origin !== origin) return;
      const data: unknown = event.data;
      if (!data || typeof data !== "object" || (data as { type?: unknown }).type !== "loengo:login") return;
      const id = String((data as { id?: unknown }).id ?? "").slice(0, 64);
      if (!user) return reply(id, { ok: false, error: "not_signed_in" });
      const result = await issue(false);
      if (result === "consent_required") {
        waiting.current.push(id);
        setAsking(true);
      } else {
        reply(id, result);
      }
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [frameRef, origin, user, issue, reply]);

  async function decide(allow: boolean) {
    setAsking(false);
    const ids = waiting.current.splice(0);
    const result: Reply = allow ? ((await issue(true)) as Reply) : { ok: false, error: "denied" };
    for (const id of ids) reply(id, result);
  }

  return { asking, allow: () => void decide(true), deny: () => void decide(false) };
}
