import { useCallback, useEffect, useState } from "react";

import type { GameRunState, InstalledGame, LauncherEvent } from "@anhara/core";

export interface InstallProgress {
  phase: "preparing" | "downloading" | "finalizing";
  bytesDone: number;
  bytesTotal: number;
}

function omit<T>(record: Record<string, T>, key: string): Record<string, T> {
  const next = { ...record };
  delete next[key];
  return next;
}

/** Estado local do launcher: jogos instalados, downloads em curso e jogos a correr. */
export function useLauncher() {
  const [installed, setInstalled] = useState<InstalledGame[]>([]);
  const [progress, setProgress] = useState<Record<string, InstallProgress>>({});
  const [runState, setRunState] = useState<Record<string, GameRunState>>({});
  const [lastError, setLastError] = useState<Record<string, string>>({});

  const apply = useCallback((games: InstalledGame[]) => {
    setInstalled(games);
    setRunState((prev) => {
      const next = { ...prev };
      for (const g of games) if (g.running) next[g.gameId] = "running";
      return next;
    });
  }, []);

  const refresh = useCallback(() => window.anhara.games.installed().then(apply), [apply]);

  useEffect(() => {
    void window.anhara.games.installed().then(apply);
    return window.anhara.onEvent((event: LauncherEvent) => {
      switch (event.type) {
        case "install-progress":
          setProgress((p) => ({ ...p, [event.slug]: event }));
          break;
        case "install-finished":
          setProgress((p) => omit(p, event.slug));
          setLastError((e) =>
            event.ok ? omit(e, event.slug) : { ...e, [event.slug]: event.error ?? "install_failed" },
          );
          break;
        case "game-state":
          setRunState((s) => ({ ...s, [event.gameId]: event.state }));
          break;
        case "installs-changed":
          void window.anhara.games.installed().then(apply);
          break;
      }
    });
  }, [apply]);

  return { installed, progress, runState, lastError, refresh };
}

export type Launcher = ReturnType<typeof useLauncher>;
