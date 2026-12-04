/**
 * Windows Job Objects: um "process group" por jogo.
 *
 * Os descendentes de um processo num Job ficam no mesmo Job (salvo breakaway, que não
 * permitimos). Assim, TerminateJobObject termina a árvore inteira, incluindo processos
 * órfãos (ex.: um executável "stub" que lança o jogo real e sai), que o `taskkill /T` não
 * encontra porque segue a cadeia de PIDs pais.
 *
 * Sem JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, de propósito: tal como no Linux/macOS, os jogos
 * continuam a correr se o launcher fechar.
 *
 * Limitação: o processo é atribuído ao Job logo depois do spawn (o Node não cria processos
 * suspensos); filhos criados nesses primeiros milissegundos podem escapar.
 *
 * Win32 via koffi (FFI com binários pré-compilados), carregado só no Windows.
 */
import { createRequire } from "node:module";

type Handle = unknown;

interface Kernel32 {
  CreateJobObjectW(attrs: null, name: null): Handle;
  OpenProcess(access: number, inherit: boolean, pid: number): Handle;
  AssignProcessToJobObject(job: Handle, proc: Handle): boolean;
  TerminateJobObject(job: Handle, exitCode: number): boolean;
  QueryInformationJobObject(job: Handle, infoClass: number, info: unknown, length: number, returned: null): boolean;
  CloseHandle(handle: Handle): boolean;
  GetLastError(): number;
}

const PROCESS_TERMINATE = 0x0001;
const PROCESS_SET_QUOTA = 0x0100;
const JobObjectBasicAccountingInformation = 1;

let kernel32: Kernel32 | null | undefined;
let accountingType: unknown;
let koffiRef: typeof import("koffi") | undefined;

function load(): Kernel32 | null {
  if (kernel32 !== undefined) return kernel32;
  kernel32 = null;
  if (process.platform !== "win32") return null;
  try {
    // require em runtime: o koffi é externo ao bundle (binário nativo).
    const koffi = createRequire(__filename)("koffi") as typeof import("koffi");
    koffiRef = koffi;
    const lib = koffi.load("kernel32.dll");
    const HANDLE = koffi.pointer("HANDLE", koffi.opaque());
    accountingType = koffi.struct("JOBOBJECT_BASIC_ACCOUNTING_INFORMATION", {
      TotalUserTime: "int64",
      TotalKernelTime: "int64",
      ThisPeriodTotalUserTime: "int64",
      ThisPeriodTotalKernelTime: "int64",
      TotalPageFaultCount: "uint32",
      TotalProcesses: "uint32",
      ActiveProcesses: "uint32",
      TotalTerminatedProcesses: "uint32",
    });
    kernel32 = {
      CreateJobObjectW: lib.func("__stdcall", "CreateJobObjectW", HANDLE, ["void *", "void *"]),
      OpenProcess: lib.func("__stdcall", "OpenProcess", HANDLE, ["uint32", "bool", "uint32"]),
      AssignProcessToJobObject: lib.func("__stdcall", "AssignProcessToJobObject", "bool", [HANDLE, HANDLE]),
      TerminateJobObject: lib.func("__stdcall", "TerminateJobObject", "bool", [HANDLE, "uint32"]),
      QueryInformationJobObject: lib.func("__stdcall", "QueryInformationJobObject", "bool", [
        HANDLE,
        "int",
        koffi.out(koffi.pointer(accountingType as never)),
        "uint32",
        "void *",
      ]),
      CloseHandle: lib.func("__stdcall", "CloseHandle", "bool", [HANDLE]),
      GetLastError: lib.func("__stdcall", "GetLastError", "uint32", []),
    } as unknown as Kernel32;
  } catch (err) {
    console.error("[win-job] koffi indisponível; a usar taskkill", err);
    kernel32 = null;
  }
  return kernel32;
}

export class ProcessJob {
  private closed = false;

  private constructor(
    private readonly k: Kernel32,
    private readonly job: Handle,
  ) {}

  /** Cria um Job e põe lá o processo. Devolve null se não for possível (fallback: taskkill). */
  static attach(pid: number): ProcessJob | null {
    const k = load();
    if (!k) return null;
    const job = k.CreateJobObjectW(null, null);
    if (!job) return null;
    const proc = k.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, false, pid);
    if (!proc) {
      k.CloseHandle(job);
      return null;
    }
    const ok = k.AssignProcessToJobObject(job, proc);
    const error = ok ? 0 : k.GetLastError();
    k.CloseHandle(proc);
    if (!ok) {
      console.error(`[win-job] AssignProcessToJobObject falhou (erro ${error})`);
      k.CloseHandle(job);
      return null;
    }
    return new ProcessJob(k, job);
  }

  /** Número de processos vivos no Job (o principal e todos os descendentes). */
  activeProcesses(): number {
    if (this.closed) return 0;
    const info: Record<string, number> = {};
    const size = koffiRef ? koffiRef.sizeof(accountingType as never) : 0;
    if (!this.k.QueryInformationJobObject(this.job, JobObjectBasicAccountingInformation, info, size, null)) return 0;
    return Number(info["ActiveProcesses"] ?? 0);
  }

  /** Termina todos os processos do Job. */
  terminate(exitCode = 1): void {
    if (!this.closed) this.k.TerminateJobObject(this.job, exitCode);
  }

  close(): void {
    if (this.closed) return;
    this.closed = true;
    this.k.CloseHandle(this.job);
  }
}
