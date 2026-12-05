import { useEffect, useState } from "react";

import type { UpdaterState } from "@loengo/core";

const ERRORS: Record<string, string> = {
  update_signature_invalid: "Atualização recusada: assinatura inválida.",
  update_not_declared: "Atualização recusada: ficheiro não declarado.",
  update_failed: "Não foi possível verificar atualizações.",
};

function describe(state: UpdaterState): string {
  switch (state.status) {
    case "disabled":
      return "Atualizações automáticas desativadas neste build.";
    case "idle":
      return "Ainda não procurou atualizações.";
    case "checking":
      return "A procurar atualizações…";
    case "up-to-date":
      return "Tens a versão mais recente.";
    case "downloading":
      return `A descarregar v${state.version}… ${state.percent}%`;
    case "ready":
      return `A versão ${state.version} está pronta a instalar.`;
    case "error":
      return ERRORS[state.error] ?? state.error;
  }
}

/** Estado das atualizações do launcher e escolha do canal (estável/beta). */
export function UpdaterBar() {
  const [state, setState] = useState<UpdaterState | null>(null);

  useEffect(() => {
    void window.loengo.updater.state().then(setState);
    return window.loengo.onEvent((event) => {
      if (event.type === "updater") setState(event.state);
    });
  }, []);

  if (!state) return null;
  const canCheck = state.status === "up-to-date" || state.status === "error" || state.status === "idle";
  return (
    <div className="updater" data-testid="updater" data-status={state.status}>
      <label className="updater-channel">
        <span>Canal</span>
        <select
          value={state.channel}
          onChange={(e) => void window.loengo.updater.setChannel(e.currentTarget.value as "stable" | "beta").then(setState)}
        >
          <option value="stable">Estável</option>
          <option value="beta">Beta</option>
        </select>
      </label>
      <p className="updater-status" role={state.status === "error" ? "alert" : "status"}>
        {describe(state)}
      </p>
      {state.status === "ready" && (
        <button type="button" className="btn-primary btn-sm" onClick={() => void window.loengo.updater.install()}>
          Reiniciar e atualizar
        </button>
      )}
      {canCheck && (
        <button type="button" className="btn-sm" onClick={() => void window.loengo.updater.check().then(setState)}>
          Procurar atualizações
        </button>
      )}
    </div>
  );
}
