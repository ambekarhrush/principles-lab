"use client";
// The recorded runs, and which one the mechanism panel shows: the one that began last, until the
// reader brings back the run behind an answer. Edits and questions can run at the same time, so a
// run goes on being recorded while the panel shows another.
import { useCallback, useRef, useState } from "react";
import type { Run } from "@/lib/desk";

export interface Recorded { run: Run; question: boolean }
/** `visit` counts up, so that asking for the same step twice opens it twice. */
interface Shown { key: number; step: number | null; visit: number }

export function useRuns() {
  const [runs, setRuns] = useState<Record<number, Recorded>>({});
  const [shown, setShown] = useState<Shown | null>(null);
  const last = useRef(0);

  /** Room for a new run. It is on screen from its first step, not from the click that asked for it. */
  const begin = useCallback((question: boolean) => {
    const key = ++last.current;
    let seen = false;
    return {
      key,
      record: (run: Run) => {
        setRuns((all) => ({ ...all, [key]: { run, question } }));
        if (!seen) setShown({ key, step: null, visit: 0 });
        seen = true;
      },
    };
  }, []);

  const show = (key: number, step: number | null) => setShown((now) => ({ key, step, visit: (now?.visit ?? 0) + 1 }));
  return { runs, shown, begin, show };
}
export type Runs = ReturnType<typeof useRuns>;
