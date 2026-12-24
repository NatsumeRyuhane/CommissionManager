import { Heart } from "lucide-react";
import { useRef, useState } from "react";

import { api } from "../api/client";
import type { CommissionListItem } from "../api/types";

// Each work gets an independent token. Keep undo available during this visit
// even when browser storage is blocked.
const memory = new Map<string, string | null>();

function readToken(key: string) {
  if (memory.has(key)) return memory.get(key) ?? null;
  try {
    const token = localStorage.getItem(key);
    return token && /^[a-f0-9]{32}$/.test(token) ? token : null;
  } catch {
    return null;
  }
}

function saveToken(key: string, token: string | null) {
  try {
    if (token) localStorage.setItem(key, token);
    else localStorage.removeItem(key);
    memory.delete(key);
  } catch {
    memory.set(key, token);
  }
}

// Raw UUID hex also works on HTTP home networks without crypto.randomUUID.
function newToken() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
    n.toString(16).padStart(2, "0")
  ).join("");
}

export function LikeButton({ item, onChange }: {
  item: CommissionListItem;
  onChange: (id: number, count: number) => void;
}) {
  const key = `cmgr:like:${item.id}`;
  const [liked, setLiked] = useState(() => !!readToken(key));
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const retryToken = useRef<string | null>(null);

  async function toggle() {
    setBusy(true);
    setFailed(false);
    try {
      // If the response was lost, retrying with the same token won't add a second like.
      const token = readToken(key) ?? retryToken.current ?? newToken();
      retryToken.current = token;
      const result = await api.setLike(item.id, token, !liked);
      saveToken(key, liked ? null : token);
      retryToken.current = null;
      setLiked(!liked);
      onChange(item.id, result.like_count);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const count = item.like_count;
  const name = item.title || `commission #${item.id}`;
  return (
    <button
      type="button"
      className="btn like-button"
      aria-pressed={liked}
      aria-label={`Like ${name}, ${count} ${count === 1 ? "like" : "likes"}`}
      title={failed ? "Couldn’t save. Try again" : liked ? "Unlike" : "Like"}
      disabled={busy}
      onClick={toggle}
    >
      <Heart aria-hidden="true" fill={liked ? "currentColor" : "none"} />
      {failed ? <span role="alert">Retry</span> : count}
    </button>
  );
}
