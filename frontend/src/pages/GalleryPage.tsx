import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ImageOff,
  Loader2,
  Plus,
  Search,
  SearchX,
  Users,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { CommissionListItem, CommissionStatus, Rating } from "../api/types";
import { Chip } from "../components/Chip";
import { FaGallery } from "../components/FaGallery";
import { TopBar } from "../components/TopBar";
import { useAuth } from "../hooks/useAuth";

const PAGE_SIZE = 24;

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const RATING_ORDER: Rating[] = ["general", "mature", "adult"];
const STATUS_ORDER: CommissionStatus[] = ["ongoing", "completed"];
const MAX_RATING_KEY = "cmgr:max-rating";
const FILTERS_KEY = "cmgr:gallery-filters";

/** Sentinel the API recognizes in a list filter to mean "nothing set" for that
 * field. Mirrors NONE_SENTINEL in the backend crud layer. */
const NONE_SENTINEL = "__none__";

/** The site starts SFW: only the stored gate can raise it past General. */
function readMaxRating(): Rating {
  try {
    const raw = window.localStorage.getItem(MAX_RATING_KEY);
    if (raw === "mature" || raw === "adult") return raw;
  } catch {
    /* storage unavailable */
  }
  return "general";
}

/** Filter selections persisted across sessions so reopening the gallery keeps
 * whatever the user last narrowed to. The rating gate has its own key
 * (MAX_RATING_KEY) and is intentionally excluded. */
interface StoredFilters {
  q: string;
  cats: string[];
  tags: string[];
  chars: string[];
  artists: string[];
  ratings: string[];
  statuses: string[];
  sort: "date" | "title";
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
      ratings: onlyStrings(p.ratings),
      statuses: onlyStrings(p.statuses),
      sort: p.sort === "title" || p.sort === "date" ? p.sort : undefined,
      order: p.order === "asc" || p.order === "desc" ? p.order : undefined,
    };
  } catch {
    /* storage unavailable or corrupt */
  }
  return {};
}

function FilterChips({
  label,
  kind,
  options,
  selected,
  onToggle,
}: {
  label: string;
  kind: "cat" | "tag" | "char" | "artist";
  options: string[];
  selected: string[];
  onToggle: (value: string) => void;
}) {
  const noneSelected = selected.includes(NONE_SENTINEL);
  return (
    <>
      <div className="label">{label}</div>
      <div className="row wrap gap-4" style={{ marginBottom: 12 }}>
        {/* special filter: match commissions with nothing set for this field */}
        <button
          type="button"
          className="chip-button"
          aria-pressed={noneSelected}
          onClick={() => onToggle(NONE_SENTINEL)}
          title={`Show commissions with no ${label.toLowerCase()}`}
        >
          <Chip kind={kind} ghost={!noneSelected}>
            {noneSelected ? "✓ " : ""}
            (none)
          </Chip>
        </button>
        {options.map((value) => (
          <button
            key={value}
            type="button"
            className="chip-button"
            aria-pressed={selected.includes(value)}
            onClick={() => onToggle(value)}
          >
            <Chip kind={kind} ghost={!selected.includes(value)}>
              {selected.includes(value) ? "✓ " : ""}
              {value}
            </Chip>
          </button>
        ))}
      </div>
    </>
  );
}

/**
 * Render the gallery page with search, category and rating filters, sorting controls, and paginated commission results.
 *
 * The component loads available category labels, fetches a paged list of commissions based on the current
 * query/filters/sort/limit, and displays loading, error, empty-state, or a gallery with "Load more" pagination.
 * If the current user can write, a "+ New" link is shown.
 *
 * @returns The gallery page element that contains filter/search UI, sort controls, commission gallery, and pagination controls.
 */
export function GalleryPage() {
  const { canWrite } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<CommissionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // observed to auto-load the next page before the real bottom comes into view
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  // Hydrate filters from the previous session once on mount; the rating gate is
  // read separately so persisted rating picks can be pruned against it below.
  const stored = useMemo(readStoredFilters, []);
  const [q, setQ] = useState(() => stored.q ?? "");
  const [cats, setCats] = useState<string[]>(() => onlyStrings(stored.cats));
  const [tags, setTags] = useState<string[]>(() => onlyStrings(stored.tags));
  const [chars, setChars] = useState<string[]>(() => onlyStrings(stored.chars));
  const [artists, setArtists] = useState<string[]>(() => onlyStrings(stored.artists));
  const [ratings, setRatings] = useState<string[]>(() => {
    // a stored pick above the current gate is dropped — the gate is the ceiling
    const allowed = RATING_ORDER.slice(0, RATING_ORDER.indexOf(readMaxRating()) + 1);
    return onlyStrings(stored.ratings).filter((r) => allowed.includes(r as Rating));
  });
  const [statuses, setStatuses] = useState<string[]>(() => onlyStrings(stored.statuses));
  const [maxRating, setMaxRating] = useState<Rating>(readMaxRating);
  const [sort, setSort] = useState<"date" | "title">(() =>
    stored.sort === "title" ? "title" : "date",
  );
  const [order, setOrder] = useState<"asc" | "desc">(() =>
    stored.order === "asc" ? "asc" : "desc",
  );
  const [filterOpen, setFilterOpen] = useState(false);
  const [allCats, setAllCats] = useState<string[]>([]);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [allChars, setAllChars] = useState<string[]>([]);
  const [allArtists, setAllArtists] = useState<string[]>([]);

  // ratings the content gate lets through, in cumulative order
  const allowedRatings = RATING_ORDER.slice(0, RATING_ORDER.indexOf(maxRating) + 1);

  function setGate(next: Rating) {
    setMaxRating(next);
    try {
      window.localStorage.setItem(MAX_RATING_KEY, next);
    } catch {
      /* storage unavailable */
    }
    // explicit rating filters above the lowered gate are pruned
    const kept = RATING_ORDER.slice(0, RATING_ORDER.indexOf(next) + 1);
    setRatings((current) => current.filter((r) => kept.includes(r as Rating)));
  }

  // filter options come from the taxonomy, not the current page
  useEffect(() => {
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

  // reset to the first page whenever the query changes
  useEffect(() => {
    setLimit(PAGE_SIZE);
  }, [q, cats, tags, chars, artists, ratings, statuses, maxRating, sort, order]);

  // persist the active filter set so it survives reloads and revisits
  useEffect(() => {
    try {
      const payload: StoredFilters = {
        q,
        cats,
        tags,
        chars,
        artists,
        ratings,
        statuses,
        sort,
        order,
      };
      window.localStorage.setItem(FILTERS_KEY, JSON.stringify(payload));
    } catch {
      /* storage unavailable */
    }
  }, [q, cats, tags, chars, artists, ratings, statuses, sort, order]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    // clear any prior failure so a recovered fetch doesn't keep showing a stale
    // error (and so the auto-load guard below can re-arm on success)
    setError(null);
    api
      .listCommissionsPaged({
        q: q || undefined,
        categories: cats,
        tags,
        characters: chars,
        artists,
        status: statuses,
        // explicit picks are already gate-pruned; otherwise the gate itself
        // filters (an all-open gate needs no param)
        rating: ratings.length
          ? ratings
          : allowedRatings.length === RATING_ORDER.length
            ? []
            : allowedRatings,
        sort,
        order,
        limit,
        offset: 0,
      })
      .then((res) => {
        if (cancelled) return;
        setItems(res.items);
        setTotal(res.total);
      })
      .catch((e) => !cancelled && setError(String(e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // allowedRatings is derived from maxRating
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, cats, tags, chars, artists, ratings, statuses, maxRating, sort, order, limit]);

  const hasMore = items.length < total;
  // A query change resets `limit` to one page, so loading at that limit with
  // items already on screen means they're about to be replaced, not extended.
  const refreshing = loading && limit === PAGE_SIZE && items.length > 0;

  // Auto-load the next page as the sentinel nears the viewport. We only attach
  // the observer while idle (no in-flight request or error) and more pages
  // remain; the 800px rootMargin starts the fetch before the user hits the
  // bottom. When the fetch finishes the effect re-runs, and if the sentinel is
  // still in view it simply loads again — chaining pages while the user lingers
  // at the bottom. Skipping on `error` stops a failed fetch from hammering the
  // API in a tight retry loop (items/total are unchanged, so hasMore stays true).
  useEffect(() => {
    if (loading || error || !hasMore) return;
    const el = sentinelRef.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) setLimit((l) => l + PAGE_SIZE);
      },
      { rootMargin: "800px 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [loading, error, hasMore]);

  const activeCount =
    cats.length +
    tags.length +
    chars.length +
    artists.length +
    ratings.length +
    statuses.length +
    (q ? 1 : 0);

  function resetFilters() {
    setQ("");
    setCats([]);
    setTags([]);
    setChars([]);
    setArtists([]);
    setRatings([]);
    setStatuses([]);
  }

  function toggle(list: string[], set: (v: string[]) => void, value: string) {
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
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
    <div className="app">
      {/* tools in order of use: rating gate, sort, search & filter; the
          rarely used Characters link comes last and collapses to its icon
          first when the bar is cramped */}
      <TopBar meta={<span className="mono-sm muted">{total} works</span>}>
        <div
          className="rating-gate"
          role="group"
          aria-label="Maximum content rating"
          title="Show content rated up to the selected level"
        >
          {RATING_ORDER.map((r) => (
            <button
              key={r}
              type="button"
              className={maxRating === r ? `active ${r}` : ""}
              aria-pressed={maxRating === r}
              onClick={() => setGate(r)}
            >
              {capitalize(r)}
            </button>
          ))}
        </div>
        <button
          className="btn sm"
          onClick={() => {
            if (sort === "date") setOrder(order === "desc" ? "asc" : "desc");
            else setSort("date");
          }}
        >
          Sort: {sort}
          {order === "desc" ? <ArrowDown /> : <ArrowUp />}
        </button>
        <div style={{ position: "relative" }}>
          <button
            className="btn sm"
            onClick={() => setFilterOpen((v) => !v)}
            aria-expanded={filterOpen}
          >
            <Search />
            Search &amp; filter
            {activeCount > 0 && (
              <span className="filter-count" aria-label={`${activeCount} active filters`}>
                {activeCount}
              </span>
            )}
            <ChevronDown className="disclosure-chevron" />
          </button>
          {filterOpen && <div className="popover-scrim" onClick={() => setFilterOpen(false)} />}
          {filterOpen && (
            <div className="popover">
              <div className="row gap-8" style={{ marginBottom: 12 }}>
                <input
                  className="field"
                  placeholder="Search title, description…"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  autoFocus
                />
              </div>
              <FilterChips
                label="Categories"
                kind="cat"
                options={allCats}
                selected={cats}
                onToggle={(value) => toggle(cats, setCats, value)}
              />
              <FilterChips
                label="Tags"
                kind="tag"
                options={allTags}
                selected={tags}
                onToggle={(value) => toggle(tags, setTags, value)}
              />
              <FilterChips
                label="Characters"
                kind="char"
                options={allChars}
                selected={chars}
                onToggle={(value) => toggle(chars, setChars, value)}
              />
              <FilterChips
                label="Artists"
                kind="artist"
                options={allArtists}
                selected={artists}
                onToggle={(value) => toggle(artists, setArtists, value)}
              />
              <div className="label">Rating</div>
              <div className="row wrap gap-4" style={{ marginBottom: 12 }}>
                {RATING_ORDER.map((r) => {
                  const gated = !allowedRatings.includes(r);
                  return (
                    <button
                      key={r}
                      type="button"
                      className="chip-button"
                      disabled={gated}
                      aria-pressed={ratings.includes(r)}
                      onClick={() => toggle(ratings, setRatings, r)}
                      title={gated ? "Raise the content gate to include this rating" : undefined}
                    >
                      <Chip kind="rating" ghost={!ratings.includes(r)}>
                        {ratings.includes(r) ? "✓ " : ""}
                        {capitalize(r)}
                      </Chip>
                    </button>
                  );
                })}
              </div>
              <div className="label">Status</div>
              <div className="row wrap gap-4" style={{ marginBottom: 12 }}>
                {STATUS_ORDER.map((s) => (
                  <button
                    key={s}
                    type="button"
                    className="chip-button"
                    aria-pressed={statuses.includes(s)}
                    onClick={() => toggle(statuses, setStatuses, s)}
                  >
                    <Chip kind="status" ghost={!statuses.includes(s)}>
                      {statuses.includes(s) ? "✓ " : ""}
                      {capitalize(s)}
                    </Chip>
                  </button>
                ))}
              </div>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <button className="btn sm ghost" onClick={resetFilters}>
                  Reset all
                </button>
                <span className="mono-sm">{total} results</span>
              </div>
            </div>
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
          {activeCount > 0 ? (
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
          columns={4}
          // while a "load more" is in flight, tail the grid with placeholders for
          // the page being fetched (clamped to however many actually remain)
          skeletonCount={
            loading && hasMore && !refreshing ? Math.min(PAGE_SIZE, total - items.length) : 0
          }
          refreshing={refreshing}
        />
      )}
      {/* drives auto-load; sized to nothing, positioned at the list's end */}
      {hasMore && <div ref={sentinelRef} className="fa-sentinel" aria-hidden="true" />}
    </div>
  );
}
