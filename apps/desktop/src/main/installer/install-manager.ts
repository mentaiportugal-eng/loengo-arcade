/**
 * Orquestra instalação, atualização, verificação/reparação e desinstalação de jogos Desktop.
 *
 * Layout (por utilizador, sem privilégios de administrador):
 *   <dados>/games/<gameId>/staging/<buildId>/   downloads em curso (retomáveis)
 *   <dados>/games/<gameId>/builds/<buildId>/    build instalada
 *   <dados>/installs.json                      estado (com o manifesto ASSINADO)
 *
 * Instalação: manifesto assinado → verificação → plano incremental → downloads no
 * utilityProcess (hash por ficheiro) → rename atómico staging→builds → estado → limpeza.
 */
import { randomUUID } from "node:crypto";
import { EventEmitter } from "node:events";
import { mkdir, rename, rm, stat } from "node:fs/promises";
import path from "node:path";

import type { GameManifest, LauncherEvent, Outcome, Result, VerifyReport } from "@loengo/core";
import { utilityProcess, type UtilityProcess } from "electron";

import { apiRequest, errorCode, getGame, type DownloadUrlsOut, type ReleaseTargetOut, type SignedManifestOut } from "../api";
import type { AuthService } from "../auth/auth-service";
import { currentArch, currentOs } from "../env";
import type { InstallRecord, InstallsStore } from "../library/installs-store";
import { realpathInside, resolveInside } from "./fs-safety";
import { compareVersions, verifySignedManifest, type TrustedKeys } from "./manifest";
import { chunk, planInstall, type PlannedFile } from "./plan";
import type { FileTask, WorkerRequest, WorkerResponse } from "./worker-protocol";

const URL_BATCH = 500;

class InstallError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

interface PendingJob {
  resolve: (value: Extract<WorkerResponse, { type: "done" }>) => void;
  reject: (err: Error) => void;
  onProgress: (bytes: number) => void;
}

export interface LaunchTarget {
  record: InstallRecord;
  manifest: GameManifest;
  executable: string;
  cwd: string;
}

export class InstallManager extends EventEmitter<{ event: [LauncherEvent] }> {
  private worker: UtilityProcess | null = null;
  private readonly jobs = new Map<string, PendingJob>();
  private readonly busy = new Set<string>();

  constructor(
    private readonly deps: {
      store: InstallsStore;
      auth: AuthService;
      gamesRoot: string;
      workerPath: string;
      trustedKeys: TrustedKeys;
      appVersion: string;
      isRunning: (gameId: string) => boolean;
    },
  ) {
    super();
  }

  // --- API pública ----------------------------------------------------------------

  async install(slug: string): Promise<Outcome> {
    let gameId = "";
    try {
      if (Object.keys(this.deps.trustedKeys).length === 0) throw new InstallError("no_trusted_keys");
      const os = currentOs();
      const arch = currentArch();
      if (!os || !arch) throw new InstallError("unsupported_platform");
      const token = await this.deps.auth.getAccessToken();
      if (!token) throw new InstallError("not_authenticated");

      const game = await getGame(slug);
      gameId = game.id;
      const release = game.releases.find((r) => r.platform === "desktop" && r.os === os);
      if (!release) throw new InstallError("not_available_for_platform");
      if (this.busy.has(game.id)) throw new InstallError("busy");
      if (this.deps.isRunning(game.id)) throw new InstallError("game_running");
      this.busy.add(game.id);
      this.emitProgress(game.id, slug, "preparing", 0, 0);

      // A biblioteca é a "posse" do jogo. Jogos pagos só lá entram por compra: a API
      // responde 402 payment_required se o jogador ainda não o comprou.
      await apiRequest(`/v1/library/${game.id}`, { method: "PUT", token });
      const envelope = await apiRequest<SignedManifestOut>(`/v1/releases/${release.id}/manifest`, { token });
      // Canal (estável/beta) só para mostrar; o que se instala vem do manifesto assinado.
      const target = await apiRequest<ReleaseTargetOut>(`/v1/releases/${release.id}/target`, { token }).catch(() => null);
      const { manifest, signed } = verifySignedManifest(envelope, this.deps.trustedKeys);

      // O manifesto tem de ser para ESTE jogo, SO e arquitetura.
      if (manifest.game_id !== game.id) throw new InstallError("manifest_mismatch");
      if (manifest.os !== os || manifest.arch !== arch) throw new InstallError("not_available_for_platform");
      if (compareVersions(this.deps.appVersion, manifest.min_launcher_version) < 0) {
        throw new InstallError("launcher_outdated");
      }

      const existing = this.deps.store.get(game.id);
      if (existing?.buildId === manifest.build_id && (await this.exists(existing.dir))) {
        this.emit("event", { type: "install-finished", gameId: game.id, slug, ok: true });
        return { ok: true };
      }
      const previous = existing ? this.previousBuild(existing) : undefined;
      const plan = planInstall(manifest, previous);

      const gameDir = resolveInside(this.deps.gamesRoot, game.id);
      const staging = resolveInside(gameDir, `staging/${manifest.build_id}`);
      const finalDir = resolveInside(gameDir, `builds/${manifest.build_id}`);

      let done = 0;
      this.emitProgress(game.id, slug, "downloading", 0, plan.totalBytes);
      await this.placeAll(manifest.build_id, plan.files, staging, token, (bytes) => {
        done += bytes;
        this.emitProgress(game.id, slug, "downloading", done, plan.totalBytes);
      });

      this.emitProgress(game.id, slug, "finalizing", plan.totalBytes, plan.totalBytes);
      await rm(finalDir, { recursive: true, force: true });
      await mkdir(path.dirname(finalDir), { recursive: true });
      await rename(staging, finalDir); // troca atómica: a build só "existe" completa
      await this.deps.store.put({
        gameId: game.id,
        slug: game.slug,
        title: game.title,
        releaseId: release.id,
        buildId: manifest.build_id,
        version: manifest.version,
        os: manifest.os,
        dir: finalDir,
        sizeBytes: manifest.total_size,
        installedAt: new Date().toISOString(),
        channel: target?.build_id === manifest.build_id ? target.channel : "stable",
        signed,
      });
      if (existing && existing.dir !== finalDir) await rm(existing.dir, { recursive: true, force: true });

      this.emit("event", { type: "install-finished", gameId: game.id, slug, ok: true });
      this.emit("event", { type: "installs-changed" });
      return { ok: true };
    } catch (err) {
      const code = errorCode(err, "install_failed");
      if (code === "install_failed") console.error("[installer]", err);
      this.emit("event", { type: "install-finished", gameId, slug, ok: false, error: code });
      return { ok: false, error: code };
    } finally {
      if (gameId) this.busy.delete(gameId);
    }
  }

  /** Verifica todos os ficheiros e repara (só) os corrompidos ou em falta. */
  async verify(gameId: string): Promise<Result<VerifyReport>> {
    const record = this.deps.store.get(gameId);
    if (!record) return { ok: false, error: "not_installed" };
    if (this.busy.has(gameId)) return { ok: false, error: "busy" };
    if (this.deps.isRunning(gameId)) return { ok: false, error: "game_running" };
    this.busy.add(gameId);
    try {
      const { manifest } = verifySignedManifest(record.signed, this.deps.trustedKeys);
      const files = manifest.files.map(({ path, size, sha256 }) => ({ path, size, sha256 }));
      const corrupted = await this.verifyDir(record.dir, files);
      if (corrupted.length === 0) return { ok: true, value: { checked: files.length, corrupted, repaired: false } };

      const token = await this.deps.auth.getAccessToken();
      if (!token) return { ok: false, error: "not_authenticated" };
      const plan = planInstall(manifest);
      const toRepair = plan.files.filter((f) => corrupted.includes(f.path));
      await this.placeAll(manifest.build_id, toRepair, record.dir, token, () => {});

      const still = await this.verifyDir(record.dir, files);
      if (still.length > 0) return { ok: false, error: "repair_failed" };
      return { ok: true, value: { checked: files.length, corrupted, repaired: true } };
    } catch (err) {
      return { ok: false, error: errorCode(err, "verify_failed") };
    } finally {
      this.busy.delete(gameId);
    }
  }

  async uninstall(gameId: string): Promise<Outcome> {
    const record = this.deps.store.get(gameId);
    if (!record) return { ok: false, error: "not_installed" };
    if (this.busy.has(gameId)) return { ok: false, error: "busy" };
    if (this.deps.isRunning(gameId)) return { ok: false, error: "game_running" };
    await rm(resolveInside(this.deps.gamesRoot, gameId), { recursive: true, force: true });
    await this.deps.store.remove(gameId);
    this.emit("event", { type: "installs-changed" });
    return { ok: true };
  }

  /**
   * Resolve o que executar a partir do manifesto ASSINADO (nunca de dados do renderer).
   * Verificação rápida antes de lançar: o executável existe, está dentro da build e tem
   * o tamanho esperado. A verificação completa (hash) é a ação "Verificar ficheiros".
   */
  async launchTarget(gameId: string): Promise<LaunchTarget> {
    const record = this.deps.store.get(gameId);
    if (!record) throw new InstallError("not_installed");
    if (this.busy.has(gameId)) throw new InstallError("busy");
    const { manifest } = verifySignedManifest(record.signed, this.deps.trustedKeys);
    const executable = await realpathInside(record.dir, manifest.entry.executable).catch(() => {
      throw new InstallError("files_corrupted");
    });
    const expected = manifest.files.find((f) => f.path === manifest.entry.executable);
    const actual = await stat(executable);
    if (!expected || actual.size !== expected.size) throw new InstallError("files_corrupted");
    return { record, manifest, executable, cwd: resolveInside(record.dir, manifest.entry.working_dir) };
  }

  dispose(): void {
    this.worker?.kill();
    this.worker = null;
  }

  // --- Internos -----------------------------------------------------------------------

  private previousBuild(record: InstallRecord): { dir: string; manifest: GameManifest } | undefined {
    try {
      return { dir: record.dir, manifest: verifySignedManifest(record.signed, this.deps.trustedKeys).manifest };
    } catch {
      return undefined; // estado local adulterado: não reutiliza nada
    }
  }

  private async placeAll(
    buildId: string,
    files: PlannedFile[],
    root: string,
    token: string,
    onProgress: (bytes: number) => void,
  ): Promise<void> {
    for (const batch of chunk(files, URL_BATCH)) {
      // URLs para todos (incluindo reutilizáveis, como fallback); expiram, por isso por lote.
      const { urls } = await apiRequest<DownloadUrlsOut>(`/v1/builds/${buildId}/download-urls`, {
        method: "POST",
        token,
        body: { paths: batch.map((f) => f.path) },
      });
      const tasks: FileTask[] = batch.map((f) => ({ ...f, url: urls[f.path] }));
      await this.runJob({ type: "place", jobId: randomUUID(), root, files: tasks }, onProgress);
    }
  }

  private async verifyDir(root: string, files: Array<Pick<FileTask, "path" | "size" | "sha256">>): Promise<string[]> {
    const result = await this.runJob({ type: "verify", jobId: randomUUID(), root, files }, () => {});
    return result.corrupted ?? [];
  }

  private getWorker(): UtilityProcess {
    if (this.worker) return this.worker;
    const worker = utilityProcess.fork(this.deps.workerPath, [], { serviceName: "Loengo Installer" });
    worker.on("message", (message: WorkerResponse) => {
      const job = this.jobs.get(message.jobId);
      if (!job) return;
      if (message.type === "progress") job.onProgress(message.bytes);
      else {
        this.jobs.delete(message.jobId);
        if (message.type === "done") job.resolve(message);
        else job.reject(new InstallError(message.message === "cancelled" ? "cancelled" : "download_failed"));
        if (message.type === "error") console.error("[installer worker]", message.message);
      }
    });
    worker.on("exit", () => {
      this.worker = null;
      for (const [id, job] of this.jobs) {
        job.reject(new InstallError("installer_crashed"));
        this.jobs.delete(id);
      }
    });
    this.worker = worker;
    return worker;
  }

  private runJob(
    request: Exclude<WorkerRequest, { type: "cancel" }>,
    onProgress: (bytes: number) => void,
  ): Promise<Extract<WorkerResponse, { type: "done" }>> {
    return new Promise((resolve, reject) => {
      this.jobs.set(request.jobId, { resolve, reject, onProgress });
      this.getWorker().postMessage(request);
    });
  }

  private emitProgress(
    gameId: string,
    slug: string,
    phase: "preparing" | "downloading" | "finalizing",
    bytesDone: number,
    bytesTotal: number,
  ) {
    this.emit("event", { type: "install-progress", gameId, slug, phase, bytesDone, bytesTotal });
  }

  private async exists(dir: string): Promise<boolean> {
    return stat(dir).then(
      () => true,
      () => false,
    );
  }
}
