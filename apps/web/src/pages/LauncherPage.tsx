import { IconDownload, IconMonitor, IconShield, Panel, useRuntime } from "@loengo/ui";

/** Loengo Launcher: o que é, porque é seguro e onde obter (a web não instala jogos). */
export function LauncherPage() {
  const { launcherDownloadUrl } = useRuntime();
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
          {launcherDownloadUrl ? (
            <a className="btn btn-primary" href={launcherDownloadUrl} rel="noopener noreferrer" target="_blank">
              <IconDownload width={16} height={16} /> Descarregar para Windows, Linux ou macOS
            </a>
          ) : (
            <p className="muted">O download público do launcher ainda não está configurado nesta instalação.</p>
          )}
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
