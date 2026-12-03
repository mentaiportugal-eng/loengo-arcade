/** Mensagens entre o main process e o utilityProcess do instalador. */

export interface FileTask {
  path: string;
  size: number;
  sha256: string;
  executable: boolean;
  /** URL pré-assinado (obrigatório se não houver reuseFrom, fallback se houver). */
  url?: string;
  reuseFrom?: string;
}

export type WorkerRequest =
  | { type: "place"; jobId: string; root: string; files: FileTask[] }
  | { type: "verify"; jobId: string; root: string; files: Array<Pick<FileTask, "path" | "size" | "sha256">> }
  | { type: "cancel"; jobId: string };

export type WorkerResponse =
  | { type: "progress"; jobId: string; bytes: number }
  | { type: "done"; jobId: string; corrupted?: string[] }
  | { type: "error"; jobId: string; message: string };
