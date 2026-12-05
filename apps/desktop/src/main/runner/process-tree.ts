import { spawn } from "node:child_process";

/**
 * Sinaliza a árvore de processos de um jogo.
 * - Linux/macOS: o jogo é lançado com `detached: true` (novo process group, pgid = pid),
 *   por isso um sinal para `-pid` chega também aos filhos.
 * - Windows: `taskkill /T` segue a cadeia de PIDs; sem /F pede às janelas para fechar
 *   (equivalente a SIGTERM). O SIGKILL fiável é o TerminateJobObject (win-job.ts); este
 *   caminho é o fallback quando o Job Object não está disponível.
 */
export function signalProcessTree(pid: number, signal: "SIGTERM" | "SIGKILL", platform = process.platform): void {
  if (platform === "win32") {
    const args = ["/PID", String(pid), "/T", ...(signal === "SIGKILL" ? ["/F"] : [])];
    spawn("taskkill", args, { windowsHide: true, stdio: "ignore" }).on("error", () => {});
    return;
  }
  try {
    process.kill(-pid, signal);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "ESRCH") throw err;
  }
}

/** Algum processo do grupo ainda vivo? (Unix) */
export function isProcessGroupAlive(pid: number): boolean {
  try {
    process.kill(-pid, 0);
    return true;
  } catch {
    return false;
  }
}

/**
 * Ambiente do jogo: herda o do utilizador, sem variáveis que alterem o runtime do
 * launcher ou do Node (um jogo nunca deve correr com ELECTRON_RUN_AS_NODE, NODE_OPTIONS…).
 */
export function gameEnvironment(env: NodeJS.ProcessEnv): NodeJS.ProcessEnv {
  const blocked = /^(ELECTRON_|NODE_OPTIONS$|NODE_PATH$|VITE_|MAIN_VITE_|PRELOAD_VITE_|RENDERER_VITE_|LOENGO_)/;
  return Object.fromEntries(Object.entries(env).filter(([key]) => !blocked.test(key)));
}
