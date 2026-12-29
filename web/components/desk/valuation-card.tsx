import { splitStep, type Holding } from "@/lib/desk";
import { dollars, inputValue, pct, plural, signedDollars } from "@/lib/format";
import { Change, Trust } from "./parts";

interface Props {
  holding: Holding;
  edit: () => void;
  remove: () => void;
  busy: boolean;
  close: () => void;
  /** Where closing leads, such as "All news". */
  back: string;
  /** Only when there is news: how many headlines affect this holding, and the way to them. */
  news: { count: number; show: () => void } | null;
}

/** How the selected holding's value was built: the sum line by line, then what went into it. */
export function ValuationCard({ holding: h, edit, remove, busy, close, back, news }: Props) {
  return (
    <aside className="card" aria-labelledby="card-name">
      <header>
        <button className="back" onClick={close}><span aria-hidden="true">←</span> {back}</button>
        <h2 id="card-name">{h.name}<small>{h.asset_class}</small></h2>
        <div className="worth">
          <p><b>{dollars(h.value)}</b> {pct(h.weight, 2)}<span className="sr"> of the portfolio</span></p>
          {h.cash ? <p>Pays for every edit</p> : (
            <div className="buttons">
              <button className="btn small" aria-disabled={busy} onClick={edit}>Edit<span className="sr"> weight</span></button>
              <button className="btn small" aria-disabled={busy} onClick={() => { if (!busy) remove(); }}>Remove</button>
            </div>
          )}
        </div>
      </header>

      <div className="body" role="region" aria-label={`How ${h.name} is valued`} tabIndex={0}>
        {news ? (news.count
          ? <button className="more" onClick={news.show}>See the {plural(news.count, "headline")} affecting this</button>
          : <p className="quiet">No headline affects this.</p>) : null}
        <Trust level={h.confidence} />
        {h.day_change === null ? null : (
          <p className="day"><Change by={h.day_change}>{signedDollars(h.day_change)}</Change> since the previous close</p>
        )}
        <h3>How the value is built<small>{h.method}</small></h3>
        <ol className="working">
          {h.steps.map((step, i) => {
            const [work, answer] = splitStep(step);
            return <li key={i}><span>{work}</span>{answer ? <b><span className="sr">= </span>{answer}</b> : null}</li>;
          })}
          <li className="answer"><span>Value in the table</span><b>{dollars(h.value)}</b></li>
        </ol>
        {h.exposure !== h.value ? (
          <p className="exposure"><b>{dollars(h.exposure)}</b> exposure to {h.exposure_to}: it gains and loses like a
            holding of that size{h.exposure < 0 ? ", in the opposite direction" : ""}.</p>
        ) : null}

        <h3>What went into it</h3>
        <table className="inputs">
          <thead><tr><th scope="col">Input and source</th><th scope="col">Type</th><th scope="col">Figure</th></tr></thead>
          <tbody>
            {h.inputs.map((i) => (
              <tr key={i.label}>
                <th scope="row">{i.label}<small>{i.source}{i.as_of ? <>, <span className="date">{i.as_of}</span></> : null}</small></th>
                <td><span className={`origin ${i.kind}`}>{i.kind === "real" ? "Real" : "Assumed"}</span></td>
                <td>{inputValue(i.value, i.unit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {h.terms === "invented" ? <p className="quiet">Assumed figures are invented terms for this model. The value is an estimate, not an appraisal.</p> : null}
      </div>
    </aside>
  );
}
