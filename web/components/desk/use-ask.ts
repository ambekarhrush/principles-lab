"use client";
// The questions asked in this sitting and their answers. It knows nothing of edits: a question can
// be asked while one is running, and the other way round.
import { useRef, useState } from "react";
import type { Answer, AskLine } from "@/lib/answer";
import { reasonOf } from "@/lib/desk";
import { follow, troubleOf, type Trouble } from "./server";
import type { Runs } from "./use-runs";

/** One question. With neither an answer nor a problem it is still being answered. */
export interface Asked {
  /** Also the key of its run. */
  key: number;
  question: string;
  answer: Answer | null;
  problem: Trouble | null;
}
type Finished = Extract<AskLine, { type: "answer" }>;

export function useAsk(begin: Runs["begin"]) {
  const [asked, setAsked] = useState<Asked[]>([]);
  // As in use-desk.ts: a flag that changes now, because state only changes at the next render.
  const running = useRef(false);
  const busy = asked.some((a) => !a.answer && !a.problem);

  /** Ask one question. `instead` is a question that got no answer, which this one replaces. */
  async function ask(text: string, instead?: number): Promise<void> {
    const question = text.trim();
    if (!question || running.current) return;
    running.current = true;
    const { key, record } = begin(true);
    const settle = (how: Partial<Asked>) => setAsked((all) => all.map((a) => a.key === key ? { ...a, ...how } : a));
    const earlier = asked.flatMap((a) => a.answer ? [a.answer.id] : []);
    setAsked((all) => [...all.filter((a) => a.key !== instead), { key, question, answer: null, problem: null }]);
    try {
      const { run, answer } = await follow<Finished>("/live/ask", { question, earlier }, record);
      settle(answer ? { answer } : { problem: { answered: true, detail: reasonOf(run) ?? "the server sent no answer" } });
    } catch (error) {
      settle({ problem: troubleOf(error) });
    } finally {
      running.current = false;
    }
  }

  return { asked, busy, ask, clear: () => { if (!running.current) setAsked([]); } };
}
