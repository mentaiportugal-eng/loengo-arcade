/** Formatação de tempo de jogo, como no perfil de uma consola. */

/** 0 → "—"; 30 → "< 1 min"; 2700 → "45 min"; 12000 → "3 h 20 min"; 360000 → "100 h". */
export function formatPlaytime(seconds: number): string {
  if (seconds <= 0) return "—";
  if (seconds < 60) return "< 1 min";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  // A partir de 100 h, os minutos já não interessam.
  return hours >= 100 || rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** Horas com uma casa decimal para totais grandes: 5400 → "1,5". */
export function formatHours(seconds: number): string {
  return (Math.round((seconds / 3600) * 10) / 10).toLocaleString("pt-AO", { maximumFractionDigits: 1 });
}

/**
 * Totais (perfil, estatísticas): horas a partir de 1 h, senão o mesmo que formatPlaytime.
 * Evita "0 h" ao lado de "< 1 min" para o mesmo tempo. 0 → "0 h"; 30 → "< 1 min"; 5400 → "1,5 h".
 */
export function formatTotalPlaytime(seconds: number): string {
  if (seconds <= 0) return "0 h";
  return seconds < 3600 ? formatPlaytime(seconds) : `${formatHours(seconds)} h`;
}

/** "agora", "há 5 min", "há 3 h", "ontem", "há 4 dias", ou a data. */
export function formatLastPlayed(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return "agora";
  if (s < 3600) return `há ${Math.floor(s / 60)} min`;
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`;
  const d = Math.floor(s / 86400);
  if (d === 1) return "ontem";
  if (d < 30) return `há ${d} dias`;
  return new Date(iso).toLocaleDateString("pt-AO", { day: "numeric", month: "short", year: "numeric" });
}
