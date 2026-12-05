import { AppLink, VerifiedBadge } from "@loengo/ui";

import { describeError, formatBytes } from "./api";
import type { Launcher } from "./useLauncher";

const PHASE: Record<string, string> = {
  preparing: "A preparar",
  downloading: "A descarregar",
  finalizing: "A verificar e finalizar",
};

/** Downloads em curso, erros recentes e jogos instalados neste computador. */
export function DownloadsView({ launcher }: { launcher: Launcher }) {
  const active = Object.entries(launcher.progress);
  const errors = Object.entries(launcher.lastError);
  return (
    <section>
      <div className="page-head">
        <h1>Downloads</h1>
      </div>
      <div className="baga-stack">
        {active.length === 0 && <p className="baga-empty">Nenhum download em curso.</p>}
        {active.map(([slug, p]) => {
          const pct = p.bytesTotal ? Math.floor((p.bytesDone / p.bytesTotal) * 100) : 0;
          return (
            <div key={slug} className="baga-panel" data-testid="install-progress">
              <div className="baga-row">
                <AppLink to={`/games/${slug}`}>{slug}</AppLink>
                <span className="subtle">
                  {PHASE[p.phase]} · {pct}% ({formatBytes(p.bytesDone)} de {formatBytes(p.bytesTotal)})
                </span>
              </div>
              <div className="baga-progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
                <span style={{ width: `${pct}%` }} />
              </div>
            </div>
          );
        })}
        {errors.map(([slug, code]) => (
          <p key={slug} role="alert">
            {slug}: {describeError(code)}
          </p>
        ))}

        <h2>Instalados neste computador</h2>
        {launcher.installed.length === 0 ? (
          <p className="muted">Nenhum jogo instalado.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Jogo</th>
                <th>Versão</th>
                <th>Tamanho</th>
                <th>Integridade</th>
              </tr>
            </thead>
            <tbody>
              {launcher.installed.map((g) => (
                <tr key={g.gameId}>
                  <td>
                    <AppLink to={`/games/${g.slug}`}>{g.title}</AppLink>
                  </td>
                  <td>
                    v{g.version}
                    {g.channel === "beta" && " (beta)"}
                  </td>
                  <td>{formatBytes(g.sizeBytes)}</td>
                  <td>
                    <VerifiedBadge />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
