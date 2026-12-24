/** What a person typed, and the answers file that `annotations import` reads. The rules are those of the kit's own script
 *  (`collect` and `clean` in src/minilab/finbench/review/kit.py); tests/test_review_site.py imports what this file makes. */
import type { Sent } from "./deliver";

export const VALUES = { yes: "Yes", no: "No", with_changes: "With changes" } as const;
export type Value = keyof typeof VALUES;
export type Typed = { tasks: Record<string, { value: Value | ""; note: string }>; weights: Record<string, string>; note: string };
export type Suite = { spec_id: string; spec_sha256: string; taxonomy: string };
export type Answers = {
  schema: "finrel-review-answers/0.1"; spec_id: string; spec_sha256: string; saved_at: string;
  tasks: Record<string, { value: Value; note: string }>;
  severity_weights: { taxonomy: string; note: string; value: Record<string, number> } | null;
};

/** Everything this browser keeps. `sent` is the newest set of answers that was sent, or was about to be. */
export type Saved = { name: string; role: string; typed: Typed; sent: Sent | null };

/** Characters that the import refuses: control characters (Word pastes some) and halves of a character. */
export const clean = (text: string) => text.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/gu, " ");
/** A name or a role: one line, also without the marks that turn the direction of a text, as the receiver makes it. */
export const line = (text: string) => text.replace(/[\p{Cc}\p{Cs}\u202a-\u202e\u2066-\u2069\s]+/gu, " ").trim();

/** An answer that would be lost or refused, with the task or the kind of mistake to go to. */
export class Stop extends Error {
  at: string;
  constructor(at: string, message: string) {
    super(message);
    this.at = at;
  }
}

export const numberOk = (text: string) => Number(text) >= 0 && Number.isFinite(Number(text));

export function collect(typed: Typed, suite: Suite, now: string): Answers {
  const tasks: Answers["tasks"] = {}, ids = Object.keys(typed.tasks), tiers = Object.keys(typed.weights);
  ids.forEach((id, i) => {
    const { value, note } = typed.tasks[id];
    if (value) tasks[id] = { value, note: clean(note) };
    else if (note.trim()) throw new Stop(id, `Task ${i + 1} has a note but no answer. Choose yes, no or with changes.`);
  });
  const empty = (t: string) => !typed.weights[t].trim();
  let weights: Answers["severity_weights"] = null;
  if (!tiers.every(empty) || typed.note.trim()) {
    for (const t of tiers) {
      if (empty(t)) throw new Stop(t, `Part 2 needs a number for each of the ${tiers.length} kinds of mistake.`);
      if (!numberOk(typed.weights[t])) throw new Stop(t, "Part 2 takes numbers of 0 or more.");
    }
    const total = tiers.reduce((sum, t) => sum + Number(typed.weights[t]), 0);
    if (!total) throw new Stop(tiers[0], "One number in part 2 must be more than 0.");
    if (!Number.isFinite(total)) throw new Stop(tiers[0], "The numbers in part 2 are too large.");
    weights = { taxonomy: suite.taxonomy, note: clean(typed.note), value: Object.fromEntries(tiers.map((t) => [t, Number(typed.weights[t])])) };
  }
  if (!Object.keys(tasks).length && !weights) throw new Stop(ids[0], "There is no answer to save yet.");
  return { schema: "finrel-review-answers/0.1", spec_id: suite.spec_id, spec_sha256: suite.spec_sha256, saved_at: now, tasks, severity_weights: weights };
}

/** What the browser kept, in the shape of today's questions. Anything that is missing or damaged is empty, not an error. */
export function restore(kept: string | null, ids: string[], tiers: string[]): Saved {
  let old: any = null;           // from storage: every field is checked below
  try { old = JSON.parse(kept ?? "null"); } catch { /* damaged */ }
  const text = (x: unknown) => (typeof x === "string" ? x : "");
  let sent: Saved["sent"] = null;
  try {
    const { body, tried, saved_at } = old.sent;
    if (JSON.parse(body).answers.saved_at) sent = { body, tried: tried === true, saved_at: text(saved_at) };
  } catch { /* nothing was sent */ }
  return {
    name: text(old?.name), role: text(old?.role),
    typed: {
      tasks: Object.fromEntries(ids.map((id) => {
        const was = old?.typed?.tasks?.[id];
        return [id, { value: Object.hasOwn(VALUES, text(was?.value)) ? was.value : "", note: text(was?.note) }];
      })),
      weights: Object.fromEntries(tiers.map((t) => [t, text(old?.typed?.weights?.[t])])),
      note: text(old?.typed?.note),
    },
    sent,
  };
}
