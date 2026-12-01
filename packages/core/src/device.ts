/**
 * Deteção (best-effort) do SO do visitante para destacar a loja certa.
 * Nunca é usada para esconder opções: todas as lojas continuam visíveis.
 */

export type MobileOs = "android" | "ios";

/**
 * @param userAgent navigator.userAgent
 * @param maxTouchPoints navigator.maxTouchPoints — o iPadOS reporta-se como "Macintosh".
 */
export function detectMobileOs(userAgent: string, maxTouchPoints = 0): MobileOs | null {
  const ua = userAgent.toLowerCase();
  if (ua.includes("android")) return "android";
  if (/iphone|ipad|ipod/.test(ua)) return "ios";
  if (ua.includes("macintosh") && maxTouchPoints > 1) return "ios";
  return null;
}

/** SO aproximado (para analytics de sessões). */
export function detectOperatingSystem(
  userAgent: string,
  maxTouchPoints = 0,
): "android" | "ios" | "windows" | "macos" | "linux" | null {
  const mobile = detectMobileOs(userAgent, maxTouchPoints);
  if (mobile) return mobile;
  const ua = userAgent.toLowerCase();
  if (ua.includes("windows")) return "windows";
  if (ua.includes("macintosh") || ua.includes("mac os x")) return "macos";
  if (ua.includes("linux") || ua.includes("x11")) return "linux";
  return null;
}

/** Ordena releases mobile pondo primeiro a do SO detetado (ordem estável para as restantes). */
export function orderByPreferredOs<T extends { os: string }>(releases: readonly T[], preferred: MobileOs | null): T[] {
  if (!preferred) return [...releases];
  return [...releases].sort((a, b) => Number(b.os === preferred) - Number(a.os === preferred));
}
