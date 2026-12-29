"use client";
// The questions asked in this sitting and their answers. It knows nothing of edits: a question can
// be asked while one is running, and the other way round.
import { useRef, useState } from "react";
import type { Answer, AskLine, Saved } from "@/lib/answer";
import { reasonOf, type Run } from "@/lib/desk";
import { follow, troubleOf, type Trouble } from "./server";
import type { Runs } from "./use-runs";

/** One question. With neither an answer nor a problem it is still being answered. */
export interface Asked {
  /** Also the key of its run. */
  key: number;
  question: string;
  answer: Answer | null;
  problem: Trouble | null;
  /** The recorded answer the server offers in its place, and whether the reader asked to see it. */
  saved?: Saved | null;
  replayed?: boolean;
}
type Finished = Extract<AskLine, { type: "answer" }>;

export function useAsk(begin: Runs["begin"]) {
  const [asked, setAsked] = useState<Asked[]>([]);
  // As in use-desk.ts: a flag that changes now, because state only changes at the next render.
  const running = useRef(false);
  const records = useRef<Record<number, (run: Run) => void>>({});
  const busy = asked.some((a) => !a.answer && !a.problem);

  /** Ask one question. `instead` is a question that got no answer, which this one replaces. */
  async function ask(text: string, instead?: number): Promise<void> {
    const question = text.trim();
    if (!question || running.current) return;
    running.current = true;
    const { key, record } = begin(true);
    records.current[key] = record;
    const settle = (how: Partial<Asked>) => setAsked((all) => all.map((a) => a.key === key ? { ...a, ...how } : a));
    const earlier = asked.flatMap((a) => a.answer ? [a.answer.id] : []);
    setAsked((all) => [...all.filter((a) => a.key !== instead), { key, question, answer: null, problem: null }]);
    try {
      const { run, answer, recorded } = await follow<Finished>("/live/ask", { question, earlier }, record);
      settle(answer ? { answer } : { problem: { answered: true, detail: reasonOf(run) ?? "the server sent no answer" }, saved: recorded });
    } catch (error) {
      settle({ problem: troubleOf(error) });
    } finally {
      running.current = false;
    }
  }

  /** Show the recorded answer and, in the mechanism, the run that made it. */
  function replay({ key, saved }: Asked): void {
    if (!saved) return;
    records.current[key]?.(saved.run);
    setAsked((all) => all.map((a) => a.key === key ? { ...a, answer: saved.answer, problem: null, replayed: true } : a));
  }

  return { asked, busy, ask, replay, clear: () => { if (!running.current) setAsked([]); } };
}
