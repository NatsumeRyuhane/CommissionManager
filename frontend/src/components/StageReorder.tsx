import { useLayoutEffect, useRef, useState, type DragEventHandler } from "react";
import { ChevronDown, ChevronUp, GripVertical } from "lucide-react";

interface StageReorderProps {
  name: string;
  index: number;
  count: number;
  busy: boolean;
  onMove: (to: number) => void;
  onDragStart: DragEventHandler<HTMLSpanElement>;
  onDragEnd?: DragEventHandler<HTMLSpanElement>;
}

/** Both the editable template and the live editor key each stage by stable ID. */
export function StageReorder({
  name, index, count, busy, onMove, onDragStart, onDragEnd,
}: StageReorderProps) {
  const pending = useRef<{ button: HTMLButtonElement; to: number } | null>(null);
  const [announcement, setAnnouncement] = useState("");

  // A live commission moves only once its request and reload succeed. Keep
  // keyboard focus on the same stage even if React had to move its DOM node.
  useLayoutEffect(() => {
    if (busy || !pending.current) return;
    const { button, to } = pending.current;
    pending.current = null;
    if (index !== to) return;
    if (document.activeElement === button || document.activeElement === document.body) {
      button.focus({ preventScroll: true });
      button.scrollIntoView({ block: "nearest" });
    }
    setAnnouncement(`${name} moved to position ${index + 1} of ${count}.`);
  }, [busy, index, count, name]);

  function move(button: HTMLButtonElement, to: number) {
    if (busy || to < 0 || to >= count || to === index) return;
    pending.current = { button, to };
    setAnnouncement("");
    onMove(to);
  }

  if (count < 2) return null;
  return (
    <div className="stage-reorder" role="group" aria-label={`Reorder ${name}, ${index + 1} of ${count}`}>
      <span
        className="lifecycle-stage-handle"
        draggable={!busy}
        aria-hidden="true"
        title="Drag to reorder"
        onDragStart={onDragStart}
        onDragEnd={onDragEnd}
      >
        <GripVertical size={16} />
      </span>
      {([-1, 1] as const).map((delta) => {
        const to = index + delta;
        const label = `Move ${name} ${delta < 0 ? "up" : "down"}`;
        const Icon = delta < 0 ? ChevronUp : ChevronDown;
        return (
          <button
            type="button"
            key={delta}
            aria-label={label}
            title={label}
            aria-disabled={busy || to < 0 || to >= count}
            onClick={(e) => move(e.currentTarget, to)}
            onKeyDown={(e) => {
              if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
              if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
              e.preventDefault();
              move(e.currentTarget, index + (e.key === "ArrowUp" ? -1 : 1));
            }}
          >
            <Icon size={16} aria-hidden="true" />
          </button>
        );
      })}
      <span className="stage-move-status" role="status">{announcement}</span>
    </div>
  );
}
