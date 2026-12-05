export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/** Página de download do launcher Desktop (ex.: GitHub Releases). Opcional. */
export const LAUNCHER_DOWNLOAD_URL: string | null = import.meta.env.VITE_LAUNCHER_DOWNLOAD_URL || null;
