import type { ReactNode } from "react";

import { IconSearch } from "./icons";
import { LoengoLogo } from "./Logo";
import { AppLink } from "./runtime";

/** Layout de 3 colunas do Baga System: barra lateral (240px) · conteúdo · coluna direita. */
export function AppShell({ sidebar, aside, children }: { sidebar: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className={aside ? "baga-shell" : "baga-shell baga-shell--no-aside"}>
      <aside className="baga-sidebar" aria-label="Navegação">
        {sidebar}
      </aside>
      <main className="baga-main">{children}</main>
      {aside && (
        <aside className="baga-aside" aria-label="Atividade">
          {aside}
        </aside>
      )}
    </div>
  );
}

export function SidebarBrand() {
  return (
    <AppLink to="/" className="baga-brand">
      <LoengoLogo />
    </AppLink>
  );
}

export interface NavEntry {
  to: string;
  label: string;
  icon: ReactNode;
  active: boolean;
  /** Indicador de estado (ex.: launcher ligado). */
  dot?: "on" | "warn" | "off";
  /** Contador (ex.: avisos por ler). 0 ou ausente: não aparece. */
  badge?: number;
}

export function NavSection({ label, items, className }: { label?: string; items: NavEntry[]; className?: string }) {
  return (
    <nav className={className}>
      {label && <div className="baga-section-label">{label}</div>}
      <div className="baga-nav">
        {items.map((item) => (
          <AppLink key={item.to + item.label} to={item.to} className={`baga-nav-item${item.active ? " active" : ""}`}>
            {item.icon}
            <span>{item.label}</span>
            {item.dot && <span className={`baga-dot ${item.dot}`} aria-label={item.dot === "on" ? "ligado" : "desligado"} />}
            {item.badge ? (
              <span className="baga-nav-badge" aria-label={`${item.badge} por ler`}>
                {item.badge > 99 ? "99+" : item.badge}
              </span>
            ) : null}
          </AppLink>
        ))}
      </div>
    </nav>
  );
}

export function ProfileCard({ name, status, children }: { name: string; status: ReactNode; children?: ReactNode }) {
  const initials = name
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <div className="baga-profile">
      <span className="baga-avatar" aria-hidden="true">
        {initials || "?"}
      </span>
      <strong>{name}</strong>
      <span className="subtle">{status}</span>
      {children}
    </div>
  );
}

export function SearchBox({ value, onChange }: { value: string; onChange: (q: string) => void }) {
  return (
    <div className="baga-search" role="search">
      <IconSearch />
      <input type="search" placeholder="Pesquisar jogos…" aria-label="Pesquisar jogos" value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}

export type PlatformFilter = "" | "web" | "desktop" | "mobile";

const TABS: { value: PlatformFilter; label: string }[] = [
  { value: "", label: "Todos" },
  { value: "web", label: "Web (Browser)" },
  { value: "desktop", label: "Desktop (PC)" },
  { value: "mobile", label: "Mobile (Lojas)" },
];

export function PlatformTabs({ value, onChange }: { value: PlatformFilter; onChange: (p: PlatformFilter) => void }) {
  return (
    <div className="baga-tabs" role="tablist" aria-label="Plataforma">
      {TABS.map((t) => (
        <button key={t.value} type="button" role="tab" aria-selected={value === t.value} className="baga-tab" onClick={() => onChange(t.value)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export type HubMode = "web" | "desktop";

/** Alternador Web Hub / Desktop Launcher. */
export function ModeSwitch({ value, onChange }: { value: HubMode; onChange: (m: HubMode) => void }) {
  const desktop = value === "desktop";
  return (
    <div className="baga-mode">
      <span className={desktop ? "" : "on"}>Web Hub</span>
      <button
        type="button"
        role="switch"
        aria-checked={desktop}
        aria-label="Modo Desktop Launcher"
        className="baga-switch"
        onClick={() => onChange(desktop ? "web" : "desktop")}
      />
      <span className={desktop ? "on" : ""}>Desktop Launcher</span>
    </div>
  );
}

export function Panel({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="baga-panel">
      <div className="baga-section-head">
        <h2 className="baga-panel-title">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Estado vazio com uma ação: diz o que falta e leva lá num clique. */
export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="baga-empty-state">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}
