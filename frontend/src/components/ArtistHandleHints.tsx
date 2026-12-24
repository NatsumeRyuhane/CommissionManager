import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { Artist } from "../api/types";
import { useAuth } from "../hooks/useAuth";
import { parseHandles } from "./artistHandles";

function missingPlatforms(artist: Artist, sources: string[]) {
  // Picker values are already canonical. Aliases are for typeahead only.
  const platforms = new Set(parseHandles(artist.info_xml).map((h) => h.platform.trim().toLowerCase()));
  return sources.filter((name) => !platforms.has(name.toLowerCase()));
}

interface Props {
  artists: string[];
  sources: string[];
}

export function ArtistHandleHints({ artists, sources }: Props) {
  const { me } = useAuth();
  const [profiles, setProfiles] = useState<Artist[]>([]);

  useEffect(() => {
    let request = 0;
    async function check() {
      const id = ++request;
      try {
        const matches = await Promise.all(artists.map(async (name) => {
          const results = await api.artists({ q: name });
          return results.find((a) => a.name === name);
        }));
        if (id === request) setProfiles(matches.filter((a): a is Artist => a !== undefined));
      } catch {
        // An unavailable lookup is not evidence of a missing handle.
        if (id === request) setProfiles([]);
      }
    }

    void check();
    // A profile may have been updated in the linked Settings tab.
    window.addEventListener("focus", check);
    return () => {
      request++;
      window.removeEventListener("focus", check);
    };
  }, [artists]);

  const rows = profiles
    .filter((a) => artists.includes(a.name))
    .map((artist) => ({ artist, missing: missingPlatforms(artist, sources) }))
    .filter((row) => row.missing.length > 0);
  if (!rows.length) return null;
  return (
    <div role="status" className="artist-handle-hints">
      {rows.map(({ artist, missing }) => (
        <div key={artist.id}>
          {me?.kind === "admin" ? (
            <a href={`/settings#artist-${artist.id}`} target="_blank" rel="noopener noreferrer"
              title="Open artist in Settings">{artist.name}</a>
          ) : artist.name}
          {" has no saved handle on "}{missing.join(", ")}.
        </div>
      ))}
    </div>
  );
}
