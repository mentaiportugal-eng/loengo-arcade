export type DesktopOs = "Windows" | "macOS" | "Linux";

/** Sistema do computador, para o botão de download. null em telemóveis e tablets. */
export function detectDesktopOs(): DesktopOs | null {
  const nav = navigator as Navigator & { userAgentData?: { platform?: string; mobile?: boolean } };
  if (nav.userAgentData?.mobile) return null;
  const hint = `${nav.userAgentData?.platform ?? ""} ${navigator.userAgent}`;
  if (/Android|iPhone|iPad|iPod|Mobile/i.test(hint)) return null;
  if (/Win/i.test(hint)) return "Windows";
  if (/Mac/i.test(hint)) return navigator.maxTouchPoints > 1 ? null : "macOS"; // iPad finge ser Mac
  if (/Linux|X11|CrOS/i.test(hint)) return "Linux";
  return null;
}


/** O sistema não muda durante a visita: calcula-se uma vez. */
export const DESKTOP_OS: DesktopOs | null = detectDesktopOs();
