export interface ArtistHandle {
  platform: string;
  handle: string;
}

export function parseHandles(infoXml: string | null): ArtistHandle[] {
  if (!infoXml?.trim()) return [];
  try {
    const doc = new DOMParser().parseFromString(infoXml, "application/xml");
    if (doc.getElementsByTagName("parsererror").length) return [];
    return Array.from(doc.getElementsByTagName("handle"))
      .map((node) => ({
        platform: node.getAttribute("platform") || "other",
        handle: node.textContent?.trim() ?? "",
      }))
      .filter((item) => item.handle);
  } catch {
    return [];
  }
}
