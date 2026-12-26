import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useParams } from "react-router-dom";

export function useImageLink(fileId: number) {
  const { id } = useParams();
  const imageLink = `/commissions/${id}#image-${fileId}`;
  const copy = useCopyLink(imageLink);
  return { imageLink, ...copy };
}

export function useCopyLink(path: string) {
  const [copied, setCopied] = useState(false);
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

  const notice = copied && createPortal(
    <div className="link-copy-notice" role="status">Link copied</div>,
    document.body,
  );
  return { copyLink, notice };
}
