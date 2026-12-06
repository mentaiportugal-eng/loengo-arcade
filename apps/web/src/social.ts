/**
 * Estado partilhado de "seguir estúdios" e dos avisos por ler (contador no menu).
 * Lido com useSyncExternalStore; atualizado ao entrar, ao seguir e a cada minuto.
 */
import { useEffect, useSyncExternalStore } from "react";

import { api } from "./api";
import { useAuth } from "./auth/AuthProvider";

const POLL_MS = 60_000;

let unread = 0;
let following: ReadonlySet<string> = new Set();
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export async function refreshUnread(): Promise<void> {
  const { data } = await api.GET("/v1/me/notifications", { params: { query: { limit: 1 } } });
  if (data && data.unread !== unread) {
    unread = data.unread;
    emit();
  }
}

export function setUnread(value: number) {
  unread = value;
  emit();
}

async function refreshFollowing(): Promise<void> {
  const { data } = await api.GET("/v1/me/following");
  if (data) {
    following = new Set(data.map((s) => s.slug));
    emit();
  }
}

export async function setFollowing(slug: string, follow: boolean): Promise<boolean> {
  const params = { params: { path: { slug } } };
  const { response } = follow
    ? await api.PUT("/v1/studios/{slug}/follow", params)
    : await api.DELETE("/v1/studios/{slug}/follow", params);
  if (!response.ok) return false;
  const next = new Set(following);
  if (follow) next.add(slug);
  else next.delete(slug);
  following = next;
  emit();
  return true;
}

/** Liga o estado à sessão: carrega ao entrar, limpa ao sair, e volta a contar a cada minuto. */
export function useSocialSync() {
  const { user } = useAuth();
  const userId = user?.id ?? null;
  useEffect(() => {
    if (!userId) {
      unread = 0;
      following = new Set();
      emit();
      return;
    }
    void refreshUnread();
    void refreshFollowing();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshUnread();
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [userId]);
}

export function useUnread(): number {
  return useSyncExternalStore(subscribe, () => unread);
}

export function useFollowing(): ReadonlySet<string> {
  return useSyncExternalStore(subscribe, () => following);
}
