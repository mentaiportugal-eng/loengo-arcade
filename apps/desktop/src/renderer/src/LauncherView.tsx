import type { AppInfo } from "@loengo/core";
import { IconShield, Panel } from "@loengo/ui";

import { UpdaterBar } from "./UpdaterBar";

/** Estado do Loengo Launcher: versão, atualizações (assinadas) e garantias de segurança. */
export function LauncherView({ appInfo }: { appInfo: AppInfo }) {
  return (
    <section>
      <div className="page-head">
        <h1>Loengo Launcher</h1>
        <span className="baga-badge baga-badge--installed">Ligado</span>
      </div>
      <div className="baga-stack">
        <Panel title="Este computador">
          <dl>
            <div>
              <dt>Versão</dt>
              <dd>v{appInfo.appVersion}</dd>
            </div>
            <div>
              <dt>Sistema</dt>
              <dd>
                {appInfo.os ?? appInfo.platform} / {appInfo.arch}
              </dd>
            </div>
          </dl>
        </Panel>
        <Panel title="Atualizações">
          <UpdaterBar />
          <p className="subtle">
            Cada atualização do launcher é verificada com uma declaração assinada (Ed25519) antes de ser descarregada.
          </p>
        </Panel>
        <Panel title="Segurança dos jogos">
          <ul>
            <li>
              <IconShield width={14} height={14} /> Manifestos assinados pelo Loengo; chaves desconhecidas são recusadas.
            </li>
            <li>SHA-256 de cada ficheiro verificado no download e em “Verificar ficheiros”.</li>
            <li>Jogos Web numa janela isolada, sem acesso ao sistema nem à tua sessão.</li>
          </ul>
        </Panel>
      </div>
    </section>
  );
}
