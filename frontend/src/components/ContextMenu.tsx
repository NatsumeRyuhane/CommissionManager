import { useCallback, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import type { LucideIcon } from "lucide-react";

interface MenuPosition {
  x: number;
  y: number;
  trigger: HTMLElement;
  fromKeyboard?: boolean;
}

export interface MenuAction {
  label: string;
  icon: LucideIcon;
  select: () => void;
}

/** Bind to the actual link or button so dismissing with Escape restores focus. */
export function useContextMenu() {
  const [position, setPosition] = useState<MenuPosition | null>(null);
  const close = useCallback(() => setPosition(null), []);
  const trigger = {
    "aria-haspopup": "menu" as const,
    "aria-keyshortcuts": "Shift+F10",
    onContextMenu(event: MouseEvent<HTMLElement>) {
      const native = event.nativeEvent;
      if (event.shiftKey || ("pointerType" in native && native.pointerType === "touch")) return;
      event.preventDefault();
      setPosition({ trigger: event.currentTarget, x: event.clientX, y: event.clientY });
    },
    onKeyDown(event: KeyboardEvent<HTMLElement>) {
      if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
      event.preventDefault();
      const rect = event.currentTarget.getBoundingClientRect();
      setPosition({
        trigger: event.currentTarget,
        x: Math.max(0, rect.left) + 12,
        y: Math.max(0, rect.top) + 12,
        fromKeyboard: true,
      });
    },
  };
  return { position, close, trigger };
}

export function ContextMenu({ position, title, actions, secondary = [], onClose }: {
  position: MenuPosition;
  title: string;
  actions: MenuAction[];
  secondary?: MenuAction[];
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const menu = ref.current!;
    const { clientWidth, clientHeight } = document.documentElement;
    const left = Math.max(8, Math.min(position.x, clientWidth - menu.offsetWidth - 8));
    const top = Math.max(8, Math.min(position.y, clientHeight - menu.offsetHeight - 8));
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
    // Grow from the click even when the menu opens above or left of it.
    menu.style.transformOrigin = `${position.x - left}px ${position.y - top}px`;
    menu.querySelector("button")?.focus({ preventScroll: true });

    function dismissOutside(event: Event) {
      if (!menu.contains(event.target as Node)) onClose();
    }
    // A scroll queued before the right-click can arrive after the menu opens.
    const { scrollX, scrollY } = window;
    function onScroll() {
      if (window.scrollX !== scrollX || window.scrollY !== scrollY) onClose();
    }
    // Character shelves can scroll horizontally without moving the window.
    function onContainerScroll(event: Event) {
      if (event.target instanceof Element && event.target.contains(position.trigger)) onClose();
    }
    document.addEventListener("pointerdown", dismissOutside, true);
    document.addEventListener("focusin", dismissOutside);
    document.addEventListener("scroll", onContainerScroll, true);
    window.addEventListener("scroll", onScroll);
    window.addEventListener("resize", onClose);
    window.addEventListener("blur", onClose);
    return () => {
      document.removeEventListener("pointerdown", dismissOutside, true);
      document.removeEventListener("focusin", dismissOutside);
      document.removeEventListener("scroll", onContainerScroll, true);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onClose);
      window.removeEventListener("blur", onClose);
    };
  }, [position, onClose]);

  function finish() {
    onClose();
    position.trigger.focus({ preventScroll: true });
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    // Escape and arrow keys belong to the open menu, even inside a viewer.
    event.stopPropagation();
    if (event.key === "Escape" || event.key === "Tab") {
      if (event.key === "Escape") event.preventDefault();
      finish();
      return;
    }
    const buttons = Array.from(event.currentTarget.querySelectorAll("button"));
    const index = buttons.indexOf(event.target as HTMLButtonElement);
    let next: number;
    switch (event.key) {
      case "ArrowDown": next = (index + 1) % buttons.length; break;
      case "ArrowUp": next = (index + buttons.length - 1) % buttons.length; break;
      case "Home": next = 0; break;
      case "End": next = buttons.length - 1; break;
      default: return;
    }
    event.preventDefault();
    buttons[next].focus();
  }

  function renderAction({ label, icon: Icon, select }: MenuAction) {
    return (
      <button
        key={label}
        type="button"
        role="menuitem"
        tabIndex={-1}
        onClick={() => {
          finish();
          select();
        }}
      >
        <Icon size={15} aria-hidden="true" />
        <span>{label}</span>
      </button>
    );
  }

  return (
    <div ref={ref} className="context-menu" role="menu" aria-label={title} onKeyDown={onKeyDown}>
      <div className="context-menu-title" aria-hidden="true" title={title}>{title}</div>
      {actions.map(renderAction)}
      {secondary.length > 0 && (
        <>
          <div role="separator" />
          {secondary.map(renderAction)}
        </>
      )}
    </div>
  );
}
