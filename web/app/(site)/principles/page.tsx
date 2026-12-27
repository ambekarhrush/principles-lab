import type { Metadata } from "next";
import { Head } from "@/components/ui";
import { load } from "@/lib/data";

export const metadata: Metadata = { title: "Principles" };

export default function Principles() {
  const d = load("principles");
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <p className="eyebrow">Principles · the rules the code follows</p>
          <h1>{d.headline.title}</h1>
          <p className="lede">
            Every engine implements one or more of these rules, every rule names the code and the test that enforce it,
            and every change to a rule is logged. The full text, with the code and evidence for each, is PRINCIPLES.md
            in the repository.
          </p>
          <div className="cards">
            {d.principles.map((p) => (
              <article className="card" key={p.id}>
                <span className="id">{p.id}</span>
                <h3>{p.title}</h3>
                <p><strong>Rule.</strong> {p.rule}</p>
                <p><strong>Because.</strong> {p.because}</p>
                <p><strong>Status.</strong> {p.status}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="Change log" title="Every change to a rule, in order" />
          <ol className="log">
            {d.changes.map((c) => (
              <li key={c.version}><span>{c.version}</span><span>{c.date}</span><span>{c.change}</span></li>
            ))}
          </ol>
        </div>
      </section>
    </>
  );
}
