/** Liga o GameRunner ao instalador (o que executar) e às sessões de jogo (analytics). */
import path from "node:path";

import type { LauncherEvent, Outcome } from "@anhara/core";

import { errorCode } from "../api";
import type { AuthService } from "../auth/auth-service";
import type { InstallManager } from "../installer/install-manager";
import { trackSession, type TrackedSession } from "../sessions";
import type { GameRunner } from "./game-runner";

export class LaunchService {
  private readonly sessions = new Map<string, TrackedSession>();

  constructor(
    private readonly deps: {
      runner: GameRunner;
      installs: InstallManager;
      auth: AuthService;
      logsRoot: string;
      appVersion: string;
      emit: (event: LauncherEvent) => void;
    },
  ) {
    deps.runner.on("state", (gameId, state, exitCode) => deps.emit({ type: "game-state", gameId, state, exitCode }));
    deps.runner.on("exit", (info) => {
      const reason = info.state === "stopped" ? "killed" : info.state === "exited" ? "quit" : "crash";
      this.sessions.get(info.gameId)?.end(reason, info.exitCode);
      this.sessions.delete(info.gameId);
    });
  }

  async launch(gameId: string): Promise<Outcome> {
    if (this.deps.runner.isRunning(gameId)) return { ok: false, error: "already_running" };
    let tracked: TrackedSession | undefined;
    try {
      const target = await this.deps.installs.launchTarget(gameId);
      // A sessão abre ANTES do processo: um crash imediato já encontra a sessão para fechar.
      tracked = await trackSession(this.deps.auth, target.record.releaseId, "desktop_native", this.deps.appVersion);
      this.sessions.set(gameId, tracked);
      await this.deps.runner.launch({
        gameId,
        executable: target.executable,
        args: target.manifest.entry.args,
        cwd: target.cwd,
        logDir: path.join(this.deps.logsRoot, gameId),
      });
      return { ok: true };
    } catch (err) {
      if (tracked && !this.deps.runner.isRunning(gameId)) {
        tracked.end("crash", null);
        this.sessions.delete(gameId);
      }
      return { ok: false, error: errorCode(err, "launch_failed") };
    }
  }

  stop(gameId: string): Outcome {
    return this.deps.runner.stop(gameId) ? { ok: true } : { ok: false, error: "not_running" };
  }
}
