/**
 * Documentação para estúdios (/dev/docs/…): os guias de docs/developers, em Markdown.
 * O conteúdo é nosso e entra no build (import ?raw), por isso pode ser HTML gerado.
 */
import hljs from "highlight.js/lib/core";
import bash from "highlight.js/lib/languages/bash";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import python from "highlight.js/lib/languages/python";
import { Marked } from "marked";
import { useMemo, type MouseEvent } from "react";
import { Link, useParams } from "react-router";

import login from "../../../../docs/developers/entrar-com-loengo.md?raw";
import publish from "../../../../docs/developers/publicar-um-jogo.md?raw";
import { useSeo } from "../seo";

const PAGES = {
  publicar: { title: "Publicar um jogo", source: publish },
  login: { title: "Entrar com Loengo", source: login },
} as const;
type PageKey = keyof typeof PAGES;

// Links entre guias (ficheiros .md no repositório) passam a rotas desta página.
const LINKS: Record<string, PageKey> = { "publicar-um-jogo.md": "publicar", "entrar-com-loengo.md": "login" };

hljs.registerLanguage("bash", bash);
hljs.registerLanguage("javascript", javascript);
hljs.registerLanguage("json", json);
hljs.registerLanguage("python", python);

const LANG_LABELS: Record<string, string> = { js: "JavaScript", javascript: "JavaScript", bash: "Terminal", json: "JSON", python: "Python" };

function escapeHtml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Blocos de código: cores (highlight.js), nome da linguagem e botão "Copiar".
const markdown = new Marked({
  gfm: true,
  renderer: {
    code({ text, lang }) {
      const language = (lang ?? "").trim().split(/\s+/)[0] ?? "";
      const known = language !== "" && hljs.getLanguage(language) !== undefined;
      const body = known ? hljs.highlight(text, { language }).value : escapeHtml(text);
      const label = LANG_LABELS[language] ?? (language || "Código");
      return (
        `<figure class="docs-code"><figcaption><span>${escapeHtml(label)}</span>` +
        `<button type="button" class="docs-copy">Copiar</button></figcaption>` +
        `<pre><code class="hljs">${body}</code></pre></figure>`
      );
    },
  },
});

function render(source: string): string {
  const linked = source.replace(/\]\(([a-z-]+\.md)\)/g, (match, file: string) => (LINKS[file] ? `](/dev/docs/${LINKS[file]})` : match));
  return markdown.parse(linked, { async: false });
}

/** "Copiar" nos blocos de código (delegação: o HTML vem do Markdown). */
function onCopy(event: MouseEvent<HTMLElement>) {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>(".docs-copy");
  const code = button?.closest(".docs-code")?.querySelector("code")?.textContent;
  if (!button || code == null) return;
  void navigator.clipboard.writeText(code).then(
    () => {
      button.textContent = "Copiado";
      setTimeout(() => (button.textContent = "Copiar"), 1500);
    },
    () => (button.textContent = "Não foi possível copiar"),
  );
}

export function DocsPage() {
  const { page = "publicar" } = useParams();
  const key: PageKey = page in PAGES ? (page as PageKey) : "publicar";
  useSeo({
    title: PAGES[key].title,
    description: `Guia para estúdios: ${PAGES[key].title.toLowerCase()} no Loengo, a plataforma de jogos feitos em Angola.`,
    path: `/dev/docs/${key}`,
  });
  const html = useMemo(() => render(PAGES[key].source), [key]);
  return (
    <div className="docs">
      <nav className="docs-nav" aria-label="Documentação">
        <Link to="/dev" className="baga-eyebrow">
          Portal de criadores
        </Link>
        {(Object.keys(PAGES) as PageKey[]).map((k) => (
          <Link key={k} to={`/dev/docs/${k}`} className={k === key ? "active" : undefined} aria-current={k === key ? "page" : undefined}>
            {PAGES[k].title}
          </Link>
        ))}
      </nav>
      <article className="docs-body" onClick={onCopy} dangerouslySetInnerHTML={{ __html: html }} />
    </div>
  );
}
