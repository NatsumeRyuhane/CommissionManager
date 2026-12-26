import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ExternalLink,
  ImageOff,
  Image as ImageIcon,
  Link2,
  Loader2,
  Palette,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  SearchX,
  Shuffle,
  Users,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { CommissionListItem, CommissionStatus, ListParams, Rating, SiteSettings } from "../api/types";
import { FaGallery } from "../components/FaGallery";
import { GalleryContextMenu, type MenuAction, type MenuPosition } from "../components/GalleryContextMenu";
import { GalleryFilterMenu, NONE_SENTINEL } from "../components/GalleryFilterMenu";
import { TopBar } from "../components/TopBar";
import { useAuth } from "../hooks/useAuth";
import { useSources } from "../hooks/useSources";

const PAGE_SIZE = 24;
type Sort = NonNullable<ListParams["sort"]>;
type Page = { query: ListParams; offset: number };

// Keep the shuffle when returning from a detail page, but start fresh on reload.
const newSeed = () => crypto.getRandomValues(new Uint32Array(1))[0];
let gallerySeed = newSeed();

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const RATING_ORDER: Rating[] = ["general", "mature", "adult"];
const STATUS_ORDER: CommissionStatus[] = ["ongoing", "completed"];
const FILTERS_KEY = "cmgr:gallery-filters";

/** Keep explicit picks from older builds. An empty legacy list meant the
 * toolbar supplied the filter, whereas an empty selection now hides all work. */
function readRatings(p: Record<string, unknown>): Rating[] {
  if (Array.isArray(p.selectedRatings) && p.selectedRatings.length === 0) return [];
  const selected = onlyStrings(p.selectedRatings ?? p.ratings);
  const valid = RATING_ORDER.filter((r) => selected.includes(r));
  return valid.length ? valid : ["general"];
}

interface StoredFilters {
  q: string;
  cats: string[];
  tags: string[];
  chars: string[];
  artists: string[];
  sources: string[];
  selectedRatings: string[];
  statuses: string[];
  sortBy: Sort;
  order: "asc" | "desc";
}

const onlyStrings = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];

function readStoredFilters(): Partial<StoredFilters> {
  try {
    const raw = window.localStorage.getItem(FILTERS_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return {};
    // Corrupt or hand-edited storage can carry wrong types; validate every
    // field so the returned shape actually honors StoredFilters (array fields
    // go through onlyStrings; scalars are coerced to a valid value or dropped).
    const p = parsed as Record<string, unknown>;
    return {
      q: typeof p.q === "string" ? p.q : undefined,
      cats: onlyStrings(p.cats),
      tags: onlyStrings(p.tags),
      chars: onlyStrings(p.chars),
      artists: onlyStrings(p.artists),
      sources: onlyStrings(p.sources),
      selectedRatings: readRatings(p),
      statuses: onlyStrings(p.statuses),
      // Older builds persisted "date" even when nobody touched the sort control.
      sortBy: p.sortBy === "date" || p.sortBy === "title" || p.sortBy === "random" || p.sortBy === "popular"
        ? p.sortBy
        : p.sort === "title" ? "title" : "random",
      order: p.order === "asc" || p.order === "desc" ? p.order : undefined,
    };
  } catch {
    /* storage unavailable or corrupt */
  }
  return {};
}

function filterGroup(options: string[], selected: string[], set: (values: string[]) => void) {
  return {
    options,
    selected,
    toggle(value: string) {
      set(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
    },
  };
}

export function GalleryPage() {
  const { canWrite } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<CommissionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [nextPage, setNextPage] = useState<Page | null>(null);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // observed to auto-load the next page before the real bottom comes into view
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  const stored = useMemo(readStoredFilters, []);
  const [q, setQ] = useState(() => stored.q ?? "");
  const [cats, setCats] = useState<string[]>(() => onlyStrings(stored.cats));
  const [tags, setTags] = useState<string[]>(() => onlyStrings(stored.tags));
  const [chars, setChars] = useState<string[]>(() => onlyStrings(stored.chars));
  const [artists, setArtists] = useState<string[]>(() => onlyStrings(stored.artists));
  const allSources = useSources();
  const [sourcePicks, setSourcePicks] = useState<string[]>(() => onlyStrings(stored.sources));
  // Never apply a saved private filter after sign-out or after its last use is removed.
  const sources = useMemo(
    () => sourcePicks.length
      ? sourcePicks.filter((s) => s === NONE_SENTINEL || allSources?.includes(s))
      : sourcePicks,
    [sourcePicks, allSources],
  );
  const [ratings, setRatings] = useState<string[]>(() => stored.selectedRatings ?? ["general"]);
  const [statuses, setStatuses] = useState<string[]>(() => onlyStrings(stored.statuses));
  const [sort, setSort] = useState<Sort>(stored.sortBy ?? "random");
  const [seed, setSeed] = useState(gallerySeed);
  const [order, setOrder] = useState<"asc" | "desc">(() =>
    stored.order === "asc" ? "asc" : "desc",
  );
  const [site, setSite] = useState<SiteSettings | null>(null);
  const [filterOpen, setFilterOpen] = useState(false);
  const [menu, setMenu] = useState<(MenuPosition & { itemId?: number }) | null>(null);
  const closeMenu = useCallback(() => setMenu(null), []);
  const [copied, setCopied] = useState(false);
  const [allCats, setAllCats] = useState<string[]>([]);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [allChars, setAllChars] = useState<string[]>([]);
  const [allArtists, setAllArtists] = useState<string[]>([]);

  function nextOrder(mode: Sort) {
    if (mode === sort) return order === "desc" ? "asc" : "desc";
    return mode === "title" ? "asc" : "desc";
  }

  function selectSort(next: Sort) {
    if (next === "random") {
      gallerySeed = newSeed();
      setSeed(gallerySeed);
    } else {
      setOrder(nextOrder(next));
    }
    setSort(next);
  }

  // Share one site settings request between the title and the filter menu.
  useEffect(() => {
    api.getSiteSettings().then(setSite).catch(() => undefined);
    api
      .labels()
      .then((ls) => {
        setAllCats(ls.filter((l) => l.type === "category").map((l) => l.name).sort());
        setAllTags(ls.filter((l) => l.type === "tag").map((l) => l.name).sort());
      })
      .catch(() => undefined);
    api
      .characters()
      .then((rows) => setAllChars(rows.map((row) => row.name).sort()))
      .catch(() => undefined);
    api
      .artists()
      .then((rows) => setAllArtists(rows.map((row) => row.name).sort()))
      .catch(() => undefined);
  }, []);

  // persist the active filter set so it survives reloads and revisits
  useEffect(() => {
    try {
      const payload: StoredFilters = {
        q,
        cats,
        tags,
        chars,
        artists,
        sources: allSources ? sources : sourcePicks,
        selectedRatings: ratings,
        statuses,
        sortBy: sort,
        order,
      };
      window.localStorage.setItem(FILTERS_KEY, JSON.stringify(payload));
    } catch {
      /* storage unavailable */
    }
  }, [q, cats, tags, chars, artists, sources, allSources, sourcePicks, ratings, statuses, sort, order]);

  const query = useMemo<ListParams>(() => {
    return {
      q: q || undefined,
      categories: cats,
      tags,
      characters: chars,
      artists,
      sources,
      status: statuses,
      rating: ratings,
      sort,
      ...(sort === "random" ? { seed } : { order }),
      limit: PAGE_SIZE,
    };
  // A change of viewer also invalidates the current page and its offset.
  }, [q, cats, tags, chars, artists, sources, ratings, statuses, sort, seed, order, canWrite]);

  // An offset belongs to exactly one query. Reset synchronously when the
  // filters or shuffle change, even if a previous page is still in flight.
  const offset = page?.query === query ? page.offset : 0;
  useEffect(() => {
    let cancelled = false;
    setError(null);
    // The API treats an omitted rating as unrestricted. Selecting nothing
    // must never reveal ratings the viewer has switched off.
    if (!query.rating?.length) {
      setItems([]);
      setTotal(0);
      setNextPage(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    api
      .listCommissionsPaged({ ...query, offset })
      .then((res) => {
        if (cancelled) return;
        setItems((previous) => {
          if (!offset) return res.items;
          // A new upload may have shifted a previously seen item onto this page.
          const seen = new Set(previous.map((item) => item.id));
          return [...previous, ...res.items.filter((item) => !seen.has(item.id))];
        });
        const end = offset + res.items.length;
        setNextPage(res.items.length && end < res.total ? { query, offset: end } : null);
        setTotal(res.total);
      })
      .catch((e) => !cancelled && setError(String(e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [query, offset]);

  const hasMore = nextPage?.query === query;
  const refreshing = loading && offset === 0 && items.length > 0;

  // Auto-load the next page as the sentinel nears the viewport. We only attach
  // the observer while idle (no in-flight request or error) and more pages
  // remain; the 800px rootMargin starts the fetch before the user hits the
  // bottom. When the fetch finishes the effect re-runs, and if the sentinel is
  // still in view it simply loads again — chaining pages while the user lingers
  // at the bottom. Skipping on `error` stops a failed fetch from hammering the
  // API in a tight retry loop (items/total are unchanged, so hasMore stays true).
  useEffect(() => {
    if (loading || error || !nextPage || nextPage.query !== query) return;
    const el = sentinelRef.current;
    if (!el) return;
    let active = true;
    const io = new IntersectionObserver(
      (entries) => {
        if (active && entries[0]?.isIntersecting) setPage(nextPage);
      },
      { rootMargin: "800px 0px" },
    );
    io.observe(el);
    return () => {
      active = false;
      io.disconnect();
    };
  }, [loading, error, nextPage, query]);

  const activeCount =
    cats.length +
    tags.length +
    chars.length +
    artists.length +
    sources.length +
    (ratings.length === 1 && ratings[0] === "general" ? 0 : ratings.length) +
    statuses.length +
    (q ? 1 : 0);

  function resetFilters() {
    setQ("");
    setCats([]);
    setTags([]);
    setChars([]);
    setArtists([]);
    setSourcePicks([]);
    setRatings(["general"]);
    setStatuses([]);
  }

  const ratingFilter = filterGroup(RATING_ORDER, ratings, setRatings);

  useEffect(closeMenu, [closeMenu, query]);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1800);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copyLink(id: number) {
    const url = new URL(`/commissions/${id}`, window.location.origin).href;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      // Clipboard access may be blocked or unavailable on a local HTTP server.
      window.prompt("Copy commission link", url);
    }
  }

  function openMenu(event: MouseEvent<HTMLElement> | KeyboardEvent<HTMLElement>, item?: CommissionListItem) {
    const trigger = event.currentTarget;
    if ("clientX" in event) {
      // Leave Shift-right-click and touch long presses to the browser.
      const native = event.nativeEvent;
      if (event.shiftKey || ("pointerType" in native && native.pointerType === "touch")) return;
      setMenu({ trigger, itemId: item?.id, x: event.clientX, y: event.clientY });
    } else {
      const rect = trigger.getBoundingClientRect();
      setMenu({ trigger, itemId: item?.id, x: rect.left + 12, y: Math.max(0, rect.top) + 12 });
    }
    event.preventDefault();
  }

  function renderMenu() {
    if (!menu) return null;
    // A pending refresh can replace the tile while the menu is open.
    const item = items.find((it) => it.id === menu.itemId);
    if (menu.itemId !== undefined && !item) return null;
    const actions: MenuAction[] = [];
    const filters: MenuAction[] = [];
    if (item) {
      const path = `/commissions/${item.id}`;
      actions.push(
        canWrite
          ? { label: "Edit in this tab", icon: Pencil, select: () => navigate(`${path}/edit`) }
          : { label: "Open in this tab", icon: ImageIcon, select: () => navigate(path) },
        { label: "Open in new tab", icon: ExternalLink, select: () => window.open(path, "_blank", "noopener") },
        { label: "Copy link", icon: Link2, select: () => void copyLink(item.id) },
      );
      for (const name of item.artists) {
        filters.push({ label: `Filter by artist · ${name}`, icon: Palette, select: () => setArtists([name]) });
      }
      for (const name of item.characters) {
        filters.push({ label: `Filter by character · ${name}`, icon: Users, select: () => setChars([name]) });
      }
    } else {
      if (canWrite && !creating) {
        actions.push({ label: "New commission", icon: Plus, select: () => void createNew() });
      }
      actions.push(
        { label: "Search & filter", icon: Search, select: () => setFilterOpen(true) },
        { label: "Shuffle", icon: Shuffle, select: () => selectSort("random") },
      );
      if (activeCount || !ratings.length) {
        actions.push({ label: "Reset filters", icon: RotateCcw, select: resetFilters });
      }
    }
    return (
      <GalleryContextMenu
        position={menu}
        title={item ? item.title || `Commission #${item.id}` : "Gallery"}
        actions={actions}
        filters={filters}
        onClose={closeMenu}
      />
    );
  }

  // creates immediately from the site's stage template and lands on the edit page
  async function createNew() {
    setCreating(true);
    try {
      const created = await api.createCommission({});
      navigate(`/commissions/${created.id}/edit`);
    } catch (e) {
      setError(String(e));
      setCreating(false);
    }
  }

  return (
    <div
      className="app"
      onContextMenu={(event) => {
        if (
          event.target === event.currentTarget ||
          (event.target instanceof Element && event.target.matches(".fa-grid, .fa-col, .empty-state"))
        ) {
          openMenu(event);
        }
      }}
    >
      {/* tools in order of use: rating filters, sort, search & filter; the
          rarely used Characters link comes last and collapses to its icon
          first when the bar is cramped */}
      <TopBar
        siteTitle={site?.site_title ?? "Commissions"}
        meta={<span className="mono-sm muted">{total} works</span>}
      >
        <div
          className="gallery-segments"
          role="group"
          aria-label="Filter by rating"
          title="Select one or more ratings"
        >
          {RATING_ORDER.map((r) => (
            <button
              key={r}
              type="button"
              className={ratings.includes(r) ? `active ${r}` : ""}
              aria-pressed={ratings.includes(r)}
              onClick={() => ratingFilter.toggle(r)}
            >
              {capitalize(r)}
            </button>
          ))}
        </div>
        <div className="gallery-segments gallery-sort" role="group" aria-label="Sort commissions">
          {(["random", "popular", "date", "title"] as const).map((mode) => {
            const active = sort === mode;
            const label = mode === "random"
              ? active ? "Shuffle again" : "Random order"
              : mode === "popular"
              ? nextOrder(mode) === "desc" ? "Popular first" : "Fewest likes first"
              : `Sort by ${mode} ${nextOrder(mode) === "asc" ? "ascending" : "descending"}`;
            return (
              <button
                key={mode}
                type="button"
                className={active ? "active" : ""}
                aria-pressed={active}
                title={label}
                onClick={() => selectSort(mode)}
              >
                {capitalize(mode)}
                {active && mode === "random" && <Shuffle size={13} aria-hidden="true" />}
                {active && mode !== "random" && (
                  order === "asc"
                    ? <ArrowUp size={13} aria-label="Ascending" />
                    : <ArrowDown size={13} aria-label="Descending" />
                )}
              </button>
            );
          })}
        </div>
        <div style={{ position: "relative" }}>
          <button
            className="btn sm gallery-search"
            aria-label="Search and filter"
            onClick={() => setFilterOpen((v) => !v)}
            aria-expanded={filterOpen}
          >
            <Search />
            <span>Search &amp; filter</span>
            {activeCount > 0 && (
              <span className="filter-count" aria-label={`${activeCount} active filters`}>
                {activeCount}
              </span>
            )}
            <ChevronDown className="disclosure-chevron" />
          </button>
          {filterOpen && <div className="popover-scrim" onClick={() => setFilterOpen(false)} />}
          {filterOpen && (
            <GalleryFilterMenu
              order={site?.filter_order}
              search={q}
              onSearch={setQ}
              total={total}
              onReset={resetFilters}
              groups={{
                rating: ratingFilter,
                status: filterGroup(STATUS_ORDER, statuses, setStatuses),
                sources: canWrite || allSources?.length || sources.length
                  ? filterGroup(allSources ?? [], sources, setSourcePicks)
                  : null,
                categories: filterGroup(allCats, cats, setCats),
                characters: filterGroup(allChars, chars, setChars),
                tags: filterGroup(allTags, tags, setTags),
                artists: filterGroup(allArtists, artists, setArtists),
              }}
            />
          )}
        </div>
        {canWrite && (
          <button
            className="btn sm primary"
            disabled={creating}
            onClick={() => void createNew()}
          >
            {creating ? <Loader2 className="spin" /> : <Plus />}
            New
          </button>
        )}
        <Link to="/characters" className="btn sm" aria-label="Characters">
          <Users />
          <span className="btn-label">Characters</span>
        </Link>
      </TopBar>

      {/* First load (or a filter change that emptied the grid): fill a screen
          with placeholders instead of a bare spinner. */}
      {loading && items.length === 0 && !error && (
        <FaGallery items={[]} columns={4} skeletonCount={PAGE_SIZE} />
      )}
      {error && <div style={{ padding: 24 }} className="error-text">{error}</div>}
      {!loading && !error && items.length === 0 && (
        <div className="empty-state">
          {!ratings.length ? (
            <>
              <SearchX />
              <p>Select a rating to see commissions.</p>
              <button className="btn sm" onClick={() => setRatings(["general"])}>
                Show General
              </button>
            </>
          ) : activeCount > 0 ? (
            <>
              <SearchX />
              <p>Nothing matches these filters.</p>
              <button className="btn sm" onClick={resetFilters}>
                Reset filters
              </button>
            </>
          ) : (
            <>
              <ImageOff />
              <p>
                No commissions yet.
                {canWrite && " Click “+ New” to add one."}
              </p>
            </>
          )}
        </div>
      )}
      {items.length > 0 && (
        <FaGallery
          items={items}
          onItemMenu={openMenu}
          onLikeChange={(id, count) => setItems((current) =>
            current.map((item) => item.id === id ? { ...item, like_count: count } : item)
          )}
          columns={4}
          // while a "load more" is in flight, tail the grid with placeholders for
          // the page being fetched (clamped to however many actually remain)
          skeletonCount={
            loading && hasMore && !refreshing ? Math.min(PAGE_SIZE, total - offset) : 0
          }
          refreshing={refreshing}
        />
      )}
      {/* drives auto-load; sized to nothing, positioned at the list's end */}
      {hasMore && <div ref={sentinelRef} className="fa-sentinel" aria-hidden="true" />}
      {renderMenu()}
      {copied && <div className="gallery-copy-notice" role="status">Link copied</div>}
    </div>
  );
}
