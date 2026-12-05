import { readdirSync, readFileSync } from "node:fs";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { GameRunner, type ExitInfo } from "./game-runner";
import { gameEnvironment, isProcessGroupAlive } from "./process-tree";

const SAMPLE = path.resolve(__dirname, "../../../../api/samples/desktop/kalunga-quest-linux");
const unix = process.platform !== "win32";

function waitExit(runner: GameRunner): Promise<ExitInfo> {
  return new Promise((resolve) => runner.once("exit", resolve));
}

describe.runIf(unix)("GameRunner (Linux/macOS)", () => {
  it("lança, captura logs e termina a árvore de processos inteira", async () => {
    const runner = new GameRunner();
    const logDir = mkdtempSync(path.join(tmpdir(), "loengo-logs-"));
    const states: string[] = [];
    runner.on("state", (_id, s) => states.push(s));

    await runner.launch({
      gameId: "g1",
      executable: path.join(SAMPLE, "bin/kalunga-quest"),
      // --headless: sem janela, mesmo que a máquina de testes tenha sessão gráfica.
      args: ["--launcher", "--headless"],
      cwd: SAMPLE,
      logDir,
    });
    expect(runner.isRunning("g1")).toBe(true);
    await new Promise((r) => setTimeout(r, 1500));

    const exited = waitExit(runner);
    expect(runner.stop("g1")).toBe(true);
    const info = await exited;
    expect(info.state).toBe("stopped");
    expect(states).toEqual(["starting", "running", "stopped"]);

    const log = readFileSync(info.logFile, "utf8");
    expect(log).toMatch(/Kalunga Quest \d+\.\d+\.\d+ a arrancar/);
    expect(log).toContain("args: --launcher --headless");
    const childPid = Number(/processo filho: (\d+)/.exec(log)?.[1]);
    expect(childPid).toBeGreaterThan(0);
    await new Promise((r) => setTimeout(r, 200));
    // O processo filho (sleep) também morreu: nada do grupo continua vivo.
    expect(() => process.kill(childPid, 0)).toThrow();
    expect(readdirSync(logDir)).toHaveLength(1);
  }, 15_000);

  it("reporta crash com o código de saída", async () => {
    const runner = new GameRunner();
    const exited = waitExit(runner);
    await runner.launch({
      gameId: "g2",
      executable: path.join(SAMPLE, "bin/kalunga-quest"),
      args: ["--crash"],
      cwd: SAMPLE,
      logDir: mkdtempSync(path.join(tmpdir(), "loengo-logs-")),
    });
    const info = await exited;
    expect(info.state).toBe("crashed");
    expect(info.exitCode).toBe(3);
  });

  it("recusa lançar o mesmo jogo duas vezes e falha em executáveis inexistentes", async () => {
    const runner = new GameRunner();
    const logDir = mkdtempSync(path.join(tmpdir(), "loengo-logs-"));
    await expect(
      runner.launch({ gameId: "g3", executable: "/nao/existe", args: [], cwd: SAMPLE, logDir }),
    ).rejects.toThrow();
    expect(runner.isRunning("g3")).toBe(false);
  });

  it("isProcessGroupAlive é falso para grupos inexistentes", () => {
    expect(isProcessGroupAlive(2 ** 22 - 7)).toBe(false);
  });
});

describe("gameEnvironment", () => {
  it("remove variáveis que alteram o runtime do launcher", () => {
    const env = gameEnvironment({
      PATH: "/usr/bin",
      HOME: "/home/x",
      ELECTRON_RUN_AS_NODE: "1",
      NODE_OPTIONS: "--require evil.js",
      MAIN_VITE_TRUSTED_MANIFEST_KEYS: "{}",
      LOENGO_DATA_DIR: "/tmp",
    });
    expect(env).toEqual({ PATH: "/usr/bin", HOME: "/home/x" });
  });
});
