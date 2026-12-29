"use client";
// Every run recorded since the page was opened. Edits and questions can run at the same time, so
// each keeps its own place. Each page's strip shows the last run of its own kind.
import { useCallback, useRef, useState } from "react";
import type { Run } from "@/lib/desk";
import type { Recorded } from "@/lib/ledger";

/** The run to show: a recorded answer's own run, if the reader asked to see that answer (P17). */
export const seen = ({ run, replay }: Recorded): Run => replay ?? run;

export function useRuns() {
  const [runs, setRuns] = useState<Record<number, Recorded>>({});
  const last = useRef(0);

  /** Room for a new run. It is on screen from its first step, not from the click that asked for it. */
  const begin = useCallback((kind: Omit<Recorded, "run"> = {}) => {
    const key = ++last.current;
    return { key, record: (run: Run) => setRuns((all) => ({ ...all, [key]: { ...kind, run } })) };
  }, []);

  /** The saved run behind a recorded answer. What really ran is kept, for the list of costs. */
  const replay = (key: number, saved: Run) => setRuns((all) => ({ ...all, [key]: { ...all[key], replay: saved } }));

  /** The run that began last, of a question or of anything else. */
  const latest = (question: boolean): { key: number; run: Run } | null => {
    const key = Math.max(0, ...Object.keys(runs).map(Number).filter((k) => !!runs[k].question === question));
    return key ? { key, run: seen(runs[key]) } : null;
  };
  return { runs, begin, replay, latest };
}
export type Runs = ReturnType<typeof useRuns>;
