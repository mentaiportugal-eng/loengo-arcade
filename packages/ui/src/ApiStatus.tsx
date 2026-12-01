import { useEffect, useState } from "react";

import type { ApiClient } from "@anhara/api-client";

type State =
  | { kind: "loading" }
  | { kind: "ok"; version: string }
  | { kind: "error"; message: string };

/** Mostra se a API responde. Partilhado entre web e desktop (sem estilos nesta fase). */
export function ApiStatus({ client }: { client: ApiClient }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    client
      .GET("/health", { signal: controller.signal })
      .then(({ data, error }) => {
        if (data) setState({ kind: "ok", version: data.version });
        else setState({ kind: "error", message: JSON.stringify(error) });
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setState({ kind: "error", message: String(err) });
      });
    return () => controller.abort();
  }, [client]);

  switch (state.kind) {
    case "loading":
      return <p>API: a verificar…</p>;
    case "ok":
      return <p>API: online (v{state.version})</p>;
    case "error":
      return <p role="alert">API: indisponível ({state.message})</p>;
  }
}
