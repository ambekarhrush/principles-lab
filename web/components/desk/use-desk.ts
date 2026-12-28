"use client";
// The portfolio and the news: load them, send an action, follow its stream. Questions are apart, in
// use-ask.ts; the two only share the record of runs (use-runs.ts).
import { useCallback, useEffect, useRef, useState } from "react";
import { reasonOf, type Line, type Payload, type Portfolio, type Run } from "@/lib/desk";
import type { News } from "@/lib/news";
import { follow, open, troubleOf, type Trouble } from "./server";
import type { Runs } from "./use-runs";

/** Where an action was started, so a refusal can be explained beside it: a holding's id, or: */
export const ADD = "(add)", TOOLBAR = "(toolbar)", NEWS = "(news)";
export interface Refusal { where: string; reason: string }

type Done = Extract<Line, { type: "done" }>;

export function useDesk(begin: Runs["begin"]) {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [before, setBefore] = useState<Portfolio | null>(null); // what the last edit replaced
  const [news, setNews] = useState<News | null>(null);
  const [ended, setEnded] = useState<Run | null>(null); // the last action, once it has ended
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [trouble, setTrouble] = useState<Trouble | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // where the running action was started
  // State only changes at the next render, so a fast double click needs a flag that changes now.
  const running = useRef(false);

  const load = useCallback(async () => {
    try {
      const { run, portfolio, news }: Payload = await (await open("/live")).json();
      setPortfolio(portfolio);
      setNews(news ?? null);
      begin(false).record(run);
      setEnded(run);
      setBefore(null);
      setTrouble(null);
    } catch (error) {
      setTrouble(troubleOf(error));
    }
  }, [begin]);

  useEffect(() => {
    // The first state change comes after the server answers, not during this effect.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  /** Run one action and show each step as its line arrives. True if the server carried it out. */
  async function act(path: string, where: string, body?: object): Promise<boolean> {
    if (running.current) return false;
    running.current = true;
    setBusy(where);
    setRefusal(null);
    setEnded(null);
    try {
      const done = await follow<Done>(path, body, begin(false).record);
      setEnded(done.run);
      setPortfolio(done.portfolio);
      setNews(done.news ?? null);
      setTrouble(null);
      if (done.run.status === "ok") setBefore(body ? portfolio : null);
      const reason = reasonOf(done.run);
      if (reason) setRefusal({ where, reason });
      return done.run.status === "ok";
    } catch (error) {
      setTrouble(troubleOf(error));
      return false;
    } finally {
      running.current = false;
      setBusy(null);
    }
  }

  return {
    portfolio, before, news, ended, refusal, trouble, busy, load,
    clearRefusal: () => setRefusal(null),
    setWeight: (holding: string, weight: number, where = holding) => act("/live/weight", where, { holding, weight }),
    refresh: () => act("/live/refresh", TOOLBAR),
    refreshNews: () => act("/live/news", NEWS),
    reset: () => act("/live/reset", TOOLBAR),
  };
}
