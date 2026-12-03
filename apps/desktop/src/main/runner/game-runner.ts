/**
 * Lança e controla processos de jogos Desktop (Node puro, testável sem Electron).
 * O chamador é responsável por validar o executável (realpathInside) antes de launch().
 */
import { spawn, type ChildProcess } from "node:child_process";
import { EventEmitter } from "node:events";
import { closeSync, mkdirSync, openSync, readdirSync, rmSync } from "node:fs";
import path from "node:path";

import type { GameRunState } from "@anhara/core";

import { gameEnvironment, signalProcessTree } from "./process-tree";

export interface LaunchSpec {
  gameId: string;
  executable: string;
  args: string[];
  cwd: string;
  logDir: string;
}

export interface ExitInfo {
  gameId: string;
  state: Extract<GameRunState, "exited" | "crashed" | "stopped">;
  exitCode: number | null;
  signal: NodeJS.Signals | null;
  durationMs: number;
  logFile: string;
}

interface Running {
  child: ChildProcess;
  startedAt: number;
  stopRequested: boolean;
  killTimer?: NodeJS.Timeout;
}

const STOP_GRACE_MS = 5_000;
const KEEP_LOGS = 10;

export class GameRunner extends EventEmitter<{
  state: [gameId: string, state: GameRunState, exitCode?: number | null];
  exit: [info: ExitInfo];
}> {
  private readonly running = new Map<string, Running>();

  isRunning(gameId: string): boolean {
    return this.running.has(gameId);
  }

  runningIds(): string[] {
    return [...this.running.keys()];
  }

  launch(spec: LaunchSpec): Promise<void> {
    if (this.running.has(spec.gameId)) return Promise.reject(new Error("already_running"));

    mkdirSync(spec.logDir, { recursive: true });
    pruneLogs(spec.logDir, KEEP_LOGS - 1);
    const logFile = path.join(spec.logDir, `${new Date().toISOString().replace(/[:.]/g, "-")}.log`);
    const fd = openSync(logFile, "a", 0o600);

    this.emit("state", spec.gameId, "starting");
    const child = spawn(spec.executable, spec.args, {
      cwd: spec.cwd,
      env: gameEnvironment(process.env),
      stdio: ["ignore", fd, fd],
      // Unix: novo process group para poder terminar a árvore inteira.
      detached: process.platform !== "win32",
      windowsHide: false,
      shell: false,
    });
    closeSync(fd); // o filho tem a sua cópia do descritor

    const entry: Running = { child, startedAt: Date.now(), stopRequested: false };
    this.running.set(spec.gameId, entry);

    return new Promise((resolve, reject) => {
      child.once("spawn", () => {
        this.emit("state", spec.gameId, "running");
        resolve();
      });
      child.once("error", (err) => {
        this.running.delete(spec.gameId);
        this.emit("state", spec.gameId, "crashed", null);
        reject(err);
      });
      child.once("exit", (code, signal) => {
        clearTimeout(entry.killTimer);
        this.running.delete(spec.gameId);
        // Garante que filhos órfãos do jogo não ficam vivos.
        if (child.pid && process.platform !== "win32") signalProcessTree(child.pid, "SIGKILL");
        const state: ExitInfo["state"] = entry.stopRequested ? "stopped" : code === 0 ? "exited" : "crashed";
        this.emit("state", spec.gameId, state, code);
        this.emit("exit", {
          gameId: spec.gameId,
          state,
          exitCode: code,
          signal,
          durationMs: Date.now() - entry.startedAt,
          logFile,
        });
      });
    });
  }

  /** SIGTERM à árvore; SIGKILL se não terminar em 5 s. */
  stop(gameId: string): boolean {
    const entry = this.running.get(gameId);
    if (!entry?.child.pid) return false;
    entry.stopRequested = true;
    signalProcessTree(entry.child.pid, "SIGTERM");
    entry.killTimer = setTimeout(() => signalProcessTree(entry.child.pid!, "SIGKILL"), STOP_GRACE_MS);
    return true;
  }

  stopAll(): void {
    for (const id of this.running.keys()) this.stop(id);
  }
}

function pruneLogs(dir: string, keep: number): void {
  const logs = readdirSync(dir)
    .filter((f) => f.endsWith(".log"))
    .sort();
  for (const old of logs.slice(0, Math.max(0, logs.length - keep))) rmSync(path.join(dir, old), { force: true });
}
