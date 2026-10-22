import { useEffect, useRef, useState, type ReactNode } from "react";
import { LogIn, LogOut, Settings, UnlockKeyhole } from "lucide-react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { useAuth } from "../hooks/useAuth";
import { LoginModal } from "./LoginModal";

const DEFAULT_SITE_TITLE = "Commissions";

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

/**
 * Render the application's top navigation bar including the site title, optional children, and authentication controls.
 *
 * If `siteTitle` is provided (including an empty string), it will be used (falling back to the default title when falsy). If `siteTitle` is omitted, site settings are fetched and the returned `site_title` is used, falling back to the default title on error.
 *
 * @param children - Optional nodes rendered between the title and the authentication controls
 * @param siteTitle - Optional explicit site title; when omitted the component will fetch site settings to determine the title
 * @param crumbs - Optional `Crumb` trail shown after the title, which acts as the trail's root
 * @returns The top bar element containing the resolved title, any `children`, and sign-in/sign-out/admin controls
 */
export function TopBar({
  children,
  siteTitle,
  crumbs,
}: {
  children?: ReactNode;
  siteTitle?: string;
  crumbs?: ReactNode;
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

  // Publish the card's real height as --topbar-h: it wraps to extra rows when
  // a page has many actions or the viewport is narrow, and sticky rails
  // (via --topbar-clear) must clear whatever height it actually has.
  const barRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const bar = barRef.current;
    if (!bar) return;
    const root = document.documentElement;
    const ro = new ResizeObserver(() => {
      root.style.setProperty("--topbar-h", `${bar.offsetHeight}px`);
    });
    ro.observe(bar);
    return () => {
      ro.disconnect();
      root.style.removeProperty("--topbar-h");
    };
  }, []);

  // shadow the sticky bar only once content has scrolled beneath it
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div ref={barRef} className={`topbar${scrolled ? " is-scrolled" : ""}`}>
      <Link to="/">
        <h1>{resolvedTitle}</h1>
      </Link>
      {crumbs && (
        <nav className="topbar-crumbs" aria-label="Breadcrumb">
          {crumbs}
        </nav>
      )}
      <span className="spacer" />
      {children}
      <span className="topbar-divider" />
      {canWrite ? (
        <>
          <span className="mono-sm muted inline-ic">
            <UnlockKeyhole size={12} />
            {me?.kind === "admin" ? "admin" : me?.label}
          </span>
          {me?.kind === "admin" && (
            <Link to="/settings" className="btn sm" title="Admin settings">
              <Settings />
              Settings
            </Link>
          )}
          <button className="btn sm" onClick={() => void logout()}>
            <LogOut />
            Sign out
          </button>
        </>
      ) : (
        <button className="btn sm" onClick={() => setShowLogin(true)}>
          <LogIn />
          Sign in
        </button>
      )}
      {showLogin && <LoginModal onClose={() => setShowLogin(false)} />}
    </div>
  );
}
