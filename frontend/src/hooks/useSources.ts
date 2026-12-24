import { useEffect, useState } from "react";

import { api } from "../api/client";
import { useAuth } from "./useAuth";

/** Suggestions and filter options follow the current viewer's field visibility. */
export function useSources() {
  const { loading, canWrite } = useAuth();
  const [options, setOptions] = useState<{ canWrite: boolean; names: string[] }>();

  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    api.sources()
      .then((names) => {
        if (!cancelled) setOptions({ canWrite, names });
      })
      .catch(() => {
        if (!cancelled) setOptions({ canWrite, names: [] });
      });
    return () => { cancelled = true; };
  }, [loading, canWrite]);

  return options?.canWrite === canWrite ? options.names : undefined;
}
