/**
 * Instalador em utilityProcess: downloads, hashing e escrita em disco fora do main
 * process, para que a UI e o IPC nunca bloqueiem com ficheiros de vários GB.
 */
import { placeFile, runPool, verifyFiles } from "./files";
import type { WorkerRequest, WorkerResponse } from "./worker-protocol";

const DOWNLOAD_CONCURRENCY = 4;
const PROGRESS_INTERVAL_MS = 200;

const port = process.parentPort;
const jobs = new Map<string, AbortController>();

function send(message: WorkerResponse) {
  port.postMessage(message);
}

function progressReporter(jobId: string) {
  let pending = 0;
  const timer = setInterval(flush, PROGRESS_INTERVAL_MS);
  function flush() {
    if (pending !== 0) send({ type: "progress", jobId, bytes: pending });
    pending = 0;
  }
  return {
    add: (n: number) => (pending += n),
    stop: () => {
      clearInterval(timer);
      flush();
    },
  };
}

async function handle(request: Exclude<WorkerRequest, { type: "cancel" }>) {
  const controller = new AbortController();
  jobs.set(request.jobId, controller);
  const progress = progressReporter(request.jobId);
  const options = { signal: controller.signal, onBytes: progress.add };
  try {
    if (request.type === "place") {
      await runPool(request.files, DOWNLOAD_CONCURRENCY, (file) => placeFile(file, request.root, options));
      progress.stop();
      send({ type: "done", jobId: request.jobId });
    } else {
      const corrupted = await verifyFiles(request.root, request.files, options);
      progress.stop();
      send({ type: "done", jobId: request.jobId, corrupted });
    }
  } catch (err) {
    progress.stop();
    send({ type: "error", jobId: request.jobId, message: controller.signal.aborted ? "cancelled" : String(err) });
  } finally {
    jobs.delete(request.jobId);
  }
}

port.on("message", (event: { data: WorkerRequest }) => {
  const request = event.data;
  if (request.type === "cancel") {
    jobs.get(request.jobId)?.abort();
    return;
  }
  void handle(request);
});
