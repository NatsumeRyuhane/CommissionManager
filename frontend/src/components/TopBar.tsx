import { Children, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { LogIn, LogOut, Settings, UnlockKeyhole } from "lucide-react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { useAuth } from "../hooks/useAuth";
import { LoginModal } from "./LoginModal";

const DEFAULT_SITE_TITLE = "Commissions";

/** Gap between the crumbs and the status text; mirrors `.topbar-trail` in CSS. */
const TRAIL_GAP = 12;

/**
 * One step of the top bar's breadcrumb trail (pass a sequence of these as
 * `TopBar`'s `crumbs`). With `to` it links back up the trail; without, it's
 * the current page and truncates when space runs out. `dim` greys a
 * placeholder label (e.g. an untitled commission); `meta` trails it in mono.
 */
export function Crumb({
  to,
  dim = false,
  meta,
  children,
}: {
  to?: string;
  dim?: boolean;
  meta?: ReactNode;
  children: ReactNode;
}) {
  return (
    <span className={`crumb${to ? "" : " current"}`}>
      <span className="crumb-sep" aria-hidden="true">
        /
      </span>
      {to ? (
        <Link to={to} className="crumb-label">
          {children}
        </Link>
      ) : (
        <span className={`crumb-label${dim ? " dim" : ""}`} aria-current="page">
          {children}
        </span>
      )}
      {meta && <span className="crumb-meta mono-sm">{meta}</span>}
    </span>
  );
}

type Layout = "row" | "stacked" | "title-line";

/** Width of a flex row's children laid end to end, including its gaps. */
function rowWidth(el: HTMLElement | null): number {
  if (!el) return 0;
  const kids = Array.from(el.children) as HTMLElement[];
  const gap = parseFloat(getComputedStyle(el).columnGap) || 0;
  const shown = kids.filter((kid) => kid.offsetWidth > 0);
  return shown.reduce((sum, kid) => sum + kid.offsetWidth, 0) + gap * Math.max(0, shown.length - 1);
}

/**
 * A zone's width with its collapsible labels (`.btn-label`, used only on
 * low-priority controls) shown in full, and with them collapsed to icons.
 * Collapsed labels keep their text and only squeeze to zero width (see
 * `.topbar.is-compact` in CSS), so `scrollWidth` still reports what they'd
 * need — both figures come out the same whichever state the bar is in.
 */
function zoneWidths(el: HTMLElement | null, compact: boolean): { full: number; compact: number } {
  if (!el) return { full: 0, compact: 0 };
  let full = rowWidth(el);
  let labels = 0;
  el.querySelectorAll<HTMLElement>(".btn-label").forEach((label) => {
    // the icon-to-label gap, which the collapsed label cancels out
    const gap = parseFloat(getComputedStyle(label.parentElement as HTMLElement).columnGap) || 0;
    full += label.scrollWidth - label.clientWidth + (compact ? gap : 0);
    labels += label.scrollWidth + gap;
  });
  return { full, compact: full - labels };
}

/**
 * The trail's untruncated width, as laid out beside the title: each crumb's
 * label at its full text width, and every separator counted — including the
 * leading one the title-line layout lifts out of the flow, so the figure is
 * the same in every layout and can't flip the choice back and forth.
 */
function trailNaturalWidth(trail: HTMLElement | null): number {
  if (!trail) return 0;
  let width = rowWidth(trail);
  trail.querySelectorAll<HTMLElement>(".crumb-label").forEach((label) => {
    width += label.scrollWidth - label.clientWidth;
  });
  trail.querySelectorAll<HTMLElement>(".crumb-sep").forEach((sep) => {
    const style = getComputedStyle(sep);
    if (style.position !== "absolute") return;
    const gap = parseFloat(getComputedStyle(sep.parentElement as HTMLElement).columnGap) || 0;
    width += sep.offsetWidth + (parseFloat(style.marginRight) || 0) + gap;
  });
  return width;
}

/** Extra room a less cramped layout needs before the bar switches back to it. */
const RELAX_SLACK = 4;
const LAYOUT_RANK = { row: 0, compact: 1, stacked: 2, "title-line": 3 } as const;

/**
 * Render the application's top bar: a floating card in three zones.
 *
 * - **Context** (left): the site title — the root of the breadcrumb trail —
 *   then any `crumbs` and `meta` status text. Where you are.
 * - **Tools** (middle): `children`, the page's own actions.
 * - **Account** (right): sign-in, or the signed-in label with Settings and
 *   Sign out. The same on every page.
 *
 * The card measures its zones' natural widths and degrades in fixed steps
 * rather than wrapping wherever it runs out of room: one row when everything
 * fits; then the least-used controls collapse to icons; then tools drop to
 * their own row (a sideways-scrolling rail on phones); and if the trail still
 * can't sit beside the title, the title takes its own line beside the account
 * controls with the trail below it. Pass tools most-used first, and wrap the
 * label of a rarely used tool in `<span className="btn-label">` (with an
 * `aria-label` on the control) to let it collapse.
 *
 * If `siteTitle` is provided (including an empty string), it will be used (falling back to the default title when falsy). If `siteTitle` is omitted, site settings are fetched and the returned `site_title` is used, falling back to the default title on error.
 *
 * @param children - Optional page actions, shown in the tools zone
 * @param siteTitle - Optional explicit site title; when omitted the component will fetch site settings to determine the title
 * @param crumbs - Optional `Crumb` trail shown after the title, which acts as the trail's root
 * @param meta - Optional status text (counts, save state) shown after the trail
 * @returns The top bar element containing the resolved title, any `children`, and sign-in/sign-out/admin controls
 */
export function TopBar({
  children,
  siteTitle,
  crumbs,
  meta,
}: {
  children?: ReactNode;
  siteTitle?: string;
  crumbs?: ReactNode;
  meta?: ReactNode;
}) {
  const { canWrite, me, logout } = useAuth();
  const [showLogin, setShowLogin] = useState(false);
  const [resolvedTitle, setResolvedTitle] = useState(siteTitle ?? DEFAULT_SITE_TITLE);

  useEffect(() => {
    if (siteTitle !== undefined) {
      setResolvedTitle(siteTitle || DEFAULT_SITE_TITLE);
      return;
    }

    let active = true;
    api
      .getSiteSettings()
      .then((settings) => {
        if (active) setResolvedTitle(settings.site_title || DEFAULT_SITE_TITLE);
      })
      .catch(() => {
        if (active) setResolvedTitle(DEFAULT_SITE_TITLE);
      });
    return () => {
      active = false;
    };
  }, [siteTitle]);

  const barRef = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLAnchorElement>(null);
  const crumbsRef = useRef<HTMLElement>(null);
  const metaRef = useRef<HTMLDivElement>(null);
  const toolsRef = useRef<HTMLDivElement>(null);
  const accountRef = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<Layout>("row");
  const [compact, setCompact] = useState(false);

  // Pick the layout from the zones' natural widths. Those don't depend on the
  // layout chosen, so the result can't oscillate between steps. Each step
  // gives way in order of how rarely the controls are used:
  //   1. one row, every label shown
  //   2. one row, low-priority controls collapsed to icons
  //   3. tools on their own row (collapsed)
  //   4. the site title on its own line too, trail below it (and truncating
  //      only if it still doesn't fit there)
  const measure = () => {
    const bar = barRef.current;
    if (!bar) return;
    const style = getComputedStyle(bar);
    const available =
      bar.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    const gap = parseFloat(style.columnGap) || 0;
    // a zone takes no column (and so no gap) when it's empty
    const zone = (w: number) => (w > 0 ? gap + w : 0);
    const isCompact = bar.classList.contains("is-compact");
    const current = LAYOUT_RANK[
      bar.classList.contains("layout-title-line")
        ? "title-line"
        : bar.classList.contains("layout-stacked")
          ? "stacked"
          : isCompact
            ? "compact"
            : "row"
    ];
    // moving back to a roomier step must clear a little slack, so sub-pixel
    // differences can't bounce the bar between two steps
    const fits = (needs: number, step: keyof typeof LAYOUT_RANK) =>
      needs + (LAYOUT_RANK[step] < current ? RELAX_SLACK : 0) <= available;

    const title = titleRef.current?.offsetWidth ?? 0;
    const crumbs = trailNaturalWidth(crumbsRef.current);
    const status = metaRef.current?.offsetWidth ?? 0;
    const tools = zoneWidths(toolsRef.current, isCompact);
    const account = zoneWidths(accountRef.current, isCompact);
    const trail = (crumbsWidth: number) =>
      crumbsWidth + (status ? (crumbsWidth ? TRAIL_GAP : 0) + status : 0);

    // The trail only sits beside the title when it fits in full; rather than
    // truncate it there, the title takes its own line. Truncation is the
    // last resort, once the trail already has a line to itself.
    // the trail's column always exists (it's the flexible one), so it always
    // costs a gap; tools only get a column when the page has some
    const fullTrail = gap + trail(crumbs);
    const rowNeeds = (toolsW: number, accountW: number) =>
      title + fullTrail + zone(toolsW) + zone(accountW);
    // tools on their own row
    const topRowNeeds = title + fullTrail + zone(account.compact);

    if (fits(rowNeeds(tools.full, account.full), "row")) {
      setLayout("row");
      setCompact(false);
    } else {
      setCompact(true);
      setLayout(
        fits(rowNeeds(tools.compact, account.compact), "compact")
          ? "row"
          : fits(topRowNeeds, "stacked")
            ? "stacked"
            : "title-line",
      );
    }
  };

  // Re-measure when the card resizes, and after every render since page
  // content (counts, save status, titles) changes the zones' widths. The
  // observer also publishes the card's real height as --topbar-h, which
  // sticky rails clear via --topbar-clear.
  useEffect(() => {
    const bar = barRef.current;
    if (!bar) return;
    const root = document.documentElement;
    const ro = new ResizeObserver(() => {
      root.style.setProperty("--topbar-h", `${bar.offsetHeight}px`);
      measure();
    });
    ro.observe(bar);
    return () => {
      ro.disconnect();
      root.style.removeProperty("--topbar-h");
    };
    // measure only reads refs and DOM state
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useLayoutEffect(measure);

  // shadow the sticky bar only once content has scrolled beneath it
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // pages pass conditional tools (`{canWrite && …}`), so count only real ones
  const hasTools = Children.toArray(children).length > 0;

  return (
    <div
      ref={barRef}
      className={`topbar layout-${layout}${compact ? " is-compact" : ""}${scrolled ? " is-scrolled" : ""}${hasTools ? " has-tools" : ""}`}
    >
      <Link to="/" className="topbar-title" ref={titleRef}>
        <h1>{resolvedTitle}</h1>
      </Link>
      {(crumbs || meta) && (
        <div className="topbar-trail">
          {crumbs && (
            <nav className="topbar-crumbs" aria-label="Breadcrumb" ref={crumbsRef}>
              {crumbs}
            </nav>
          )}
          {meta && (
            <div className="topbar-meta" ref={metaRef}>
              {meta}
            </div>
          )}
        </div>
      )}
      {hasTools && (
        // the wrapper holds the rail's edge fade on phones; the fade can't be a
        // mask on the rail itself, since a mask clips everything painted
        // inside it — including the fixed-position filter sheet and scrim
        <div className="topbar-tools-wrap">
          <div className="topbar-tools" ref={toolsRef}>
            {children}
          </div>
        </div>
      )}
      <div className="topbar-account" ref={accountRef}>
        {canWrite ? (
          <>
            <span
              className="mono-sm muted inline-ic topbar-who"
              title={`Signed in as ${me?.kind === "admin" ? "admin" : me?.label}`}
            >
              <UnlockKeyhole size={12} />
              <span className="btn-label">{me?.kind === "admin" ? "admin" : me?.label}</span>
            </span>
            {me?.kind === "admin" && (
              <Link to="/settings" className="btn sm" title="Admin settings" aria-label="Settings">
                <Settings />
                <span className="btn-label">Settings</span>
              </Link>
            )}
            <button className="btn sm" onClick={() => void logout()} aria-label="Sign out">
              <LogOut />
              <span className="btn-label">Sign out</span>
            </button>
          </>
        ) : (
          <button className="btn sm" onClick={() => setShowLogin(true)} aria-label="Sign in">
            <LogIn />
            <span className="btn-label">Sign in</span>
          </button>
        )}
      </div>
      {showLogin && <LoginModal onClose={() => setShowLogin(false)} />}
    </div>
  );
}
