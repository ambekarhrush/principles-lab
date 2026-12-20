import type { Metadata } from "next";
import { AskPanel } from "@/components/ask";
import { load } from "@/lib/data";

export const metadata: Metadata = { title: "Ask the portfolio" };

export default function Ask() {
  const d = load("ask");
  return (
    <section className="band top alt" style={{ minHeight: "80vh" }}>
      <div className="wrap">
        <p className="eyebrow">Ask the portfolio · the AI analyst calls tools and cites every number</p>
        <h1>Every number in an answer traces back to a tool result</h1>
        <p className="lede">
          The analyst never computes a number itself. It calls the platform&apos;s tools, cites each result as T1, T2
          and so on, and a checker matches every figure in the draft to a tool field before the answer is shown.
          Click a citation to see the call behind it.
        </p>
        <p className="sub">
          The answers below are stored from the latest evaluation run, one per category, and were not generated live.
          Live questions need the analyst server running.
        </p>
        <AskPanel stored={d.stored} maxChars={d.max_chars} rateLimit={d.rate_limit} windowSeconds={d.rate_window_seconds} snapshot={d.meta.snapshot} />
        <p className="sub" style={{ marginTop: 12 }}>Live questions and answers are saved on the analyst server, with token counts, to watch usage. Do not include personal information.</p>
      </div>
    </section>
  );
}
