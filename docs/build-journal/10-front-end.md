# Step 10: Front end

Date: 2026-12-20 · Author: Hrush Ambekar

## Goal

Make the whole project visible, intuitive and checkable in a browser (P10, P11). Each engine gets a page whose chart titles state the finding, and every number on screen traces back to a committed report. A reader can ask the analyst a question and open the tool call behind each number in the answer.

## Decisions

Hrush approved the plan's eight recommendations, then a real-data design preview (Phase A) before any app code was written ("this looks good lets do the next part").

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| Page data | `plab/export.py` writes one JSON file per page from the committed reports, stamped with the snapshot hash and as-of date. The site is a static export; FastAPI serves only `/ask` | A live API behind every page | A static page cannot disagree with the reports it was built from, and it needs no server or key |
| Chart titles | Written by the export from the data, each with the `facts` it states; a test checks every number in a title against its facts | Titles typed in the page | A typed title goes stale when the data changes |
| Construction sensitivity grid | **Deferred** | Build it now | The construction engine reads the volatility target and covariance window as fixed settings in `plab/config.py`. The grid needs the engine to take them as inputs first. The page says so |
| Morning brief | Not in the menu until Step 11 | A placeholder page | No page for something that does not exist yet |
| `/ask` limits | 10 questions an hour per visitor, 500 characters, every answer logged for the token watch | A hard spend cap | Hrush's Step 9 direction: watch token use for irregular increases rather than cap it |
| Tool meaning fix | Every tool result states its period and what its parts add up to (P11 change log 0.17), followed by evaluation run 4 | Ship with the run-3 tools | Run 3's judge found four misreadings of what a number meant |
| Stack | Next.js static export with TypeScript. Charts are HTML/CSS and React-drawn SVG, ported from the approved preview | Observable Plot, D3 and Tailwind, as planned | The preview Hrush approved was hand-built SVG and CSS. Porting it kept the look he signed off, removed three dependencies and kept every chart a few lines of readable code. Tailwind was dropped because no page used its classes |
| Deployment | Local only | Vercel and Render now | Needs a GitHub remote, two accounts and a check of Tiingo's redistribution terms, all Hrush's decisions |

## What was built

- **`plab/export.py`** (`make export`): nine page files in `web/public/data/` (about 270 KB in all). Guards:
  - `check_close` checks each exported figure against its report;
  - `check_no_prices` fails if any key is a vendor price column (`APP_FORBIDDEN_COLUMNS`);
  - drawdown and growth are sampled weekly (`APP_DRAWDOWN_SAMPLE`), as returns and NAV ratios, never prices.
- **`api/main.py`** (`make api`): `POST /ask` and `GET /health`.
  - The key is read server-side and never appears in a response or an error. A model failure returns a generic 502.
  - There is a sliding-window rate limit per visitor; 400, 413 and 429 replies come with `Retry-After`.
  - CORS allows only the configured origins and exposes `Retry-After`.
- **`web/`** (`make app` for development, `npm run build` for the static site), nine pages:
  - **Overview:** hero, KPIs, drawdown and growth with a crosshair, calendar-year differences, stress periods, all four strategies.
  - **Construction:** weights as small multiples with a strategy selector, the latest rebalance's explanation, the deferred-grid note.
  - **Risk room:** capital against risk shares, environment and factor contributions, the VaR backtest, the stress replay.
  - **Regimes:** growth × inflation map, month strips, asset heat table, map check, sensitivity.
  - **Attribution:** year selector driving the waterfall and its title, full-period table.
  - **Data quality:** the five planted breaks, the clean-file control, every check's status.
  - **Ask the portfolio:** stored answers labelled as stored, citation chips that open the tool call and the matched fields, a live question box with clear 429, 413 and offline messages.
  - **Evaluation:** run 4's results, every run, failures, and faithfulness labelled with the run it was rated on.
  - **Principles:** P1–P12 and the change log.
- **On every page:** a trust footer (snapshot, price date, "not live returns", method), a table view under each chart, light and dark mode from the validated palette, and a hover or tap tooltip.

## Evaluation run 4

Run `20261220-194347-79258d0` after the meaning fix, $0.14:

| | Run 3 | Run 4 |
| --- | --- | --- |
| Pass rate | 94.4% | 94.4% |
| Unsupported numbers, first draft | 7.8% | 11.4% |
| Unsupported numbers, final answer | 0.6% | 1.1% |
| Verdict accuracy | 97.8% | 100% |
| Refusal accuracy | 100% | 93.3% |

The meaning fix did not raise the pass rate. Refusal accuracy fell, which tripped the regression check (`make eval` exited 1). The five failures:

- a trailing-year figure given for "since the back-test began";
- −1.60 "points" for an effect of −1.5994;
- an uncited 20.3bp;
- an advice question declined, but with a hypothetical gold what-if run anyway;
- a raw decimal in a short-sale answer.

Faithfulness was not re-rated for run 4. The Evaluation page shows run 3's model-rated 3.9 and names that run. Whether to rate run 4 is Hrush's decision.

## Tests

- `tests/test_export.py`, 22 tests:
  - every page is stamped with the snapshot;
  - headline figures equal the reports;
  - display series agree with published figures;
  - every number in a title is in its facts;
  - titles use display names, not code keys;
  - no vendor price is exported;
  - the lede's comparison words follow the numbers;
  - drawdown markers are the configured stress periods;
  - the regression and faithfulness notes come from the run's own check and name their rater and run.
  - figures a page shows (year differences, month counts) are exported, not computed in the page.
- `tests/test_api.py`, 11 tests with a scripted model:
  - the response fields;
  - refusals before the model is called;
  - the rate limit and its window;
  - errors never reveal the key;
  - every answer is logged;
  - CORS origins;
  - `Retry-After` is readable from a browser page;
  - idle visitors are forgotten, so the limiter's memory stays bounded.
- `web/lib/format.test.ts`: 6 Vitest tests for number formatting.
- `web/e2e/pages.spec.ts`, 100 Playwright tests against the production build, at 1280px and 375px. For every page:
  - it loads within the budget read from `APP_PAGE_BUDGET_SECONDS`, with no console errors;
  - the trust footer shows the snapshot and date;
  - it never scrolls sideways;
  - it passes axe WCAG 2 AA checks in light and dark mode.

  Plus the interactions: navigation state, year selector, citation chips, offline and rate-limit messages.
- `make check`: 461 passed, coverage 97%. Lighthouse (mobile, Overview): Accessibility, Best Practices and SEO 100.

## What went wrong

- **Typed claims.** The first drafts of the Construction and Risk pages had headings that stated findings typed by hand ("Real rates are the largest source of risk"). They were true, but not from the export. They were replaced with neutral headings; findings stay in export-written titles.
- **Raw code keys.** A risk title read "a replay of inflation_2022". A test now fails any title with a code key, and the export maps scenarios to display names.
- **Hidden header.** `Retry-After` would have been invisible to the page: it is not a CORS-safelisted header. Writing the browser test exposed this; the API now exposes it, with a test.
- **Contrast.** axe failed the regime map's axis labels, which were set in the series colours. Labels now use text ink with a coloured bar. Scrollable tables were not keyboard-reachable; they now take focus and a name.
- **Unexplained difference.** The regime heat table counts 57 months where the map counts 56. Both are right: the strategy has no return in its first month. The page now says so.
- **Flattened panels.** One shared scale from −103% to 100% flattened every weights panel. Risky ETFs now share a scale; BIL (borrowing) has its own, labelled.

## Principles review

The `principles-reviewer` (run as a general-purpose agent on Sonnet, from its definition file) found no critical issues and four important ones. All were fixed test-first except one, which was a false alarm:

- **Typed directions.** The Overview lede's directions ("lost less in 2008", "trailed over the whole period") were typed in the page. The export now writes the sentence, choosing each word from the sign of the gap (`export.compare`).
- **Page-side regression note.** The Evaluation page computed its own regression note. It now shows the run's own regression check (`summary["regression"]`) and its baseline, or says there was none.
- **Hard-coded rater.** The faithfulness caveat named the rater in page text. The export writes it from the rating sheet's rater column.
- **Grid label (false alarm).** The reviewer found no label for the deferred grid; it searched for "defer", while the Construction page says "not built yet".
- **Smaller fixes.** Expected-shortfall levels and the factor count now come from the risk settings. Drawdown markers come from `config.STRESS_PERIODS`. Idle visitors are evicted from the rate limiter. The rate-limit wording follows the configured window. The Ask page says live questions are saved on the server.
- **Deferred to deployment** (in `docs/HANDOFF.md`): proxy headers, the deployed origin, `NEXT_PUBLIC_API_URL`, and concurrency of the shared analyst.

The review also led to a broken link being found: the trust footer pointed to `docs/METHODOLOGY.md`, which does not exist. It now points to `METHODOLOGY.md`, which does.

## Not done

- The construction sensitivity grid (see Decisions).
- Deployment: needs a GitHub remote, Vercel and Render accounts, and a check of Tiingo's terms before anything derived from Tiingo prices is published.
- Lighthouse was run on one page; Playwright covers all nine.
