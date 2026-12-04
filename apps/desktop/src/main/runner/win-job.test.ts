import { spawn } from "node:child_process";

import { describe, expect, it } from "vitest";

import { ProcessJob } from "./win-job";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

describe.runIf(process.platform === "win32")("ProcessJob (Windows)", () => {
  it("apanha processos órfãos e termina a árvore inteira", async () => {
    // O cmd lança um ping em segundo plano e sai logo: o ping fica órfão, mas no Job.
    const child = spawn("cmd.exe", ["/d", "/c", "start", "/b", "ping", "-n", "60", "127.0.0.1"], {
      detached: true,
      stdio: "ignore",
      windowsHide: true,
    });
    await new Promise((r) => child.once("spawn", r));
    const job = ProcessJob.attach(child.pid!);
    expect(job).not.toBeNull();
    await new Promise((r) => child.once("exit", r));
    await sleep(500);
    expect(job!.activeProcesses()).toBeGreaterThanOrEqual(1); // o ping continua vivo

    job!.terminate();
    for (let i = 0; i < 20 && job!.activeProcesses() > 0; i++) await sleep(100);
    expect(job!.activeProcesses()).toBe(0);
    job!.close();
  }, 20_000);
});

describe.runIf(process.platform !== "win32")("ProcessJob (outros SO)", () => {
  it("não está disponível fora do Windows (o runner usa process groups)", () => {
    expect(ProcessJob.attach(process.pid)).toBeNull();
  });
});
