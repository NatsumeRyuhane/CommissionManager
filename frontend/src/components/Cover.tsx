import { useState } from "react";

import type { Cover as CoverType, ImagePreset } from "../api/types";
import { DerivedImg, presetSrcSet, presetUrl } from "./DerivedImg";

/** Renders a cover/image with focal-point-aware cropping, or a hatched placeholder. */
export function Cover({
  cover,
  ratio,
  rounded = true,
  size = "small",
  sizes,
}: {
  cover: CoverType | null;
  ratio?: number; // width / height; defaults to the cover's intrinsic ratio or 4:5
  rounded?: boolean;
  size?: ImagePreset; // derivative preset for this surface; originals never load here
  sizes?: string; // when set, expose the derivative srcset and let the browser pick
}) {
  const [failedCdn, setFailedCdn] = useState<number | null>(null);
  const cdn = cover && failedCdn !== cover.file_id ? cover.cdn_image_urls : null;
  // A missing CDN object can leave a cached 404. Stream the API retry
  // instead of redirecting straight back to the same failed URL.
  const urls = cdn ?? (cover?.cdn_image_urls && cover.image_urls
    ? Object.fromEntries(Object.entries(cover.image_urls).map(
        ([preset, url]) => [preset, `${url}&redirect=0`],
      ))
    : cover?.image_urls);
  const src = cover ? presetUrl(urls, size, cover.url) : undefined;
  const srcSet = cover && sizes ? presetSrcSet(urls, cover.width, cover.height) : undefined;
  // label the placeholder until the derivative actually paints, so a slow
  // network reads as "loading" rather than an empty hatched box. Tracking which
  // source loaded (rather than a boolean reset in an effect) re-arms the label
  // whenever the src/srcset swaps, and can't race a cached image whose load
  // event lands before a post-paint effect would have run.
  const sourceKey = `${src ?? ""}|${srcSet ?? ""}`;
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const loaded = loadedKey === sourceKey;

  const ar =
    ratio ??
    (cover?.width && cover?.height ? cover.width / cover.height : 4 / 5);
  const style: React.CSSProperties = {
    aspectRatio: String(ar),
    borderRadius: rounded ? "var(--r)" : 0,
  };
  if (!cover) {
    return (
      <div className="imgph" style={style}>
        no image
      </div>
    );
  }
  const objectPosition =
    cover.focal_x != null && cover.focal_y != null
      ? `${cover.focal_x * 100}% ${cover.focal_y * 100}%`
      : "center";
  // scale ≥ 1 with the origin pinned to the focal point zooms the crop
  // toward the subject without ever exposing a gap at the edges
  const zoom = cover.focal_zoom != null && cover.focal_zoom > 1 ? cover.focal_zoom : null;
  const imgStyle: React.CSSProperties = { objectPosition };
  if (zoom) {
    imgStyle.transformOrigin = objectPosition;
    (imgStyle as Record<string, string | number>)["--focal-zoom"] = zoom;
  }
  const imageProps = {
    src,
    srcSet,
    sizes: srcSet ? sizes : undefined,
    alt: "",
    style: imgStyle,
    loading: "lazy" as const,
    onLoad: () => setLoadedKey(sourceKey),
  };
  return (
    <div className={`imgph${loaded ? "" : " is-loading"}`} style={style}>
      {cdn ? (
        <img {...imageProps} onError={() => setFailedCdn(cover.file_id)} />
      ) : (
        <DerivedImg {...imageProps} fallbackSrc={cover.url} />
      )}
    </div>
  );
}
