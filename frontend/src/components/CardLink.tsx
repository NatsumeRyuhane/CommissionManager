import { ExternalLink, Image as ImageIcon, Link2, Pencil, User } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";
import { ContextMenu, useContextMenu, type MenuAction } from "./ContextMenu";

type CardProps = {
  menuTitle: string;
  children: ReactNode;
  className?: string;
  title?: string;
  "aria-label"?: string;
  secondary?: () => MenuAction[];
} & ({ commissionId: number } | { characterId: number });

/** Keep the menu outside clipped thumbnails and horizontally scrolling shelves. */
export function CardLink(props: CardProps) {
  const { canWrite } = useAuth();
  const navigate = useNavigate();
  const menu = useContextMenu();
  const [copied, setCopied] = useState(false);
  const commission = "commissionId" in props;
  const path = commission ? `/commissions/${props.commissionId}` : `/characters/${props.characterId}`;

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1800);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copyLink() {
    const url = new URL(path, window.location.origin).href;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      window.prompt("Copy link", url);
    }
  }

  return (
    <>
      <Link
        to={path}
        className={props.className}
        title={props.title}
        target={commission ? "_blank" : undefined}
        rel={commission ? "noopener" : undefined}
        aria-label={props["aria-label"] ?? (commission ? `${props.menuTitle}, opens in a new tab` : undefined)}
        {...menu.trigger}
      >
        {props.children}
      </Link>
      {menu.position && createPortal(
        <ContextMenu
          position={menu.position}
          title={props.menuTitle}
          actions={[
            commission && canWrite
              ? { label: "Edit in this tab", icon: Pencil, select: () => navigate(`${path}/edit`) }
              : { label: "Open in this tab", icon: commission ? ImageIcon : User, select: () => navigate(path) },
            { label: "Open in new tab", icon: ExternalLink, select: () => window.open(path, "_blank", "noopener") },
            { label: "Copy link", icon: Link2, select: copyLink },
          ]}
          secondary={props.secondary?.()}
          onClose={menu.close}
        />,
        document.body,
      )}
      {copied && createPortal(
        <div className="link-copy-notice" role="status">Link copied</div>,
        document.body,
      )}
    </>
  );
}
