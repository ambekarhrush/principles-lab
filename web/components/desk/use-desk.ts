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
  const [undo, setUndo] = useState<{ id: string; weight: number }[]>([]); // the weight before each change, latest last
  // State only changes at the next render, so a fast double click needs a flag that changes now. For the
  // same reason an edit reads the weights it replaces here: several can follow from one press.
  const running = useRef(false), current = useRef<Portfolio | null>(null);

  const load = useCallback(async () => {
    try {
      const { run, portfolio, news }: Payload = await (await open("/live")).json();
      setPortfolio(current.current = portfolio);
      setUndo([]); // another server may have answered, with a portfolio of its own
      setNews(news ?? null);
      begin({ opened: true }).record(run);
      setEnded(run);
      setBefore(null);
      setTrouble(null);
    } catch (error) {
      setTrouble(troubleOf(error));
    }
  }, [begin]);

  useEffect(() => {
    // The first state change comes after the server answers, not during this effect.
    void load();
  }, [load]);

  /** Run one action and show each step as its line arrives. How it ended; null if that is not known. */
  async function act(path: string, where: string, body?: object): Promise<Run["status"] | null> {
    if (running.current) return null;
    const was = current.current;
    running.current = true;
    setBusy(where);
    setRefusal(null);
    setEnded(null);
    try {
      const done = await follow<Done>(path, body, begin().record);
      setEnded(done.run);
      setPortfolio(current.current = done.portfolio);
      setNews(done.news ?? null);
      setTrouble(null);
      if (done.run.status === "ok") setBefore(body ? was : null);
      const reason = reasonOf(done.run);
      if (reason) setRefusal({ where, reason });
      return done.run.status;
    } catch (error) {
      setTrouble(troubleOf(error));
      return null;
    } finally {
      running.current = false;
      setBusy(null);
    }
  }

  async function setWeight(id: string, weight: number, where = id): Promise<boolean> {
    const old = current.current?.rows.find((r) => r.id === id)?.weight ?? 0; // not held yet: back to nothing
    const done = await act("/live/weight", where, { holding: id, weight }) === "ok";
    // A contract worth less than nothing cannot be bought back by weight, so there is no way back past it.
    if (done) setUndo((all) => old < 0 ? [] : [...all, { id, weight: old }]);
    return done;
  }
  /** Put the last changed weight back. One the server refuses is dropped, so it cannot block the rest. */
  async function takeBack() {
    const { id, weight } = undo.at(-1)!;
    const how = await act("/live/weight", TOOLBAR, { holding: id, weight });
    if (how === "ok" || how === "refused") setUndo((all) => all.slice(0, -1));
  }
  /** New prices or a reset: the old weights belong to a portfolio that is gone, if anything changed. */
  async function startAgain(path: string) {
    const version = current.current?.version;
    await act(path, TOOLBAR);
    if (current.current?.version !== version) setUndo([]);
  }

  return {
    portfolio, before, news, ended, refusal, trouble, busy, load,
    clearRefusal: () => setRefusal(null),
    setWeight, undo: undo.length ? takeBack : null,
    refresh: () => startAgain("/live/refresh"),
    refreshNews: () => act("/live/news", NEWS),
    reset: () => startAgain("/live/reset"),
  };
}
