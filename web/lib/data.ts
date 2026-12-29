// Reads the page files that plab/export.py writes (web/public/data/<page>.json) at build time.
// Pages never compute a headline number: titles and figures come from the export (P10).
import { readFileSync } from "node:fs";
import { join } from "node:path";

export type Meta = {
  snapshot: string;
  as_of: string;
  names: Record<string, string>;
  scenarios: Record<string, string>;
  methodology: string;
};
export type Chart = { title: string; facts: Record<string, string> };
export type Series = { dates: string[]; series: Record<string, number[]> } & Chart;
export type Bar = { key: string; value: number };
export type Perf = {
  cagr: number; volatility: number; sharpe: number; sortino: number; max_drawdown: number;
  drawdown_peak: string; drawdown_trough: string; drawdown_recovery: string | null;
  total_return: number; calmar: number; hit_rate: number;
};
export type Call = {
  id: string; tool: string; inputs: Record<string, unknown>; result?: unknown; error?: string | null;
};
export type Answer = {
  id?: string; category?: string; kind?: string; passed?: boolean; repeat?: number; numbers_traced?: number;
  question: string; text: string; verdict: string | null;
  status: string; matched: [string, string, string][]; calls: Call[]; run?: string;
  snapshot_hash?: string; issues?: string[];
};

export type Question = { id: string; category: string; question: string; answers: Answer[] };

export type Overview = {
  meta: Meta; hero: Chart;
  lede: Chart;
  events: { label: string; date: string }[];
  performance: Record<string, Perf>;
  drawdown: Series; growth: Series;
  calendar_years: Record<string, Record<string, number>>;
  year_differences: Record<string, number>;
  years_chart: Chart;
  stress: Record<string, Record<string, { return: number; max_drawdown: number }>>;
  stress_chart: Chart;
  stress_periods: Record<string, [string, string]>;
};
type StrategyStats = {
  mean_expected_vol: number; mean_gross: number; mean_cash: number; months_cap_binding: number;
  mean_monthly_turnover: number; months_with_note: number;
};
type Latest = {
  date: string; expected_vol: number; gross: number; cash: number; cap_binding: boolean;
  environment_risk: string | null; top_risk: string | null; largest_changes: string | null;
  turnover: number; note: string | null;
};
export type Construction = {
  meta: Meta; headline: Chart;
  strategies: Record<string, StrategyStats>;
  weights: Record<string, { dates: string[]; assets: string[]; rows: number[][] }>;
  latest: Record<string, Latest>;
  environments: Record<string, unknown>;
  vol_target: number; gross_cap: number; first_held: Record<string, string>;
};
type VarTest = { rate: number; exceptions: number; days: number; passes: boolean; kupiec_p: number };
type RiskLatest = {
  date: string; volatility: number; volatility_ewma: number; gross: number; cash: number;
  var: Record<string, number>; es975: number; es990: number;
  capital_share: Record<string, number>; risk_share: Record<string, number>;
  by_environment: Record<string, number>; by_factor: Record<string, number>;
  factor_exposure: Record<string, number>;
};
export type Risk = {
  meta: Meta; headline: Chart; environment_chart: Chart; var_chart: Chart; stress_chart: Chart;
  latest: Record<string, RiskLatest>;
  var_backtest: Record<string, Record<string, VarTest>>;
  stress: Record<string, Record<string, number>>;
  settings: { var_confidence: number; es_confidences: number[]; ewma_lambda: number;
    significance: number; factor_window_weeks: number };
};
type RegimeRow = { months: number } & Record<string, number | null>;
export type Regimes = {
  meta: Meta; headline: Chart; axis_chart: Chart;
  by_regime: Record<string, RegimeRow>;
  asset_returns: Record<string, string | number>[];
  axis_check: { asset: string; environment: string; opposite: string; in_environment: number;
    in_opposite: number; difference: number; holds: boolean }[];
  sensitivity: Record<string, Record<string, { months_compared: number; share_agreeing: number }>>;
  months_by_regime: Record<string, number>;
  timeline: { month: string; regime: string | null }[];
  months_labelled: number; months_with_returns: number;
};
type Attr = {
  return: number; benchmark: number; active: number; segments: Record<string, number>;
  effects: Record<string, number>; financing: number; trading_costs: number;
};
export type AttrYear = Chart & {
  start: string; end: string; return: number; benchmark: number; active: number;
  segments: Record<string, number>; financing_costs: number; bars: Bar[];
};
export type Attribution = {
  meta: Meta; headline: Chart;
  year_2022: Chart & { active: number; bars: Bar[] };
  full_period: Record<string, Attr>;
  years: Record<string, AttrYear>;
};
export type Break = {
  break_id: string; ticker: string; first: string; last: string; days: string; check: string;
  kind: string; cause: string; evidence: string; materiality_bp: string; material: string;
  action: string;
};
export type Quality = {
  meta: Meta; headline: Chart; clean_chart: Chart; synthetic: boolean;
  score: { planted: number; detected: number; classified: number; false_alarms: number };
  scenarios: { count: number; passed: number; false_alarms: number; failed_seeds: unknown[] };
  window: { first: string; last: string; days: number; positions: number; ex_dates: number;
    real_splits: number };
  breaks: Break[];
  clean: { window_breaks: number;
    full_period: Record<string, { days: number; positions: number; breaks: number }> };
  status: { check: string; status: string; detail: string }[];
};
type Metrics = {
  answers: number; pass_rate: number; numeric_accuracy: number; field_match_rate: number;
  unsupported_first: number; unsupported_final: number; tool_selection: number;
  refusal_accuracy: number; false_refusals: number; verdict_accuracy: number;
  keyword_agreement: number; median_tokens: number; median_seconds: number; median_cost: number;
  model_errors: number; total_cost: number; by_category: Record<string, number>;
};
export type Evaluation = {
  meta: Meta; headline: Chart; history_chart: Chart;
  run: { id: string; started: string; commit: string; dirty: boolean; model: string;
    repeats: number; questions: number };
  metrics: Metrics;
  by_repeat: Metrics[];
  history: { id: string; commit: string; pass_rate: number; unsupported_first: number;
    unsupported_final: number; verdict_accuracy: number | null; refusal_accuracy: number;
    total_cost: number; answers: number }[];
  failures: { id: string; repeat: number; category: string; kind: string; status: string;
    verdict: string | null; verdict_ok: boolean }[];
  regression: string[]; regression_note: string; faithfulness_note: string;
  faithfulness: { run: string; mean: number; ratings: number[]; label: string; rater: string;
    items: { id: string; repeat: string; rating: number; note: string }[] } | null;
};
export type Principles = {
  meta: Meta; headline: Chart;
  principles: { id: string; title: string; rule: string; because: string; status: string }[];
  changes: { version: string; date: string; change: string }[];
};
export type Ask = {
  meta: Meta; questions: Question[]; question_count: number; run: string; total: number; passed: number;
  repeats: number; max_chars: number; rate_limit: number;
  rate_window_seconds: number;
};

export type BriefItem = {
  date: string; snapshot: string; status: "verified" | "facts_only" | "no_brief"; headline: string;
  numbers_traced: number;
  text: string; reason: string; data: { as_of?: string; passed?: boolean; checks_not_run?: string[] };
  calls?: Call[]; matched?: [string, string, string][]; model?: string; cost?: number;
  correction: { date: string; text: string } | null;
};

export type Brief = {
  meta: Meta; briefs: BriefItem[];
  runs: { total: number; by_status: Record<string, number>; by_trigger: Record<string, number>; scheduled: number; first: string | null; last: string | null;
    cost_usd: number; schedule: string; max_words: number };
};

export type Report = {
  meta: Meta;
  example: { id: string; question: string; text: string; repeat: number; matched: [string, string, string][];
    tools: string[]; run: string; passed_repeats: number; repeats: number };
};

type Pages = {
  overview: Overview; construction: Construction; risk: Risk; regimes: Regimes;
  attribution: Attribution; quality: Quality; evaluation: Evaluation; principles: Principles;
  ask: Ask; brief: Brief; report: Report; engineering: Engineering; home: Home; dashboard: Dashboard; summary: Summary;
};

/** The home page: one real retried answer to replay, and where to read more. */
export type Home = {
  meta: Meta;
  replay: { run: string; id: string; repeat: number; question: string;
    calls: { id: string; tool: string; inputs: Record<string, unknown> }[];
    first_issues: { number: string; reason: string; sentence: string }[];
    text: string; verdict: string | null; status: string; numbers_traced: number; passed: boolean;
    model: string | null };
  links: { repo: string; engineering_note: string; research_note: string };
  headline: Chart; refusal_accuracy: number;
};

type Rate = { value: number; range: [number, number] };
/** The page about the live dashboard: every scored run, the headline reader and one real mistake. */
export type Dashboard = {
  meta: Meta; headline: Chart;
  runs: { id: string; set: "first" | "later"; before: string; started: string; commit: string; model: string;
    questions: number; repeats: number; answers: number; code: number; sound: number; both: number;
    rate: number; range: [number, number]; judge: string; median_seconds: number; median_cost: number }[];
  reader: { id: string; headlines: number; important: number; model: Rate; keyword: Rate; kept: Rate; kept_important: Rate };
  mistake: { run: string; id: string; question: string; verdict: string; sentence: string; why: string };
  holdings: number; classes: number; invented: number; tools: number; shock_years: number;
};

export type Summary = {
  meta: Meta;
  news: { date: string; found: number; read: number; could_move: number; seconds: number; cost: number; workers: number };
  desk: { tool_rounds: number; seconds: number; retries: number };
  agent_runs: number;
};

type Ranking = { recall: number; mrr: number };
export type Engineering = {
  meta: Meta;
  retrieval: { methods: { keyword: Ranking; meaning: Ranking; fused: Ranking }; k: number; count: number;
    passages: number; model: string; fusion_beats_both_on_recall: boolean; title: string };
  tools: string[];
  golden: { questions: number; categories: number; repeats: number };
  tokens: { run: string; cache_hit: number; cache_miss: number; output: number; hit_share: number;
    cost: number; cost_uncached: number; prices: Record<string, number>; price_date: string;
    previous_run?: string; searched_other?: number; other_answers?: number;
    median_shared?: number; median_shared_before?: number };
  settings: { model: string; reasoning: string; max_tool_rounds: number; retries: number;
    max_tokens: number; spike_factor: number; max_drop: number; max_unsupported_rise: number;
    rrf_k: number; chunk_words: number; context_min_shared: number; brief_max_cost: number;
    etfs: number; cash: string; macro_series: number; vintage_series: number; strategies: number;
    llm_host: string; llm_timeout: number; http_timeout: number; brief_cron: string;
    embed_model: string; ask_rate_limit: number; ask_max_chars: number };
  desk: { nav: number; methods: number; file_minutes: number; similar: number; same: number; per_file: number;
    workers: number; half_life_hours: number; tool_rounds: number; seconds: number; quote_words: number };
  build: { as_of: string; source: string; tool_calls: number; shell: number; edits: number;
    files_written: number; reads: number; subagents: number; reviews: number; judges: number;
    web_fetch_agents: number; mcp_browser: number; mcp_browser_screenshots: number; mcp_artifacts: number;
    plans_approved: number; questions_asked: number; web_searches: number; deferred_tool_loads: number;
    self_paced_waits: number; skills: number };
};

const DIR = join(process.cwd(), "public", "data");

/** One page's data, read at build time from the export. */
export function load<K extends keyof Pages>(page: K): Pages[K] {
  return JSON.parse(readFileSync(join(DIR, `${page}.json`), "utf8")) as Pages[K];
}
