import { useSearchParams } from "react-router";

import { HubPage, parseHubQuery, type HubQuery } from "@loengo/ui";

import { api } from "../api";

/** Jogos na web: o estado (pesquisa, filtro, modo) vive no URL. */
export function CatalogPage() {
  const [params, setParams] = useSearchParams();
  function onQuery(next: HubQuery) {
    const merged = new URLSearchParams();
    if (next.q) merged.set("q", next.q);
    if (next.platform) merged.set("platform", next.platform);
    if (next.mode === "desktop") merged.set("mode", "desktop");
    setParams(merged, { replace: true });
  }
  return <HubPage client={api} query={parseHubQuery(params)} onQuery={onQuery} />;
}
