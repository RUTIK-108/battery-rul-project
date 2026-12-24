// Polling: re-fetch every `interval` ms while the tab is visible.
//
// Why polling instead of WebSockets: the backend's state changes a few times per
// second at most, a 4 s refresh is plenty for fleet monitoring, it needs no extra
// server infrastructure, and it survives backend restarts with no reconnect logic.
// WebSockets would be the upgrade if sub-second latency were required.
import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "../services/api";

export const POLL_MS = 4000;

export function usePolling(fetcher, deps = [], interval = POLL_MS) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [updatedAt, setUpdatedAt] = useState(null);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;

  const refresh = useCallback(async () => {
    try {
      const result = await fetchRef.current();
      setData(result);
      setError(null);
      setUpdatedAt(new Date());
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    let timer;
    let cancelled = false;
    const tick = async () => {
      if (!document.hidden) await refresh();
      if (!cancelled) timer = setTimeout(tick, interval);
    };
    setData(null);
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, interval]);

  return { data, error, updatedAt, refresh };
}
