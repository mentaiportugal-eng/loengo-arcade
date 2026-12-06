import { useSearchParams } from "react-router";

import { HubPage, parseHubQuery, type HubQuery } from "@loengo/ui";

import { api } from "../api";
import { SITE_NAME, SITE_URL, useSeo } from "../seo";

/** Jogos na web: o estado (pesquisa, filtro, modo) vive no URL. */
export function CatalogPage() {
  const [params, setParams] = useSearchParams();
  useSeo({
    path: "/",
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "WebSite",
        name: SITE_NAME,
        url: `${SITE_URL}/`,
        inLanguage: "pt-AO",
        potentialAction: {
          "@type": "SearchAction",
          target: `${SITE_URL}/?q={search_term_string}`,
          "query-input": "required name=search_term_string",
        },
      },
      {
        "@context": "https://schema.org",
        "@type": "Organization",
        name: SITE_NAME,
        url: `${SITE_URL}/`,
        logo: `${SITE_URL}/apple-touch-icon.png`,
      },
    ],
  });
  function onQuery(next: HubQuery) {
    const merged = new URLSearchParams();
    if (next.q) merged.set("q", next.q);
    if (next.platform) merged.set("platform", next.platform);
    if (next.mode === "desktop") merged.set("mode", "desktop");
    setParams(merged, { replace: true });
  }
  return <HubPage client={api} query={parseHubQuery(params)} onQuery={onQuery} />;
}
