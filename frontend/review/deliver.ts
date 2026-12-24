/** Sending the answers to the receiver: the contract of docs/roadmap/REVIEW_SITE.md. */
import type { Answers } from "./answers";

/** A set of answers, word for word as it is sent. `tried`: it may have arrived. `saved_at`: the receiver's time, "" until it is saved. */
export type Sent = { body: string; tried: boolean; saved_at: string };
export type Outcome = { state: "saved"; saved_at: string } | { state: "refused"; error: string } | { state: "unknown" };

/** The receiver's address, or "" when none is set up. `local`: also take an address on this computer (dev server only). */
export function receiver(url: string | undefined, local: boolean): string {
  const ok = /^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(url ?? "")
    || (local && /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?\/[\w/-]*$/.test(url ?? ""));
  return ok ? url! : "";
}

/** The text to send. The same answers under the same name are the same text as `last`: same id, same time. */
export function submission(who: { name: string; role: string; website: string }, labels: Record<string, string>, answers: Answers, last: string | undefined, id: string): string {
  const text = (submission_id: string, saved_at: string) => JSON.stringify({
    schema: "finrel-review-submission/0.1", submission_id, name: who.name, role: who.role, website: who.website, labels,
    answers: { ...answers, saved_at } });
  if (last) {
    const old = JSON.parse(last);
    if (text(old.submission_id, old.answers.saved_at) === last) return last;
  }
  return text(id, answers.saved_at);
}

/** Sends one set of answers. No answer is not a "no": then it asks what happened, and sends the same text again only when the
 *  receiver says that it is not there. `tried`: an earlier try may have arrived, so it asks first. */
export async function deliver(url: string, body: string, tried: boolean, say: (now: "sending" | "checking") => void,
  { net = fetch, limit = 60_000, wait = 3_000 } = {}): Promise<Outcome> {
  const id: string = JSON.parse(body).submission_id;
  const call = async (to: string, init: RequestInit) => {
    try {
      const reply = await net(to, { ...init, redirect: "follow", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", signal: AbortSignal.timeout(limit) });
      return await reply.json();
    } catch {
      return null;                 // a lost answer, or a page of Google instead of one
    }
  };
  const saved = (a: { submission_id: string; saved_at?: string }): Outcome | null => (a.submission_id === id ? { state: "saved", saved_at: String(a.saved_at ?? "") } : null);
  const post = async (): Promise<Outcome | null> => {
    say("sending");
    const a = await call(url, { method: "POST", headers: { "Content-Type": "text/plain;charset=utf-8" }, body });
    return a?.ok === true ? saved(a) : a?.ok === false ? { state: "refused", error: String(a.error) } : null;
  };
  let out = tried ? null : await post();
  for (let again = 1; !out; again--) {
    say("checking");
    if (!tried || !again) await new Promise((done) => setTimeout(done, wait));       // after a try: the receiver may still be writing
    const a = await call(`${url}?submission_id=${encodeURIComponent(id)}`, {});
    const there = a?.ok === true && a.found === true ? saved(a) : null;
    if (there || a?.ok !== true || a.found !== false || !again) return there ?? { state: "unknown" };
    out = await post();
  }
  return out;
}
