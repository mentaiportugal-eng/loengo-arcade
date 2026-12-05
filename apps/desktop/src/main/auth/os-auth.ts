/**
 * Confirmação de presença pelo sistema operativo, antes de usar a palavra-passe guardada:
 * - macOS: Touch ID (systemPreferences.promptTouchID);
 * - Windows: Windows Hello (UserConsentVerifier, via Windows PowerShell);
 * - Linux: polkit (o agente do ambiente gráfico pede a palavra-passe da sessão). Precisa da
 *   ação `ao.loengo.launcher.use-saved-password`, instalada pelo pacote .deb
 *   (build/linux/ao.loengo.launcher.policy).
 *
 * Isto é uma barreira local (quem está ao computador é o dono da sessão do SO). A palavra-passe
 * em si continua cifrada pelo SO (safeStorage) e nunca sai do main process.
 */
import { execFile } from "node:child_process";
import { access, readFile } from "node:fs/promises";

import type { OsAuthMethod } from "@loengo/core/ipc";
import { systemPreferences } from "electron";

export type OsAuthOutcome = "ok" | "cancelled" | "unavailable";

export interface OsAuthenticator {
  /** Método disponível neste computador, ou null. */
  method(): Promise<OsAuthMethod | null>;
  verify(reason: string): Promise<OsAuthOutcome>;
}

export const POLKIT_ACTION = "ao.loengo.launcher.use-saved-password";
const POLKIT_POLICY = "/usr/share/polkit-1/actions/ao.loengo.launcher.policy";
const TIMEOUT_MS = 120_000;

type Exec = (file: string, args: string[]) => Promise<{ code: number; stdout: string }>;

const run: Exec = (file, args) =>
  new Promise((resolve) => {
    execFile(file, args, { timeout: TIMEOUT_MS, windowsHide: true }, (err, stdout) => {
      const code = err ? (typeof err.code === "number" ? err.code : -1) : 0;
      resolve({ code, stdout: String(stdout) });
    });
  });

// --- macOS -------------------------------------------------------------------

function touchId(): OsAuthenticator {
  return {
    method: async () => (systemPreferences.canPromptTouchID() ? "touch-id" : null),
    async verify(reason) {
      if (!systemPreferences.canPromptTouchID()) return "unavailable";
      return systemPreferences.promptTouchID(reason).then(
        () => "ok" as const,
        () => "cancelled" as const,
      );
    },
  };
}

// --- Windows -----------------------------------------------------------------

// WinRT a partir do Windows PowerShell 5.1 (incluído no Windows 10/11). O motivo vai em base64
// para nunca ser interpretado pelo PowerShell.
const HELLO_SCRIPT = `
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation\`1' } | Select-Object -First 1
function Await($op, [Type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
$null = [Windows.Security.Credentials.UI.UserConsentVerifier, Windows.Security.Credentials.UI, ContentType = WindowsRuntime]
$avail = Await ([Windows.Security.Credentials.UI.UserConsentVerifier]::CheckAvailabilityAsync()) ([Windows.Security.Credentials.UI.UserConsentVerifierAvailability])
if ($args[0] -eq 'check') { Write-Output $avail; exit 0 }
if ($avail -ne 'Available') { Write-Output $avail; exit 0 }
$reason = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($args[1]))
Write-Output (Await ([Windows.Security.Credentials.UI.UserConsentVerifier]::RequestVerificationAsync($reason)) ([Windows.Security.Credentials.UI.UserConsentVerificationResult]))
`;

export function windowsHello(exec: Exec = run): OsAuthenticator {
  const ps = (mode: "check" | "verify", reason = "") => {
    const encoded = Buffer.from(HELLO_SCRIPT, "utf16le").toString("base64");
    // -EncodedCommand não aceita argumentos: o script lê-os de $args via um wrapper.
    const wrapper = `& ([ScriptBlock]::Create([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('${encoded}')))) '${mode}' '${Buffer.from(reason, "utf8").toString("base64")}'`;
    return exec("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", wrapper]);
  };
  let available: Promise<boolean> | null = null;
  return {
    async method() {
      available ??= ps("check").then((r) => r.code === 0 && r.stdout.trim() === "Available");
      return (await available) ? "windows-hello" : null;
    },
    async verify(reason) {
      const r = await ps("verify", reason);
      const result = r.stdout.trim();
      if (r.code === 0 && result === "Verified") return "ok";
      if (r.code !== 0 || ["DeviceNotPresent", "NotConfiguredForUser", "DisabledByPolicy"].includes(result)) {
        available = null;
        return "unavailable";
      }
      return "cancelled";
    },
  };
}

// --- Linux -------------------------------------------------------------------

/** `pid,start-time,uid` (forma não ambígua para o polkit). */
async function polkitSubject(): Promise<string> {
  const stat = await readFile(`/proc/${process.pid}/stat`, "utf8");
  // O 2.º campo (comm) pode ter espaços/parênteses: conta-se a partir do último ")".
  const fields = stat.slice(stat.lastIndexOf(")") + 2).split(" ");
  const startTime = fields[19]; // campo 22 do stat
  return `${process.pid},${startTime},${process.getuid?.() ?? 0}`;
}

export function polkit(exec: Exec = run, policyFile = POLKIT_POLICY): OsAuthenticator {
  const available = async () => {
    try {
      await access(policyFile);
      return (await exec("pkcheck", ["--version"])).code === 0;
    } catch {
      return false;
    }
  };
  return {
    method: async () => ((await available()) ? "polkit" : null),
    async verify() {
      // O texto do diálogo vem da política (message), não do launcher.
      if (!(await available())) return "unavailable";
      const r = await exec("pkcheck", [
        "--action-id",
        POLKIT_ACTION,
        "--process",
        await polkitSubject(),
        "--allow-user-interaction",
      ]);
      return r.code === 0 ? "ok" : "cancelled";
    },
  };
}

const none: OsAuthenticator = { method: async () => null, verify: async () => "unavailable" };

export function createOsAuthenticator(): OsAuthenticator {
  if (process.platform === "darwin") return touchId();
  if (process.platform === "win32") return windowsHello();
  if (process.platform === "linux") return polkit();
  return none;
}
