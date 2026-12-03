import { useEffect, useState } from "react";

import type { Schemas } from "@anhara/api-client";

import { api, formatBytes } from "./api";
import type { Launcher } from "./useLauncher";

export function LibraryView({ launcher, onOpen }: { launcher: Launcher; onOpen: (slug: string) => void }) {
  const [entries, setEntries] = useState<Schemas["LibraryEntryOut"][] | null>(null);

  useEffect(() => {
    void api.GET("/v1/library").then(({ data }) => setEntries(data ?? []));
  }, [launcher.installed]);

  return (
    <section>
      <h1>Biblioteca</h1>
      <h2>Instalados neste computador</h2>
      {launcher.installed.length === 0 ? (
        <p>Nenhum jogo instalado.</p>
      ) : (
        <ul>
          {launcher.installed.map((g) => (
            <li key={g.gameId}>
              <button type="button" className="link" onClick={() => onOpen(g.slug)}>
                {g.title}
              </button>{" "}
              v{g.version} · {formatBytes(g.sizeBytes)} · {launcher.runState[g.gameId] ?? "parado"}
            </li>
          ))}
        </ul>
      )}
      <h2>Na tua conta</h2>
      {entries === null ? (
        <p>A carregar…</p>
      ) : entries.length === 0 ? (
        <p>A tua biblioteca está vazia.</p>
      ) : (
        <ul>
          {entries.map((e) => (
            <li key={e.game.id}>
              <button type="button" className="link" onClick={() => onOpen(e.game.slug)}>
                {e.game.title}
              </button>{" "}
              · {Math.round(e.total_playtime_s / 60)} min jogados
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
