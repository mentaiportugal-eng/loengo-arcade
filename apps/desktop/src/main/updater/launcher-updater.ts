/**
 * Atualizações do próprio launcher (electron-updater), com canais estável/beta e
 * verificação extra da declaração assinada (statement.ts) ANTES de descarregar.
 *
 * Só corre em apps empacotadas, com feed e chaves de atualização definidos no build
 * (MAIN_VITE_UPDATE_FEED / MAIN_VITE_UPDATE_KEYS). Caso contrário fica "disabled".
 */
import type { UpdateChannel, UpdaterState } from "@anhara/core/ipc";
import { app, net } from "electron";
import { autoUpdater } from "electron-updater";

import type { TrustedKeys } from "../installer/manifest";
import type { SettingsStore } from "../settings";
import { assertDeclared, statementUrl, UpdateVerificationError, verifyStatement, type UpdateFeed } from "./statement";

const CHECK_EVERY_MS = 4 * 60 * 60 * 1000;
const MAX_STATEMENT_BYTES = 1_000_000;

export class LauncherUpdater {
  private state: UpdaterState;
  private timer?: NodeJS.Timeout;
  private running: Promise<void> | null = null;

  constructor(
    private readonly deps: {
      feed: UpdateFeed | null;
      keys: TrustedKeys;
      settings: SettingsStore;
      emit: (state: UpdaterState) => void;
    },
  ) {
    const enabled = app.isPackaged && deps.feed !== null && Object.keys(deps.keys).length > 0;
    this.state = enabled ? { status: "idle", channel: this.channel() } : { status: "disabled", channel: this.channel() };
  }

  private channel(): UpdateChannel {
    return this.deps.settings.get().updateChannel;
  }

  getState(): UpdaterState {
    return this.state;
  }

  start(): void {
    if (this.state.status === "disabled" || !this.deps.feed) return;
    const feed = this.deps.feed;
    autoUpdater.setFeedURL(
      feed.provider === "github" ? { provider: "github", owner: feed.owner, repo: feed.repo } : { provider: "generic", url: feed.url },
    );
    autoUpdater.autoDownload = false; // só depois de verificar a declaração assinada
    autoUpdater.autoInstallOnAppQuit = true;
    autoUpdater.allowDowngrade = false;
    autoUpdater.logger = { info: () => {}, warn: (m: unknown) => console.warn("[updater]", m), error: (m: unknown) => console.error("[updater]", m), debug: () => {} };
    this.applyChannel();
    autoUpdater.on("download-progress", (p) => {
      if (this.state.status === "downloading") this.set({ ...this.state, percent: Math.floor(p.percent) });
    });
    void this.check();
    this.timer = setInterval(() => void this.check(), CHECK_EVERY_MS);
    this.timer.unref();
  }

  private applyChannel(): void {
    const beta = this.channel() === "beta";
    autoUpdater.channel = beta ? "beta" : "latest";
    autoUpdater.allowPrerelease = beta;
  }

  async setChannel(channel: UpdateChannel): Promise<UpdaterState> {
    await this.deps.settings.update({ updateChannel: channel });
    if (this.state.status === "disabled") {
      this.set({ status: "disabled", channel });
      return this.state;
    }
    this.applyChannel();
    if (this.state.status !== "downloading" && this.state.status !== "ready") {
      this.set({ status: "idle", channel });
      void this.check();
    }
    return this.state;
  }

  /** Verifica (e, se houver, descarrega) uma atualização. Chamadas concorrentes partilham a mesma. */
  check(): Promise<void> {
    if (this.state.status === "disabled" || this.state.status === "ready" || this.state.status === "downloading") {
      return Promise.resolve();
    }
    this.running ??= this.doCheck().finally(() => (this.running = null));
    return this.running;
  }

  private async doCheck(): Promise<void> {
    const channel = this.channel();
    this.set({ status: "checking", channel });
    try {
      const result = await autoUpdater.checkForUpdates();
      if (!result?.isUpdateAvailable) {
        this.set({ status: "up-to-date", channel, checkedAt: new Date().toISOString() });
        return;
      }
      const info = result.updateInfo;
      const statement = verifyStatement(await this.fetchStatement(info.version), this.deps.keys);
      assertDeclared(info, statement);

      this.set({ status: "downloading", channel, version: info.version, percent: 0 });
      await autoUpdater.downloadUpdate();
      this.set({ status: "ready", channel, version: info.version });
    } catch (err) {
      const code = err instanceof UpdateVerificationError ? err.code : "update_failed";
      if (code !== "update_failed") console.error("[updater] atualização recusada:", code);
      else console.error("[updater]", err);
      this.set({ status: "error", channel, error: code });
    }
  }

  private async fetchStatement(version: string): Promise<unknown> {
    const response = await net.fetch(statementUrl(this.deps.feed!, version), { redirect: "follow" });
    if (!response.ok) throw new UpdateVerificationError("update_signature_invalid");
    const text = await response.text();
    if (text.length > MAX_STATEMENT_BYTES) throw new UpdateVerificationError("update_signature_invalid");
    try {
      return JSON.parse(text);
    } catch {
      throw new UpdateVerificationError("update_signature_invalid");
    }
  }

  /** Reinicia e instala a atualização descarregada (e verificada). */
  install(): boolean {
    if (this.state.status !== "ready") return false;
    setImmediate(() => autoUpdater.quitAndInstall());
    return true;
  }

  dispose(): void {
    clearInterval(this.timer);
  }

  private set(state: UpdaterState): void {
    if (state.status !== this.state.status) {
      const version = "version" in state ? ` v${state.version}` : "";
      const error = state.status === "error" ? ` (${state.error})` : "";
      console.info(`[updater] ${state.status}${version}${error} · launcher v${app.getVersion()} · canal ${state.channel}`);
    }
    this.state = state;
    this.deps.emit(state);
  }
}
