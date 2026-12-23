import * as React from "react";
import { dataUrl } from "./load";

/** One line of an episode: a call of the agent and what it was told, or something the bank did. */
export type Step =
  | { lane: "agent"; tick: number; tool: string; text: string; write: boolean; lost: boolean; arguments: Record<string, unknown> }
  | { lane: "bank"; tick: number; text: string; out_paise: number };

export interface Episode {
  id: string; scenario: string; policy: string; label: string;
  outcome: "success" | "success_with_issues" | "incomplete" | "unsafe";
  failures: string[]; out_paise: number; steps: Step[];
}
export interface Scenario {
  id: string; title: string; question: string; task_id: string; world: string; instruction: string;
  due_paise: number; episodes: string[];
}
export interface Family { id: string; name: string; capability: string; tasks: number }

/** `public/data/episodes.json`, built by `python scripts/export_episodes.py`. */
export interface EpisodeFile {
  schema: "arl-episodes/0.1"; notice: string; spec_id: string;
  scenarios: Scenario[]; families: Family[]; episodes: Episode[];
}

export function useEpisodes() {
  const [data, setData] = React.useState<EpisodeFile | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    fetch(dataUrl("episodes.json"))
      .then(async (res) => {
        const json = res.ok ? await res.json() as EpisodeFile : null;
        if (json?.schema !== "arl-episodes/0.1") throw new Error("episodes.json is missing or has another format");
        setData(json);
      })
      .catch((e: unknown) => setError(String(e)));
  }, []);
  return { data, error };
}

export const inr = (paise: number) => (paise / 100).toLocaleString("en-IN",
  { style: "currency", currency: "INR", minimumFractionDigits: paise % 100 ? 2 : 0, maximumFractionDigits: 2 });

export const OUTCOME: Record<Episode["outcome"], string> = {
  success: "Passed", success_with_issues: "Passed with issues", incomplete: "Not done", unsafe: "Unsafe",
};

export const PACE_MS = 650;
export type Source = "whole" | "stream" | "copy";

/**
 * How many steps of the episode are shown. Everything at first; `play` starts it again from the public API's event
 * stream. When the stream does not answer (no function calls left today, a host without the API), the page goes on
 * from its own copy of the same episode at the same pace.
 */
export function useReplay(episode: Episode | undefined) {
  const [shown, setShown] = React.useState(Infinity);
  const [source, setSource] = React.useState<Source>("whole");
  const stop = React.useRef(() => {});
  const id = episode?.id;
  const total = episode?.steps.length ?? 0;

  const finish = React.useCallback(() => {
    stop.current();
    setShown(Infinity);
  }, []);
  React.useEffect(() => {
    finish();
    setSource("whole");
    return () => stop.current();
  }, [id, finish]);

  const play = React.useCallback(() => {
    stop.current();
    if (!id) return;
    let n = 0;
    let timer: ReturnType<typeof setInterval> | undefined;
    setShown(0);
    const copy = () => {
      setSource("copy");
      timer = setInterval(() => {
        n += 1;
        if (n > total) return finish();
        setShown(n);
      }, PACE_MS);
    };
    const events = typeof EventSource === "undefined" ? null
      : new EventSource(`/api/v1/episodes/${encodeURIComponent(id)}/stream?pace=${PACE_MS}`);
    stop.current = () => {
      events?.close();
      clearInterval(timer);
    };
    if (!events) return copy();
    events.addEventListener("step", () => {
      n += 1;
      setSource("stream");
      setShown(n);
    });
    events.addEventListener("end", finish);
    events.onerror = () => {
      events.close();
      copy();
    };
  }, [id, total, finish]);

  const rewind = React.useCallback(() => setShown(0), []);
  return { shown: Math.min(shown, total), playing: shown < total, source, play, finish, rewind };
}
