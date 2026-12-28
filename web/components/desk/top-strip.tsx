import type { Portfolio } from "@/lib/desk";
import { dollars, pct, signedDollars, signedPct } from "@/lib/format";
import { AssetMix } from "./asset-mix";
import { Change } from "./parts";
import { TOOLBAR } from "./use-desk";

const DAY_CHANGE = "What the holdings on screen now gained or lost since that close. A dividend is put back in after the day it is paid. An edit changes it, so it is not a trading record.";

interface Props {
  portfolio: Portfolio;
  filter: string | null;
  setFilter: (name: string | null) => void;
  busy: string | null;
  refresh: () => void;
  reset: () => void;
}

export function TopStrip({ portfolio: p, filter, setFilter, busy, refresh, reset }: Props) {
  return (
    <header className="strip">
      <div className="figures">
        <h1>Live portfolio<small>Principles Lab</small></h1>
        <dl>
          <div className="lead"><dt>Total value</dt><dd>{dollars(p.total)}</dd></div>
          <div title={DAY_CHANGE}>
            <dt>Day change, current holdings<span className="sr">. {DAY_CHANGE}</span></dt>
            <dd>
              <Change by={p.day_change}>{signedDollars(p.day_change)}<i>{signedPct(p.day_return, 2)}</i></Change>
              {p.compared_with ? <small>since the close of {p.compared_with}</small> : null}
            </dd>
          </div>
          <div><dt>Cash</dt><dd>{dollars(p.cash)}</dd></div>
          <div><dt>Priced by the market</dt><dd>{pct(p.market_priced)}</dd></div>
          <div><dt>Prices as of</dt><dd>{p.as_of}</dd></div>
        </dl>
        {/* aria-disabled rather than disabled: a disabled button would drop the keyboard focus. */}
        <div className="buttons">
          <button className="btn main" aria-disabled={busy !== null} onClick={refresh}>
            {busy === TOOLBAR ? "Working" : "Refresh prices"}
          </button>
          <button className="btn" aria-disabled={busy !== null} onClick={reset}
            title="Go back to the starting holdings, at today's prices">Reset</button>
        </div>
      </div>
      <AssetMix classes={p.classes} filter={filter} setFilter={setFilter} />
    </header>
  );
}
