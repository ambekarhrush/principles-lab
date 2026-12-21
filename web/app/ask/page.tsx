import type { Metadata } from "next";
import Link from "next/link";
import { AskPanel } from "@/components/ask";
import { load } from "@/lib/data";

export const metadata: Metadata = { title: "Ask the portfolio" };

// A live question box exists only in a build given an analyst server's address (P11: the model
// key stays on that server). The public site is static and has none.
const LIVE = Boolean(process.env.NEXT_PUBLIC_API_URL);

export default function Ask() {
  const d = load("ask");
  return (
    <section className="band top alt" style={{ minHeight: "80vh" }}>
      <div className="wrap">
        <p className="eyebrow">Ask the portfolio · the AI research agent calls tools and cites every number</p>
        <h1>Every number in an answer traces back to a tool result</h1>
        <p className="lede">
          The research agent never computes a number itself. It calls the platform&apos;s tools, cites each result as T1, T2
          and so on, and a checker matches every figure in the draft to a tool field before the answer is shown.
          Click a citation to see the call behind it.
        </p>
        <p className="sub">
          These are stored answers, not generated as you read: all {d.question_count} questions in the evaluation&apos;s
          golden set, each asked {d.repeats} times in run {d.run}. {d.passed} of the {d.total} answers passed their
          checks; every repeat is here, failures included, and the <Link href="/evaluation/">Evaluation</Link> page
          explains each failure.
        </p>
        <AskPanel questions={d.questions} maxChars={d.max_chars} rateLimit={d.rate_limit} windowSeconds={d.rate_window_seconds} snapshot={d.meta.snapshot} />
        {LIVE ? (
          <p className="sub" style={{ marginTop: 12 }}>Live questions and answers are saved on the research agent&apos;s server, with token counts, to watch usage. Do not include personal information.</p>
        ) : (
          <p className="sub" style={{ marginTop: 12 }}>
            This site is static, so it cannot ask the model live. To ask your own questions, run the project
            locally with <code>make api</code> and <code>make app</code>, as the README describes.
          </p>
        )}
      </div>
    </section>
  );
}
