/**
 * Pesquisa de jogos com lista de resultados por baixo da caixa, enquanto se escreve.
 * Clicar (ou ↑/↓ + Enter) abre a página do jogo; Enter sem escolha (ou "Ver todos") aplica a
 * pesquisa à grelha do catálogo. Esc fecha a lista.
 */
import { useEffect, useId, useRef, useState } from "react";

import type { ApiClient, Schemas } from "@loengo/api-client";

import { CoverArt } from "./Cover";
import { IconSearch } from "./icons";
import { AppLink } from "./runtime";

type GameSummary = Schemas["GameSummary"];

const DEBOUNCE_MS = 200;
const MAX_RESULTS = 6;

type Results = { query: string; items: GameSummary[]; total: number } | null;

export function GameSearch({
  client,
  value,
  onSubmit,
}: {
  client: ApiClient;
  /** Pesquisa aplicada à grelha (vem do URL / estado de navegação). */
  value: string;
  onSubmit: (q: string) => void;
}) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [results, setResults] = useState<Results>(null);
  const [applied, setApplied] = useState(value);
  const listRef = useRef<HTMLUListElement>(null);
  const listId = useId();
  const term = text.trim();

  // A pesquisa aplicada mudou por fora (ex.: "Ver todos os jogos"): a caixa acompanha.
  if (value !== applied) {
    setApplied(value);
    setText(value);
  }

  useEffect(() => {
    if (!term) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      client
        .GET("/v1/games", { params: { query: { q: term, limit: MAX_RESULTS } }, signal: controller.signal })
        .then(
          ({ data }) =>
            !controller.signal.aborted &&
            setResults({ query: term, items: data?.items ?? [], total: data?.total ?? 0 }),
          () => !controller.signal.aborted && setResults({ query: term, items: [], total: 0 }),
        );
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [client, term]);

  // Enquanto a pesquisa nova não chega, mostram-se os resultados anteriores (sem piscar).
  const searching = results?.query !== term;
  const items = results?.items ?? [];
  const showList = open && term.length > 0;

  function submit() {
    setOpen(false);
    onSubmit(term);
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!items.length) return;
      e.preventDefault();
      setOpen(true);
      const step = e.key === "ArrowDown" ? 1 : -1;
      // Percorre os resultados e volta à caixa (-1) nas pontas.
      setActive((i) => {
        const next = i + step;
        if (next >= items.length) return -1;
        if (next < -1) return items.length - 1;
        return next;
      });
    } else if (e.key === "Enter") {
      e.preventDefault();
      const link = active >= 0 ? listRef.current?.querySelectorAll("a")[active] : null;
      if (link) {
        setOpen(false);
        link.click();
      } else submit();
    } else if (e.key === "Escape") {
      if (showList) {
        e.preventDefault();
        setOpen(false);
      }
    }
  }

  return (
    <div
      className="baga-search"
      role="search"
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}
    >
      <IconSearch />
      <input
        type="search"
        placeholder="Pesquisar jogos…"
        aria-label="Pesquisar jogos"
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showList && active >= 0 && active < items.length ? `${listId}-${active}` : undefined}
        autoComplete="off"
        value={text}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          const next = e.target.value;
          setText(next);
          setActive(-1);
          setOpen(true);
          // Apagar a pesquisa (ou o × da caixa) volta logo ao catálogo completo.
          if (!next.trim() && value) onSubmit("");
        }}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <div className="baga-search-results">
          {searching && !items.length ? (
            <p className="baga-search-status">A procurar…</p>
          ) : items.length === 0 ? (
            <p className="baga-search-status">Nenhum jogo para “{term}”.</p>
          ) : (
            <>
              <ul id={listId} role="listbox" ref={listRef} aria-label="Resultados">
                {items.map((game, i) => (
                  <li
                    key={game.id}
                    id={`${listId}-${i}`}
                    role="option"
                    aria-selected={i === active}
                    className={i === active ? "active" : undefined}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => setOpen(false)}
                  >
                    <AppLink to={`/games/${game.slug}`} className="baga-search-item">
                      <span className="baga-search-cover">
                        <CoverArt slug={game.slug} title={game.title} coverUrl={game.cover_url} showTitle={false} />
                      </span>
                      <span className="baga-search-text">
                        <strong>{game.title}</strong>
                        <span>{game.studio.name}</span>
                      </span>
                    </AppLink>
                  </li>
                ))}
              </ul>
              <button type="button" className="baga-search-all" onClick={submit}>
                {results && results.total > items.length
                  ? `Ver todos os ${results.total} resultados`
                  : "Ver resultados no catálogo"}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
