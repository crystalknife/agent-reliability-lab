/**
 * Client for the live runs. Two sources with the same shapes, both same-origin:
 *   local   the Python service on this machine (`/api/*`, proxied by Vite in development): every run, as events
 *   hosted  the public API (`/api/v1/live`): the runs the maintainers publish, read again every few seconds
 * The local service wins when it answers. On the public site it never does: its host answers with a page.
 */
import * as React from "react";
import type { Comparison, Health, LiveDetail, LiveEvent, RunList } from "./types";
import { EVENT_TYPES } from "./types";

export type Connection = "connecting" | "live" | "reconnecting" | "offline";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getJson<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { headers: { Accept: "application/json" } });
  } catch {
    throw new ApiError(0, "live backend not reachable");
  }
  const type = res.headers?.get?.("content-type") ?? "application/json";
  if (!res.ok || !type.includes("json")) {
    // A static host answers /api/* with index.html (200, text/html): that is "no backend".
    throw new ApiError(res.ok ? 0 : res.status, res.ok ? "live backend not reachable" : `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export type Backend = "local" | "hosted";
const RUNS: Record<Backend, string> = { local: "/api/experiments", hosted: "/api/v1/live" };

export const api = {
  health: () => getJson<Health>("/api/health"),
  experiments: (from: Backend) => getJson<RunList>(RUNS[from]),
  experiment: (from: Backend, id: string) => getJson<LiveDetail>(`${RUNS[from]}/${encodeURIComponent(id)}`),
  events: (after: number) => getJson<{ events: LiveEvent[] }>(`/api/events?after=${after}`),
  compare: (a: string, b: string) =>
    getJson<{ comparison: Comparison }>(`/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  async startSynthetic(body: Record<string, unknown>): Promise<{ experiment_id: string }> {
    const res = await fetch("/api/dev/synthetic-run", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-ARL-Local": "1" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new ApiError(res.status, `HTTP ${res.status}`);
    return (await res.json()) as { experiment_id: string };
  },
};

/** Which source this page reads; null until that is known. */
export function useBackend(): Backend | null {
  const [backend, setBackend] = React.useState<Backend | null>(null);
  React.useEffect(() => {
    let alive = true;
    api.health().then(() => "local" as const, () => "hosted" as const).then((b) => alive && setBackend(b));
    return () => { alive = false; };
  }, []);
  return backend;
}

export const POLL_MS = { running: 5_000, idle: 60_000 };

/** A counter that goes up when the hosted runs should be read again. A hidden tab asks for nothing: the free plan has a daily limit. */
export function usePoll(enabled: boolean, running: boolean): number {
  const [tick, setTick] = React.useState(0);
  React.useEffect(() => {
    if (!enabled) return;
    const again = () => { if (!document.hidden) setTick((n) => n + 1); };
    const timer = setInterval(again, running ? POLL_MS.running : POLL_MS.idle);
    document.addEventListener("visibilitychange", again);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", again); };
  }, [enabled, running]);
  return tick;
}

export const RETRY_DELAYS_MS = [1000, 2000, 5000, 10000];
const MAX_EVENTS = 200;

interface FeedState {
  connection: Connection;
  events: LiveEvent[];
  lastEventId: number;
  /** Increments on every received event; pages refetch when it changes. */
  tick: number;
  attempts: number;
}

/**
 * Live event feed over Server-Sent Events with explicit reconnection.
 * The browser's own EventSource retry is not used: we close on error and
 * reopen with `?after=<last id>` so the status shown to the user is accurate
 * and no event is skipped or replayed.
 */
export function useLiveFeed(enabled: boolean): FeedState {
  const [state, setState] = React.useState<FeedState>({
    connection: "connecting", events: [], lastEventId: 0, tick: 0, attempts: 0,
  });
  const lastId = React.useRef(0);

  React.useEffect(() => {
    if (!enabled) return;
    let closed = false;
    let source: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let attempts = 0;

    const onEvent = (raw: MessageEvent) => {
      let ev: LiveEvent;
      try {
        ev = JSON.parse(raw.data as string) as LiveEvent;
      } catch {
        return;
      }
      if (typeof ev.id !== "number" || ev.id <= lastId.current) return; // never replay
      lastId.current = ev.id;
      setState((s) => ({
        ...s, connection: "live", lastEventId: ev.id, tick: s.tick + 1,
        events: [ev, ...s.events].slice(0, MAX_EVENTS),
      }));
    };

    const schedule = () => {
      if (closed) return;
      const delay = RETRY_DELAYS_MS[Math.min(attempts, RETRY_DELAYS_MS.length - 1)];
      attempts += 1;
      setState((s) => ({ ...s, connection: attempts > 3 ? "offline" : "reconnecting", attempts }));
      timer = setTimeout(open, delay);
    };

    const open = () => {
      if (closed) return;
      if (typeof EventSource === "undefined") {
        setState((s) => ({ ...s, connection: "offline" }));
        return;
      }
      source = new EventSource(`/api/stream?after=${lastId.current}`);
      source.onopen = () => {
        attempts = 0;
        // tick: a (re)connection may follow missed updates, so pages refetch.
        setState((s) => ({ ...s, connection: "live", attempts: 0, tick: s.tick + 1 }));
      };
      source.onerror = () => {
        source?.close();
        source = null;
        schedule();
      };
      for (const t of EVENT_TYPES) source.addEventListener(t, onEvent as EventListener);
    };

    open();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      source?.close();
    };
  }, [enabled]);

  return state;
}

export interface Loaded<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
}

/** Fetch on mount and whenever `tick` changes. Keeps the last good data on a failed refresh. An answer that is overtaken by the next
 *  question still counts, unless a newer answer is already shown: a slow connection would never see an update otherwise. */
export function useLive<T>(load: () => Promise<T>, tick: number, key = ""): Loaded<T> {
  const [state, setState] = React.useState<Loaded<T>>({ data: null, error: null, loading: true });
  const loadRef = React.useRef(load);
  loadRef.current = load;
  const asked = React.useRef(0);
  const shown = React.useRef(0);
  React.useEffect(() => () => { shown.current = asked.current; }, [key]);      // gone, or about something else: drop what is under way
  React.useEffect(() => {
    const n = ++asked.current;
    const newest = () => {
      if (n <= shown.current) return false;
      shown.current = n;
      return true;
    };
    loadRef.current()
      .then((data) => newest() && setState({ data, error: null, loading: false }))
      .catch((e: unknown) => {
        const error = e instanceof ApiError ? e : new ApiError(0, String(e));
        if (newest()) setState((s) => ({ data: s.data, error, loading: false }));
      });
  }, [tick, key]);
  return state;
}
