import { useEffect, useState, type DependencyList } from "react";

export type AsyncState<T> =
  | { status: "loading" }
  | { status: "ok"; data: T }
  | { status: "error"; error: string };

type Settled<T> = Exclude<AsyncState<T>, { status: "loading" }>;

/**
 * Carregamento simples com cancelamento. Sem cache: suficiente para a Fase 1.
 * O estado "loading" é derivado: um resultado só conta se pertencer às deps atuais.
 */
export function useAsync<T>(load: (signal: AbortSignal) => Promise<T>, deps: DependencyList): AsyncState<T> {
  const key = JSON.stringify(deps);
  const [result, setResult] = useState<{ key: string; state: Settled<T> } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, state: { status: "ok", data } });
      },
      (err: unknown) => {
        if (!controller.signal.aborted) setResult({ key, state: { status: "error", error: String(err) } });
      },
    );
    return () => controller.abort();
    // `load` é recriado em cada render; as dependências reais estão em `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return result?.key === key ? result.state : { status: "loading" };
}

export class NotFoundError extends Error {
  override name = "NotFoundError";
}
