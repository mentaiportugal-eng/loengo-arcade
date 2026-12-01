import type { Platform } from "@anhara/core";

const LABELS: Record<Platform, string> = { web: "Web", desktop: "Desktop", mobile: "Mobile" };

export function PlatformBadges({ platforms }: { platforms: Platform[] }) {
  return (
    <span className="badges">
      {platforms.map((p) => (
        <span key={p} className="badge">
          {LABELS[p]}
        </span>
      ))}
    </span>
  );
}
