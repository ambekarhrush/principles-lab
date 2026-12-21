# Step 12: Document search, run 5 and the two notes

*2026-12-21 · snapshot `cf6160b6d859a91b`, as of 2026-12-18*

## Goal

Let the research agent answer questions about method ("how is expected shortfall computed?") from the project's own documents, held to the same standard as numbers: every quoted passage must exist and be cited. Then measure what that did, and write the two notes that present the project.

## Status: built and evaluated; not yet public

Everything below runs locally and is tested. Nothing is pushed: there is no GitHub remote yet, and the Tiingo terms need a decision first (see the end).

## Decisions

- **Hybrid retrieval, no vector database.** BM25 (k1 1.5, b 0.75) plus a small local embedding model (bge-small-en-v1.5 through fastembed, ONNX, no API call), fused with reciprocal rank fusion (k = 60), top 4. 88 passages fit in a NumPy array; a database would add a service and nothing measurable.
- **Chunks of at most 220 words, split on headings.** The change log is excluded: it describes old rules and would be retrieved as if current.
- **Passages are evidence only if quoted in context.** A sentence citing a passage must share at least two content words with it. The question itself is never evidence.
- **The index is stamped with a hash of its sources**, so a stale index is detected, not silently used.
- **LangChain is optional.** An adapter exposes the same twelve tools as LangChain tools; the core loop does not depend on it.
- **The agent is now called the "research agent"** in everything a reader sees (Hrush's choice). Code identifiers (`agent/analyst.py`, `ANALYST_*`) are unchanged.

## What was built

- `agent/rag.py`: chunking, BM25, embeddings, fusion, the index and its source hash; `make rag-index` rebuilds it and reruns the retrieval evaluation.
- `search_docs`, the twelfth read-only tool, with passages checked by the verifier like numbers.
- A retrieval evaluation of 16 questions with known answer passages (`reports/rag/retrieval-eval.md`).
- The LangChain adapter, tested by invoking its tools.
- Golden set version 2: 35 questions, adding a documents category.
- The evaluation report now compares runs on their shared questions when the golden set changes.
- An engineering page (`/engineering`, three printed sheets) and the research note page, printed by `make pdf` to `docs/principles-lab-agent-harness.pdf` (3 pages) and `docs/principles-lab-research-note.pdf` (5 pages). Every figure in them is read from the exported reports and `plab/config.py`.

## Results

**Retrieval** (16 questions): keyword search found the answer passage in the top 4 for 81.2%, meaning search 93.8%, fused 93.8%, with a better ranking (MRR 0.906 against 0.815 and 0.744). Fusion did not beat both on recall: against meaning search it ranked better on 4 questions, worse on 1, tied on 11. The figures move a little whenever the indexed documents change (keyword MRR was 0.713 before the redesign's principle was added); `reports/rag/retrieval-eval.md` always has the current ones.

**Evaluation run 5** (`evals/results/20261221-095758-dd408d2`, 35 questions × 3):

| | Run 4 | Run 5 |
| --- | --- | --- |
| Pass | 85 of 90 | 101 of 105 (96.2%) |
| Unsupported numbers, first draft → final | 11.4% → 1.1% | 10.7% → 0.1% |
| Out-of-scope questions declined | 93.3% | 100% |
| Cost of the run | $0.141 | $0.262 |

On the 30 questions shared with run 4, 87 of 90 passed. The documents category passed 14 of 15. The regression gate did not run, because the golden set changed; the shared-question comparison stands in for it.

Of the four failures, two are the agent's (a verdict line that said "answered" instead of "trailed 60/40"; a verdict written on the caveat line) and two are the evaluation being too strict (a correct "yes" not on the accepted list; a correctly quoted formula sharing one content word, not two). All four are listed in METHODOLOGY.md. None was fixed after the run, so the figures stand.

## What went wrong

- **Cost went up, and the harness caught it.** The agent called `search_docs` in 44 of 90 answers to questions that were not about documents. Median tokens on shared questions rose from 8,044 to 12,351 and median rounds from 2 to 3. The 2× token watch did not fire (1.54×); the run-over-run report did. The likely cause is prompt rule 6. Changing it needs Hrush's approval and a logged rerun (about $0.26); it is reported, not patched.
- **Self-referential figures.** METHODOLOGY quoted the retrieval figures, but METHODOLOGY is indexed, so every rebuild changed its own figures. It now points to the report instead.
- **A global CSS class (`.key`) turned diagram boxes into circles.** Renamed, with a geometry test.
- **The research note showed literal `**`** from an answer's markdown, and a test expected "Caveat:" where the run wrote "Caveats:". Both fixed, with tests.
- **The first engineering note read like a lesson** and left out the agent harness design and the API connections. Hrush said so; it was rewritten around what was built.

## Tests

537 Python tests pass, 97% coverage. Web: TypeScript and ESLint clean, 11 Vitest tests, Playwright browser tests including the three engineering sheets (no overflow, diagram geometry, tables).

## Principles review

The principles-reviewer reviewed the step before run 5: 5 important and 8 minor findings fixed, 14 noted without change. The changes made after run 5 (the export of token and cost figures, the two notes, the rename) were tested but not re-reviewed.

## Not done, and what Hrush needs to do

1. **Tiingo terms.** Personal plans forbid redistributing data "in any form", including on a website. The site shows derived analytics, not prices, but the terms do not address derived data. Choose: email Tiingo, publish on a derived-only judgment, or keep the repository private first.
2. **Create the GitHub repository** and choose the commit email (a GitHub noreply address, not the local machine address).
3. **Add the secrets** `FRED_API_KEY`, `PRICE_DATA_API_KEY`, `DEEPSEEK_API_KEY`, and set Pages → Source → GitHub Actions. Then the morning brief's week of unattended runs can start.
4. **Decide on prompt rule 6** and whether to spend about $0.26 on run 6.

## The site redesign (after run 5)

Hrush's verdict on the first public site: too many tabs in a row, and no sense of what it was for. It opened on the back-test, where the portfolio trailed 60/40, and the AI agent was tab 8 of 10.

- **Five sections instead of ten tabs:** Overview, Research agent, Evaluation, Portfolio, How it's built. The six analysis pages sit under Portfolio with their own row of links.
- **A new home page** that tells one story: what it is, how it works, whether it works, what it analyses, how it was built.
- **The hero replays a real answer** from run 5 (`attr-asset-2020`, repeat 2; config `HOME_REPLAY`). Its first draft said the risky assets totalled "−11.2 points", a number no tool returned; the checker sent it back and the verified answer dropped it. The export copies the record and refuses an answer that was not retried (P10, change log 0.20).
- **One light, editorial look**, matching the PDFs. The engineering and research notes now sit inside the site, with a download link.
- **Tests:** 3 new export tests, 3 new browser tests; 540 Python and 140 browser tests pass. Two class names clashed with the notes' own (`.steps`, `.final`) and pushed page 5 of the research note past its sheet; the replay's styles are now scoped to it. Scaling the A4 sheets down on phones changed how their text wrapped, so phones scroll them sideways instead.
