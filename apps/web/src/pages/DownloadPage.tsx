/**
 * Baixar o Loengo Launcher: deteta o sistema do visitante e sugere o instalador certo; mostra
 * também todas as versões (Windows, macOS, Linux), com tamanho e SHA-256 para verificar.
 */
import { useEffect } from "react";
import { useLocation } from "react-router";

import type { Schemas } from "@loengo/api-client";
import { IconDownload, IconMonitor, IconShield } from "@loengo/ui";

import { api } from "../api";
import { useAsync } from "../hooks/useAsync";
import { DESKTOP_OS, type DesktopOs } from "../launcherDownload";
import { useSeo } from "../seo";

type Downloads = Schemas["LauncherDownloadsOut"];
type File = Schemas["LauncherFileOut"];
type OsKey = File["os"];

const OS_KEY: Record<DesktopOs, OsKey> = {
  Windows: "windows",
  macOS: "macos",
  Linux: "linux",
};

const SYSTEMS: {
  key: OsKey;
  name: DesktopOs;
  requirement: string;
  install: string;
  checksum: string;
}[] = [
  {
    key: "windows",
    name: "Windows",
    requirement: "Windows 10 ou 11, 64 bits",
    install:
      "Abre o instalador e segue os passos. Não precisa de permissões de administrador. O instalador ainda não tem assinatura digital: se o Windows mostrar «O Windows protegeu o PC», carrega em «Mais informações» e depois em «Executar mesmo assim».",
    checksum: "Get-FileHash -Algorithm SHA256",
  },
  {
    key: "macos",
    name: "macOS",
    requirement: "macOS 11 ou mais recente",
    install:
      "Abre o .dmg e arrasta o Loengo para a pasta Aplicações. A app ainda não está registada na Apple: se o macOS disser que não a consegue verificar, abre Definições do Sistema → Privacidade e Segurança e carrega em «Abrir mesmo assim».",
    checksum: "shasum -a 256",
  },
  {
    key: "linux",
    name: "Linux",
    requirement: "64 bits (x86_64)",
    install: "",
    checksum: "sha256sum",
  },
];

const FORMAT: Record<File["format"], { label: string; hint: string }> = {
  exe: { label: "Instalador .exe", hint: "Recomendado" },
  dmg: { label: "Imagem de disco .dmg", hint: "" },
  appimage: { label: "AppImage", hint: "Qualquer distribuição" },
  deb: { label: "Pacote .deb", hint: "Ubuntu, Debian, Linux Mint" },
};

// Ordem de preferência dentro de cada sistema (o primeiro é o sugerido).
const PREFERRED: File["format"][] = ["exe", "dmg", "appimage", "deb"];

const megabytes = new Intl.NumberFormat("pt-PT", { maximumFractionDigits: 0 });
const day = new Intl.DateTimeFormat("pt-PT", { dateStyle: "long" });

const size = (bytes: number) => `${megabytes.format(bytes / 1_000_000)} MB`;

function archLabel(file: File): string {
  if (file.os === "macos")
    return file.arch === "arm64"
      ? "Apple Silicon (M1 ou mais recente)"
      : "Intel";
  return file.arch === "arm64" ? "ARM 64 bits" : "64 bits";
}

function filesFor(downloads: Downloads, os: OsKey): File[] {
  return (downloads.files ?? [])
    .filter((f) => f.os === os)
    .sort(
      (a, b) =>
        PREFERRED.indexOf(a.format) - PREFERRED.indexOf(b.format) ||
        a.arch.localeCompare(b.arch),
    );
}

export function DownloadPage() {
  useSeo({
    title: "Descarregar o Loengo Launcher",
    description: "Instala o Loengo Launcher no PC (Windows, Linux ou macOS) para jogar os jogos de PC do Loengo, com atualizações automáticas e verificadas.",
    path: "/download",
  });
  const state = useAsync(async () => {
    const { data } = await api.GET("/v1/launcher/downloads");
    if (!data) throw new Error("load_failed");
    return data;
  }, []);
  // /download#windows (ex.: vindo da página do launcher): os cartões só existem depois de carregar.
  const { hash } = useLocation();
  useEffect(() => {
    if (state.status === "ok" && hash) document.getElementById(hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [state.status, hash]);

  return (
    <section className="download">
      <div className="download-head">
        <h1>
          <IconMonitor /> Baixar o Loengo
        </h1>
        <p className="baga-hero-lead">
          O Loengo Launcher instala e atualiza os jogos Desktop, conta o tempo
          de jogo e abre os jogos Web numa janela própria. Grátis.
        </p>
        {state.status === "ok" && state.data.available && (
          <p className="muted">
            Versão {state.data.version}
            {state.data.released_at && (
              <> · {day.format(new Date(state.data.released_at))}</>
            )}
          </p>
        )}
      </div>

      {state.status === "loading" ? (
        <p className="muted">A carregar…</p>
      ) : state.status === "error" ? (
        <p role="alert">
          Não foi possível carregar as versões. Tenta outra vez daqui a pouco.
        </p>
      ) : !state.data.available ? (
        <p className="download-empty">
          O download do Loengo Launcher ainda não está disponível. Volta em
          breve.
        </p>
      ) : (
        <>
          <Suggestion downloads={state.data} />
          <h2>Todas as versões</h2>
          <div className="download-systems">
            {[...SYSTEMS]
              .sort(
                (a, b) =>
                  Number(b.name === DESKTOP_OS) - Number(a.name === DESKTOP_OS),
              )
              .map((system) => (
                <SystemCard
                  key={system.key}
                  system={system}
                  files={filesFor(state.data, system.key)}
                />
              ))}
          </div>
          <p className="muted download-note">
            <IconShield width={14} height={14} /> Descarrega o Loengo só daqui.
            Para confirmar que o ficheiro não foi alterado, compara o SHA-256 em
            “Verificar o ficheiro”.
          </p>
        </>
      )}
    </section>
  );
}

/** O instalador sugerido para o computador de quem visita. */
function Suggestion({ downloads }: { downloads: Downloads }) {
  if (!DESKTOP_OS) {
    return (
      <div className="download-suggest">
        <div>
          <strong>O Loengo Launcher é para computador</strong>
          <p className="muted">
            Abre esta página no teu PC ou Mac para o instalar. As versões estão
            todas abaixo.
          </p>
        </div>
      </div>
    );
  }
  const files = filesFor(downloads, OS_KEY[DESKTOP_OS]);
  const first = files[0];
  if (!first) {
    return (
      <div className="download-suggest">
        <div>
          <strong>Ainda não há versão para {DESKTOP_OS}</strong>
          <p className="muted">
            Estamos a trabalhar nisso. Por agora, o Loengo está disponível para
            os sistemas abaixo.
          </p>
        </div>
      </div>
    );
  }
  // No Mac com as duas arquiteturas, o browser não diz qual é: mostram-se as duas lado a lado.
  const rest = files.slice(1);
  const primary =
    DESKTOP_OS === "macOS"
      ? files.filter((f) => f.format === first.format)
      : [first];
  const others =
    DESKTOP_OS === "macOS" ? files.filter((f) => !primary.includes(f)) : rest;
  return (
    <div className="download-suggest">
      <div>
        <span className="baga-eyebrow">Recomendado para o teu computador</span>
        <strong>Loengo para {DESKTOP_OS}</strong>
        <p className="muted">
          {SYSTEMS.find((s) => s.name === DESKTOP_OS)?.requirement}
        </p>
      </div>
      <div className="download-suggest-actions">
        {primary.map((file) => (
          <a
            key={file.file_name}
            className="btn btn-primary"
            href={file.url}
            download
          >
            <IconDownload width={16} height={16} /> Baixar para {DESKTOP_OS}
            {primary.length > 1 && (
              <> ({file.arch === "arm64" ? "Apple Silicon" : "Intel"})</>
            )}
          </a>
        ))}
        <span className="muted">
          {FORMAT[first.format].label} · {size(first.size_bytes)}
          {others.length > 0 && (
            <>
              {" · ou "}
              {others.map((file, i) => (
                <span key={file.file_name}>
                  {i > 0 && ", "}
                  <a href={file.url} download>
                    {FORMAT[file.format].label}
                  </a>
                </span>
              ))}
            </>
          )}
        </span>
      </div>
    </div>
  );
}

function SystemCard({
  system,
  files,
}: {
  system: (typeof SYSTEMS)[number];
  files: File[];
}) {
  const current = DESKTOP_OS === system.name;
  return (
    <article
      id={system.key}
      className={current ? "download-system is-current" : "download-system"}
      aria-current={current || undefined}
    >
      <header>
        <h3>{system.name}</h3>
        {current && <span className="download-yours">O teu sistema</span>}
      </header>
      <p className="muted">{system.requirement}</p>
      {files.length === 0 ? (
        <p className="muted">Em breve.</p>
      ) : (
        <ul className="download-files">
          {files.map((file) => (
            <li key={file.file_name}>
              <div>
                <strong>{FORMAT[file.format].label}</strong>
                <span className="muted">
                  {[
                    FORMAT[file.format].hint,
                    archLabel(file),
                    size(file.size_bytes),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </div>
              <a
                className="btn btn-sm"
                href={file.url}
                download
                aria-label={`Baixar ${file.file_name}`}
              >
                <IconDownload width={14} height={14} /> Baixar
              </a>
              <details>
                <summary>Verificar o ficheiro</summary>
                <p className="muted">SHA-256 de {file.file_name}:</p>
                <code className="download-hash">{file.sha256}</code>
                <p className="muted">
                  Compara com o resultado de{" "}
                  <code>
                    {system.checksum} {file.file_name}
                  </code>
                  .
                </p>
              </details>
            </li>
          ))}
        </ul>
      )}
      {files.length > 0 && <Install system={system} files={files} />}
    </article>
  );
}

function Install({
  system,
  files,
}: {
  system: (typeof SYSTEMS)[number];
  files: File[];
}) {
  if (system.key !== "linux")
    return <p className="download-install">{system.install}</p>;
  const appImage = files.find((f) => f.format === "appimage");
  const deb = files.find((f) => f.format === "deb");
  return (
    <div className="download-install">
      {appImage && (
        <p>
          AppImage: dá permissão de execução e abre-o.
          <code>
            chmod +x {appImage.file_name} && ./{appImage.file_name}
          </code>
        </p>
      )}
      {deb && (
        <p>
          .deb: instala com o apt.
          <code>sudo apt install ./{deb.file_name}</code>
        </p>
      )}
    </div>
  );
}
