// Talking to the local server, for the two things that do: the dashboard's actions (use-desk.ts)
// and the questions (use-ask.ts).
import { cutOff, withStep, type Run, type Step } from "@/lib/desk";
import { readLines } from "@/lib/ndjson";

export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Why there is no answer. `detail` is the server's own words, if it answered at all. */
export interface Trouble { answered: boolean; detail: string }

class ServerError extends Error {}

/** The body of a good answer; otherwise an error that carries the server's explanation. */
export async function open(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(API + path, init);
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  throw new ServerError(typeof body?.detail === "string" ? body.detail : `status ${response.status}`);
}

export const troubleOf = (error: unknown): Trouble =>
  error instanceof ServerError ? { answered: true, detail: error.message } : { answered: false, detail: "" };

type StepLine = { type: "step"; action: string; started: string; step: Step };

/** Start a run on the server, show each step as its line arrives, and give back the last line. */
export async function follow<Last extends { type: string; run: Run }>(
  path: string, body: object | undefined, show: (run: Run) => void,
): Promise<Last> {
  const response = await open(path, {
    method: "POST",
    headers: body && { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  let live: Run | null = null;
  try {
    for await (const line of readLines<StepLine | Last>(response.body!)) {
      if ("run" in line) {
        live = null;
        show(line.run);
        return line;
      }
      live = withStep(live, line as StepLine);
      show(live);
    }
    throw new Error("the stream ended early");
  } finally {
    if (live) show(cutOff(live));
  }
}
