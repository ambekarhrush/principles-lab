import { API, type Trouble } from "./use-desk";

/** Shown instead of the dashboard when there is no portfolio to show: never sample figures. */
export function NoServer({ trouble, retry }: { trouble: Trouble; retry: () => void }) {
  return (
    <main className="alone">
      <h1>{trouble.answered ? "The server cannot open the portfolio" : "The dashboard's server is not running"}</h1>
      {trouble.answered ? <p>It says: <q>{trouble.detail}</q></p>
        : <p>This page has no figures of its own. It asks a server on this computer, at <code>{API}</code>, and got no answer.</p>}
      <p>From the project folder, run:</p>
      <pre><code>make dashboard</code></pre>
      <button className="btn" onClick={retry}>Try again</button>
    </main>
  );
}
