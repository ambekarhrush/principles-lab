# Handoff from planning (Claude chat, 17–19 December 2026)

Context for whoever (human or agent) picks this up in Claude Code.

## Why this project exists

Hrush Ambekar is interviewing with the Dalio Family Office (via Michael Page) for an investment analytics / AI role. The posting reviewed was **Investment Associate – Analytics**, Investment Technology pillar (listed as Westport, CT; the recruiter's outreach described an Investment AI Specialist role in Abu Dhabi — location to be confirmed). The role spans multi-asset analytics, portfolio construction, risk, attribution, data validation and reconciliation, product specs and acceptance criteria, applied AI, and communication.

The project is a public, working demonstration of all of that in one product.

## What's been decided

- **Concept:** All Weather-style environment risk parity across 12 ETFs, back-tested from 2008 against 60/40, asset risk parity and mean-variance, with risk, attribution, a reconciliation demo, an AI analyst over MCP that cites every number, a published evaluation, and a daily brief.
- **Principles:** P1–P12 in `PRINCIPLES.md`; parameters in `plab/config.py`.
- **Back-test start:** 2008 (all ETFs have history; covers 2008, 2020 and 2022).
- **Showing the build:** a build journal entry per step plus `docs/build-journal/HARNESS.md`; at the end, a visual walkthrough and PDF of how the platform and the agent harness fit together.
- **Transparency:** README will state the project was built with an AI coding agent and that Hrush reviewed every step.

## Open decisions (needed before the step named)

| Decision | Needed by | Notes |
| --- | --- | --- |
| Price data provider | Step 1 | Recommendation: Tiingo free tier; check terms before publishing derived data |
| FRED API key | Step 1 | Free; store in `.env` and GitHub secrets |
| ~~Anthropic API key~~ DeepSeek API key and spend cap | Step 8 | Decided 2026-12-19: the analyst uses DeepSeek. Key in `.env` (Step 8, 2026-12-20); model `deepseek-flash` with reasoning at high effort; tool calling confirmed on 16 live questions, about $0.003 a question. Spend: decided 2026-12-20, no strict limit; the account cap is set for headroom, and token use is watched instead (`make usage` flags a day or an answer above 2× the recent median; each evaluation report compares tokens per answer with the previous run; P11, change log 0.16) |
| Hosting | Step 10 | Netlify or Vercel for the front end; Render or Fly.io for FastAPI |
| Employer outside-activity check | Before publishing | Done 2026-12-20: Hrush confirmed the outside business interest (OBI) declaration is complete |

## Supporting material (Claude docs, for Hrush)

The build spec (mirrored in `docs/BUILD_SPEC.md`), the HR round-one prep, six technical study docs (performance and attribution, risk, construction, multi-asset, data quality with Python and SQL, product and AI) and interview prep docs live in Hrush's Claude docs. The study docs' worked examples (Brinson, VaR and ES, risk contributions, risk parity, MVO sensitivity) should become regression tests.

## Next action

Open the folder in Claude Code and run `/step 1`.
