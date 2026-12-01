/**
 * Vocabulário de domínio partilhado entre web, desktop e (via OpenAPI) o backend.
 * Os valores têm de coincidir com os enums em apps/api/app/db/enums.py.
 */

export const PLATFORMS = ["web", "desktop", "mobile"] as const;
export type Platform = (typeof PLATFORMS)[number];

export const OPERATING_SYSTEMS = ["any", "windows", "linux", "macos", "android", "ios"] as const;
export type OperatingSystem = (typeof OPERATING_SYSTEMS)[number];

export const DESKTOP_OPERATING_SYSTEMS = ["windows", "linux", "macos"] as const;
export type DesktopOperatingSystem = (typeof DESKTOP_OPERATING_SYSTEMS)[number];

export const CPU_ARCHS = ["x86_64", "aarch64"] as const;
export type CpuArch = (typeof CPU_ARCHS)[number];
