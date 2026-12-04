import { useEffect, useState } from "react";

import type { UpdaterState } from "@anhara/core";

const ERRORS: Record<string, string> = {
  update_signature_invalid: "atualização recusada: assinatura inválida",
  update_not_declared: "atualização recusada: ficheiro não declarado",
  update_failed: "não foi possível verificar atualizações",
};

function describe(state: UpdaterState): string {
  switch (state.status) {
    case "disabled":
      return "atualizações automáticas desativadas neste build";
    case "idle":
      return "";
    case "checking":
      return "a procurar atualizações…";
    case "up-to-date":
      return "atualizado";
    case "downloading":
      return `a descarregar v${state.version}… ${state.percent}%`;
    case "ready":
      return `v${state.version} pronta`;
    case "error":
      return ERRORS[state.error] ?? state.error;
  }
}

/** Estado das atualizações do launcher e escolha do canal (estável/beta). */
export function UpdaterBar() {
  const [state, setState] = useState<UpdaterState | null>(null);

  useEffect(() => {
    void window.anhara.updater.state().then(setState);
    return window.anhara.onEvent((event) => {
      if (event.type === "updater") setState(event.state);
    });
  }, []);

  if (!state) return null;
  return (
    <span data-testid="updater" data-status={state.status}>
      <label>
        Canal{" "}
        <select
          value={state.channel}
          onChange={(e) => void window.anhara.updater.setChannel(e.currentTarget.value as "stable" | "beta").then(setState)}
        >
          <option value="stable">estável</option>
          <option value="beta">beta</option>
        </select>
      </label>{" "}
      {describe(state)}
      {state.status === "ready" && (
        <>
          {" "}
          <button type="button" onClick={() => void window.anhara.updater.install()}>
            Reiniciar e atualizar
          </button>
        </>
      )}
      {(state.status === "up-to-date" || state.status === "error" || state.status === "idle") && (
        <>
          {" "}
          <button type="button" className="link" onClick={() => void window.anhara.updater.check().then(setState)}>
            procurar
          </button>
        </>
      )}
    </span>
  );
}
