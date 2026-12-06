/**
 * Consentimento de cookies.
 *
 * Essenciais (sempre): o cookie de sessão httpOnly da API. Opcionais (só com autorização): o
 * serviço "Continuar com Google", cujo script pode guardar cookies da Google. A escolha fica
 * neste browser (localStorage) e pode ser mudada a qualquer momento ("Cookies" na barra lateral).
 */
import { useSyncExternalStore } from "react";

export type Consent = "all" | "essential";

const KEY = "loengo.consent.v1";
const listeners = new Set<() => void>();
let reopened = false;

function read(): Consent | null {
  try {
    const value = localStorage.getItem(KEY);
    return value === "all" || value === "essential" ? value : null;
  } catch {
    return null; // armazenamento bloqueado: pergunta-se em cada visita
  }
}

let current = read();

function emit() {
  for (const listener of listeners) listener();
}

export function setConsent(value: Consent) {
  current = value;
  reopened = false;
  try {
    localStorage.setItem(KEY, value);
  } catch {
    /* sem armazenamento: vale só nesta página */
  }
  emit();
}

/** Volta a mostrar o aviso (para mudar a escolha). */
export function reopenConsent() {
  reopened = true;
  emit();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** A escolha atual (null = ainda não escolheu). */
export function useConsent(): Consent | null {
  return useSyncExternalStore(subscribe, () => current);
}

/** O aviso deve aparecer: primeira visita, ou a pessoa pediu para mudar. */
export function useConsentPrompt(): boolean {
  return useSyncExternalStore(subscribe, () => current === null || reopened);
}
