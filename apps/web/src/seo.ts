/**
 * SEO por página: título, descrição, URL canónico, Open Graph, robots e dados estruturados.
 *
 * A app é uma SPA: o index.html traz os valores do site (para quem não corre JavaScript) e
 * cada página atualiza essas mesmas etiquetas aqui, sem as duplicar. Os robôs das redes
 * sociais não correm JavaScript: para eles, /games/{slug} vem da API (ver apps/web/vercel.json).
 */
import { useEffect } from "react";

export const SITE_NAME = "Loengo";
export const DEFAULT_DESCRIPTION = "Jogos feitos em Angola, num só lugar. No browser, no PC e no telemóvel.";
/** Origem pública (canónica). Sem VITE_SITE_URL, a origem atual. */
export const SITE_URL = (import.meta.env.VITE_SITE_URL || window.location.origin).replace(/\/+$/, "");
const DEFAULT_IMAGE = `${SITE_URL}/og-banner.jpg`;
const DEFAULT_IMAGE_ALT = "Logótipo Loengo e capas de jogos com desenhos sona";
const MAX_DESCRIPTION = 160;

export interface SeoOptions {
  /** Título da página (o nome do site é acrescentado). Sem título: o do site. */
  title?: string;
  description?: string;
  /** Caminho canónico (ex.: "/games/kianda"). Sem caminho: sem link canónico. */
  path?: string;
  /** Imagem de pré-visualização (absoluta, http/https). Sem imagem: o banner do site. */
  image?: string | null;
  /** Páginas privadas, de conta ou sem conteúdo: fora dos motores de pesquisa. */
  noindex?: boolean;
  /** Dados estruturados schema.org (JSON-LD). */
  jsonLd?: object | object[];
}

function clip(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length <= MAX_DESCRIPTION ? clean : `${clean.slice(0, MAX_DESCRIPTION - 1).trimEnd()}…`;
}

function setMeta(attr: "name" | "property", key: string, value: string | null) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (value === null) {
    el?.remove();
    return;
  }
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.append(el);
  }
  el.content = value;
}

function setCanonical(href: string | null) {
  let el = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (href === null) {
    el?.remove();
    return;
  }
  if (!el) {
    el = document.createElement("link");
    el.rel = "canonical";
    document.head.append(el);
  }
  el.href = href;
}

function setJsonLd(json: string | null) {
  let el = document.getElementById("seo-jsonld");
  if (json === null) {
    el?.remove();
    return;
  }
  if (!el) {
    el = document.createElement("script");
    el.id = "seo-jsonld";
    el.setAttribute("type", "application/ld+json"); // dados, não código: a CSP não se aplica
    document.head.append(el);
  }
  el.textContent = json; // textContent: o JSON nunca é interpretado como HTML
}

function safeImage(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}

export function useSeo({ title, description, path, image, noindex = false, jsonLd }: SeoOptions) {
  const json = jsonLd ? JSON.stringify(jsonLd) : null;
  useEffect(() => {
    const fullTitle = title ? `${title} — ${SITE_NAME}` : `${SITE_NAME} — Plataforma de jogos`;
    const desc = clip(description || DEFAULT_DESCRIPTION);
    const url = path !== undefined && !noindex ? `${SITE_URL}${path}` : null;
    document.title = fullTitle;
    setMeta("name", "description", desc);
    setMeta("name", "robots", noindex ? "noindex, nofollow" : null);
    setMeta("property", "og:title", fullTitle);
    setMeta("property", "og:description", desc);
    setMeta("property", "og:url", url);
    const custom = safeImage(image);
    setMeta("property", "og:image", custom ?? DEFAULT_IMAGE);
    setMeta("property", "og:image:secure_url", custom ?? DEFAULT_IMAGE);
    setMeta("property", "og:image:type", custom ? null : "image/jpeg");
    // As dimensões e o texto alternativo do index.html são os do banner do site.
    setMeta("property", "og:image:width", custom ? null : "1200");
    setMeta("property", "og:image:height", custom ? null : "630");
    setMeta("property", "og:image:alt", custom ? (title ?? SITE_NAME) : DEFAULT_IMAGE_ALT);
    setCanonical(url);
    setJsonLd(noindex ? null : json);
  }, [title, description, path, image, noindex, json]);
}

/** Para rotas sem conteúdo público (conta, jogo em curso, portal de criadores, admin). */
export function usePrivatePage(title: string) {
  useSeo({ title, noindex: true });
}
