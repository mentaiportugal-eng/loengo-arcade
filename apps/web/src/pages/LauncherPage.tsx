import { Link } from "react-router";

import { IconDownload, IconMonitor, IconShield, Panel } from "@loengo/ui";

import { DESKTOP_OS as os } from "../launcherDownload";
import { useSeo } from "../seo";

/** Loengo Launcher: o que é, porque é seguro e onde obter (a web não instala jogos). */
export function LauncherPage() {
  useSeo({
    title: "Loengo Launcher",
    description: "O Loengo Launcher instala e atualiza os jogos de PC do Loengo de forma segura: cada ficheiro é verificado antes de jogar.",
    path: "/launcher",
  });
  return (
    <>
      <div className="page-head">
        <h1>
          <IconMonitor /> Loengo Launcher
        </h1>
      </div>
      <div className="baga-stack">
        <Panel title="Jogos Desktop, instalados com segurança">
          <ul>
            <li>Manifesto de cada versão assinado (Ed25519); o launcher recusa assinaturas desconhecidas.</li>
            <li>SHA-256 verificado em cada ficheiro, no download e em “Verificar ficheiros”.</li>
            <li>Downloads retomáveis, atualizações incrementais e canal beta opcional por jogo.</li>
            <li>Jogos Web numa janela isolada, sem acesso ao sistema nem à tua sessão.</li>
          </ul>
          <div className="launcher-download">
            <Link className="btn btn-primary" to="/download">
              <IconDownload width={16} height={16} /> {os ? `Baixar para ${os}` : "Baixar o Loengo Launcher"}
            </Link>
            <span className="muted">Também para Windows, macOS e Linux.</span>
          </div>
        </Panel>
        <Panel title="Downloads">
          <p className="muted" id="downloads">
            <IconShield width={14} height={14} /> No browser não há downloads de jogos: os jogos Web correm aqui, numa
            sandbox; os Desktop instalam-se no launcher.
          </p>
        </Panel>
      </div>
    </>
  );
}
