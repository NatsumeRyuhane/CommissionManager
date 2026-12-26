import { EyeOff } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type RefObject } from "react";
import { Link } from "react-router-dom";

import type { CommissionListItem } from "../api/types";
import { Chip } from "./Chip";
import { Cover } from "./Cover";
import { LikeButton } from "./LikeButton";

/** Columns that fit the current viewport, capped at `max`. */
function useViewportColumns(max: number) {
  const compute = () => {
    if (typeof window === "undefined") return max;
    const width = window.innerWidth;
    const fit = width >= 1180 ? 4 : width >= 860 ? 3 : 2;
    return Math.min(max, fit);
  };
  const [columns, setColumns] = useState(compute);
  useEffect(() => {
    const onResize = () => setColumns(compute());
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
    // compute only reads window state; max is the sole reactive input
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [max]);
  return columns;
}

/** Aspect ratios (w/h) cycled through skeleton tiles so the loading state mimics
 *  a real, varied waterfall instead of a grid of identical squares. */
const SKELETON_RATIOS = [0.8, 1, 1.3, 0.7, 1.1, 0.9, 1.2, 0.75];

/** Most entrance-delay steps given to tiles that scroll into view together. */
const REVEAL_STAGGER_CAP = 8;

/** Reveal each `.fa-tile` in the grid the first time it scrolls into view by
 *  setting `data-inview` (CSS plays the entrance). Tiles entering in the same
 *  observer batch get a small top-to-bottom, left-to-right stagger. The
 *  attribute is written to the DOM directly rather than through props, so a
 *  re-render can never strip it and hide a tile that was already revealed. */
function useRevealOnView(gridRef: RefObject<HTMLDivElement>) {
  const observer = useRef<IntersectionObserver | null>(null);
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => {
        entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) =>
              a.boundingClientRect.top - b.boundingClientRect.top ||
              a.boundingClientRect.left - b.boundingClientRect.left,
          )
          .forEach((entry, i) => {
            const el = entry.target as HTMLElement;
            el.style.setProperty("--stagger", String(Math.min(i, REVEAL_STAGGER_CAP)));
            el.dataset.inview = "";
            io.unobserve(el);
          });
      },
      // wait until a tile is a little way into the viewport so the entrance
      // is actually seen rather than playing against the bottom edge
      { rootMargin: "0px 0px -32px 0px" },
    );
    observer.current = io;
    return () => io.disconnect();
  }, []);
  // after every render, watch any tiles that haven't been revealed yet (new
  // pages, skeletons, or tiles remounted into a different column)
  useEffect(() => {
    gridRef.current
      ?.querySelectorAll<HTMLElement>(".fa-tile:not([data-inview])")
      .forEach((el) => observer.current?.observe(el));
  });
}

/** FurAffinity-style column layout: items flow into N height-balanced columns,
 *  preserving left-to-right, top-to-bottom order within the balancing.
 *  `columns` is an upper bound; narrow viewports drop to 3 then 2.
 *  `skeletonCount` appends that many loading placeholders after the real items,
 *  balanced into the same columns (used while the next page is loading).
 *  `refreshing` dims the current items while a replacement result set loads. */
export function FaGallery({
  items,
  onItemMenu,
  onLikeChange,
  columns: maxColumns = 4,
  skeletonCount = 0,
  refreshing = false,
}: {
  items: CommissionListItem[];
  onItemMenu?: (
    event: MouseEvent<HTMLAnchorElement> | KeyboardEvent<HTMLAnchorElement>,
    item: CommissionListItem,
  ) => void;
  onLikeChange?: (id: number, count: number) => void;
  columns?: number;
  skeletonCount?: number;
  refreshing?: boolean;
}) {
  const columns = useViewportColumns(maxColumns);
  const gridRef = useRef<HTMLDivElement>(null);
  useRevealOnView(gridRef);
  const cols: { h: number; items: CommissionListItem[]; skeletons: number[] }[] = Array.from(
    { length: columns },
    () => ({ h: 0, items: [], skeletons: [] })
  );
  for (const it of items) {
    const target = cols.reduce((a, b) => (a.h <= b.h ? a : b));
    // coverless tiles render a square placeholder, so weigh them as 1:1
    const ratio =
      it.cover?.width && it.cover?.height ? it.cover.width / it.cover.height : 1;
    target.items.push(it);
    target.h += 1 / ratio + 0.1;
  }
  // continue the same shortest-column balancing for the placeholders so they
  // pick up where the real tiles left off
  for (let i = 0; i < skeletonCount; i++) {
    const target = cols.reduce((a, b) => (a.h <= b.h ? a : b));
    const ratio = SKELETON_RATIOS[i % SKELETON_RATIOS.length];
    target.skeletons.push(ratio);
    target.h += 1 / ratio + 0.1;
  }

  return (
    <div
      ref={gridRef}
      className={`fa-grid${refreshing ? " is-refreshing" : ""}`}
      style={{ gridTemplateColumns: `repeat(${columns}, 1fr)` }}
      aria-busy={skeletonCount > 0 || refreshing || undefined}
    >
      {cols.map((col, i) => (
        <div className="fa-col" key={i}>
          {col.items.map((it) => {
            const dims =
              it.cover?.width && it.cover?.height
                ? `${it.cover.width}×${it.cover.height}`
                : null;
            // mature/adult tint the tile border instead of wearing a chip
            const ratingClass =
              it.rating === "mature" || it.rating === "adult" ? ` rating-${it.rating}` : "";
            const isPrivate = it.effective_visibility === "private";
            return (
              <div className={`fa-tile${ratingClass}${isPrivate ? " is-private" : ""}`} key={it.id}>
                <Link
                  to={`/commissions/${it.id}`}
                  target="_blank"
                  rel="noopener"
                  aria-haspopup={onItemMenu ? "menu" : undefined}
                  aria-keyshortcuts={onItemMenu ? "Shift+F10" : undefined}
                  onContextMenu={(event) => onItemMenu?.(event, it)}
                  onKeyDown={(event) => {
                    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
                      onItemMenu?.(event, it);
                    }
                  }}
                  aria-label={`${it.title || `Commission #${it.id}`}${isPrivate ? ", Private" : ""}, opens in a new tab`}
                  title={isPrivate ? "Not publicly visible" : undefined}
                >
                  <Cover
                    cover={it.cover}
                    ratio={it.cover ? undefined : 1}
                    rounded={false}
                    size="thumb"
                    sizes="(max-width: 859px) 50vw, (max-width: 1179px) 33vw, 25vw"
                  />
                  {(it.categories[0] || isPrivate) && (
                    <div className="label-row">
                      {it.categories[0] && <Chip kind="cat">{it.categories[0]}</Chip>}
                      {isPrivate && (
                        <span className="chip private-badge">
                          <EyeOff size={13} aria-hidden="true" />
                          Private
                        </span>
                      )}
                    </div>
                  )}
                  {(it.title || dims || it.formats.length > 0) && (
                    <div className="caption">
                      <div className="caption-text">
                        {it.title && <div style={{ fontWeight: 500 }}>{it.title}</div>}
                        {dims && (
                          <div className="mono" style={{ opacity: 0.85, fontSize: 10 }}>
                            {dims}
                          </div>
                        )}
                      </div>
                      {it.formats.length > 0 && (
                        <span className="format-badge">{it.formats.join(",")}</span>
                      )}
                    </div>
                  )}
                </Link>
                {it.can_like && onLikeChange && (
                  <LikeButton item={it} onChange={onLikeChange} />
                )}
              </div>
            );
          })}
          {col.skeletons.map((ratio, j) => (
            <div className="fa-tile is-skeleton" key={`sk-${j}`} aria-hidden="true">
              <div
                className="imgph is-loading"
                style={{ aspectRatio: String(ratio), borderRadius: 0 }}
              />
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
