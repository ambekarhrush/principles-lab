"use client";
// The page's one connection to the server: load the portfolio, send an action, follow its stream.
import { useCallback, useEffect, useRef, useState } from "react";
import { reasonOf, withStep, type Line, type Payload, type Portfolio, type Run } from "@/lib/desk";
import { readLines } from "@/lib/ndjson";
import type { News } from "@/lib/news";

export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Where an action was started, so a refusal can be explained beside it: a holding's id, or: */
export const ADD = "(add)", TOOLBAR = "(toolbar)", NEWS = "(news)";
export interface Refusal { where: string; reason: string }

/** Why there is no answer. `detail` is the server's own words, if it answered at all. */
export interface Trouble { answered: boolean; detail: string }

class ServerError extends Error {}

/** The body of a good answer; otherwise an error that carries the server's explanation. */
async function open(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(API + path, init);
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  throw new ServerError(typeof body?.detail === "string" ? body.detail : `status ${response.status}`);
}

const troubleOf = (error: unknown): Trouble =>
  error instanceof ServerError ? { answered: true, detail: error.message } : { answered: false, detail: "" };

export function useDesk() {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [before, setBefore] = useState<Portfolio | null>(null); // what the last edit replaced
  const [news, setNews] = useState<News | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [runNumber, setRunNumber] = useState(0); // tells the mechanism panel a new run has begun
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
      setRun(run);
      setRunNumber((n) => n + 1);
      setBefore(null);
      setTrouble(null);
    } catch (error) {
      setTrouble(troubleOf(error));
    }
  }, []);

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
    try {
      const response = await open(path, {
        method: "POST",
        headers: body && { "Content-Type": "application/json" },
        body: body && JSON.stringify(body),
      });
      let live: Run | null = null, finished: Run | null = null;
      setRunNumber((n) => n + 1);
      for await (const line of readLines<Line>(response.body!)) {
        if (line.type === "step") {
          live = withStep(live, line);
          setRun(live);
        } else {
          finished = line.run;
          setRun(line.run);
          setPortfolio(line.portfolio);
          setNews(line.news ?? null);
          setTrouble(null);
          if (line.run.status === "ok") setBefore(body ? portfolio : null);
          const reason = reasonOf(line.run);
          if (reason) setRefusal({ where, reason });
        }
      }
      if (!finished) throw new Error("the stream ended early");
      return finished.status === "ok";
    } catch (error) {
      setTrouble(troubleOf(error));
      return false;
    } finally {
      running.current = false;
      setBusy(null);
    }
  }

  return {
    portfolio, before, news, run, runNumber, refusal, trouble, busy, load,
    clearRefusal: () => setRefusal(null),
    setWeight: (holding: string, weight: number, where = holding) => act("/live/weight", where, { holding, weight }),
    refresh: () => act("/live/refresh", TOOLBAR),
    refreshNews: () => act("/live/news", NEWS),
    reset: () => act("/live/reset", TOOLBAR),
  };
}
