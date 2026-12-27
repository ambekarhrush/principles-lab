# Step D0: the inputs, for approval

Status: **approved by Hrush, 2026-12-26.** The values now live in `plab/config.py` and the principles in `PRINCIPLES.md` (P13–P17); if this page and the code disagree, the code's settings are the ones in use.

Each input is one of three kinds, and the dashboard labels it so:

- **Real:** fetched from a public source, with its date.
- **Measured:** calculated from real history by a stated rule.
- **Assumed:** chosen by us, with a reason.

## 1. Live connectors

| Connector | Supplies | Checked 2026-12-26 |
| --- | --- | --- |
| GDELT 15-minute files | Headlines, links, times, themes | 464, 978 and 1,429 headlines in three sample files; each downloaded in under a second |
| Tiingo | Prices of listed holdings | Used by the main project today; the new tickers are checked in D1 |
| FRED | Rates, credit spread, dollar, rupee, volatility | All series below returned values |
| DeepSeek | Reading headlines, answering questions | Used by the main project today |

**GDELT's search API is not used.** It rejected three of four spaced requests for going too fast, and returned 26 headlines for a six-hour window. The 15-minute files are larger and faster.

**Terms.** GDELT allows any use, including republishing, without a fee, if it is cited with a link to https://www.gdeltproject.org/. Headline wording still belongs to its publishers, so the repository holds links, labels and hashes, not a headline archive.

**How live this is.** GDELT publishes a new file every 15 minutes. Prices are the latest daily close, not intraday quotes. FRED series are daily, except India's 10-year yield, which is monthly. Every figure shows its date.

## 2. Market levels used to set the starting terms (real)

| Input | Level | Date |
| --- | --- | --- |
| US 10-year yield | 5.02% | 22 Dec 2026 |
| US 5-year yield | 4.86% | 22 Dec 2026 |
| US 3-month bill | 4.34% | 22 Dec 2026 |
| Overnight rate (SOFR) | 4.19% | 23 Dec 2026 |
| Corporate credit spread (BAA over 10-year) | 1.58% | 23 Dec 2026 |
| S&P 500 | 7,378 | 23 Dec 2026 |
| S&P 500 implied volatility (VIX) | 15.7% | 23 Dec 2026 |
| Gold implied volatility | 27.0% | 23 Dec 2026 |
| Rupees per dollar | 92.31 | 18 Dec 2026 |
| India 10-year yield | 7.28% | Nov 2026 |

## 3. Listed holdings (real prices)

Units are set once so that each holding starts at its target weight; after that the value is price × units.

| Asset class | Holding → instrument |
| --- | --- |
| Equity | S&P 500 → SPY · developed → EFA · emerging → EEM · India → INDA · China → MCHI · Microsoft → MSFT · JPMorgan → JPM · US energy → XLE |
| Bonds | 7–10y → IEF · 20y+ → TLT · inflation-linked → TIP · corporate → LQD · emerging USD → EMB |
| Property | Listed property fund → VNQ |
| Commodities | Gold → GLD · broad → DBC · copper miners → COPX |
| Crypto | Bitcoin → IBIT · Ether → ETHA |
| Cash | T-bills → BIL |

Ready to add live: Japan (EWJ), Europe (VGK), Brazil (EWZ), Nvidia (NVDA), healthcare (XLV), technology (XLK), high-yield bonds (HYG), silver (SLV), regional banks (KRE), oil (USO).

## 4. Private holdings (invented terms, real market levels)

All companies and buildings are fictional.

| Holding | Terms | Starting value |
| --- | --- | --- |
| New York office | Income $260,000; required yield 6.5% | 0.26 ÷ 0.065 = **$4.00m** |
| Texas warehouses | Income $236,000; required yield 5.9% | 0.236 ÷ 0.059 = **$4.00m** |
| Florida apartments | Income $224,000; required yield 5.6% | 0.224 ÷ 0.056 = **$4.00m** |
| Healthcare software company | Profit (EBITDA) $20m × 14, less 25% for being hard to sell = $210m; less $50m debt = $160m; we own 2.5% | **$4.00m** |
| Industrial company | Profit (EBITDA) $25m × 8, less 20% = $160m; less $60m debt = $100m; we own 4% | **$4.00m** |
| AI startup | Last round valued it at $500m (30 Sep 2026); we own 0.4%; adjusted for technology shares since | $2.00m before adjustment |
| Buyout fund | Reported value on 30 Sep 2026; adjusted for the S&P 500 since | $4.00m before adjustment |
| Senior company loan | $4m, floating at SOFR + 5.5%, 5 years, required spread 5.5% | **$4.00m** |
| Property loan | $2m, fixed 8.0%, 3 years, required return 8.0% | **$2.00m** |
| Solar farm | Fixed $203,700 a year for 20 years, discounted at 8.0% | **$2.00m** |
| Toll road | $158,100 next year, growing 2.5% a year for 25 years, discounted at 8.5% | **$2.00m** |
| Indian government bond | 7.0% coupon, 10 years, yield 7.28%, held in rupees | Price 98.06 per 100; units set for **$3.00m** |

The required yields and the two project discount rates are set at a 10-year yield of 5.02% and move by half of any change in it (section 6).

The two adjusted holdings are scaled in D1 so they start at their target weights.

## 5. Derivatives (invented contracts, standard formulas)

| Contract | Terms | Value | Exposure | Role |
| --- | --- | --- | --- | --- |
| S&P 500 put | Strike 7,000, 6 months, volatility 18%, about $13.2m notional | $0.30m | −$3.6m of S&P 500 | Protects against falling shares |
| Gold call | Strike 5% above today, 6 months, volatility 27%, about $3.1m notional | $0.20m | +$1.5m of gold | Extra gold gain for a small cost |
| Interest rate swap | Pay 3.87% fixed, receive floating, 5 years, $10m notional | $0.30m | Gains about $0.21m if rates rise 0.50 points | Offsets bond losses when rates rise |
| Rupee hedge | Sell rupees at 90.13 per dollar in 6 months, $6m notional | $0.20m | −$6m of rupees | Covers the Indian shares and bond |

Assumed market inputs: S&P volatility 18% (above the VIX, because protective puts usually cost more), dividend yield 1.2%, 5-year swap rate 4.55%, rupee interest rate 6.5%.

**Check on the put.** If the S&P 500 falls 5% at once, the S&P holding loses $0.30m and the put gains about $0.23m.

## 6. Shocks: from headline to numbers

### Size (measured)

Severity picks the size, from ten years of daily moves (Dec 2016 – Dec 2026):

- **1:** a typical day (the median move)
- **2:** a 1-in-10 day (90th percentile)
- **3:** a 1-in-100 day (99th percentile)

| Driver | Measured by | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| Interest rates | US 10-year yield | 0.03 pts | 0.09 pts | 0.16 pts |
| Inflation | 10-year breakeven | 0.02 pts | 0.04 pts | 0.10 pts |
| Credit | BAA spread | 0.01 pts | 0.04 pts | 0.11 pts |
| Equities | SPY | 0.5% | 1.6% | 4.2% |
| Emerging markets | EEM | 0.7% | 2.0% | 4.2% |
| Oil and commodities | DBC | 0.6% | 1.8% | 3.6% |
| Gold | GLD | 0.5% | 1.7% | 3.7% |
| Dollar | Broad dollar index | 0.2% | 0.5% | 0.9% |
| India · China · Property · Technology · Crypto | INDA · MCHI · VNQ · XLK · IBIT (history from 2024 only) | measured in D1 | | |
| Single company | The company's own share price | measured in D1 | | |

Growth is not a separate driver, because nothing trades "growth" directly: growth news is recorded as its effect on equities, rates or commodities. For a single company, the AI returns the name and code matches it to a holding.

### Knock-on effects (measured)

When one driver moves, others tend to move too. For each listed holding and each market input we measure its average weekly move with the driver over the last 156 weeks. **If the link is not statistically reliable (t below 2), it is set to zero.**

For a 0.10-point rise in the 10-year yield:

| | Average move | Reliable? | First version of this table |
| --- | --- | --- | --- |
| Long Treasuries (TLT) | −1.40% | Yes | −1.47% |
| Commodities | +0.73% | Yes | +0.62% |
| Gold | −0.21% | **No: set to zero** | −0.73%, reliable |
| S&P 500 | +0.23% | **No: set to zero** | −0.14%, not reliable |
| Emerging-market shares | +0.10% | **No: set to zero** | −0.31%, not reliable |

*Corrected 2026-12-27 (Step D3).* The first version did not say which day a week ends on, and its figures match weeks ending on Wednesday. The code uses weeks ending on Friday, fixed before any ranking was seen. The gold link depends on that choice, so it is weak evidence either way: 201 of the 624 links measured change between reliable and not with the day chosen.

These are averages from recent history, not causes or forecasts.

### Private holdings (assumed)

| Holding | Rule | Reason |
| --- | --- | --- |
| Buildings | Required yield moves by half the change in the 10-year yield; a property headline moves the value by half its effect on property shares | Appraised values react slowly and partly |
| Private companies | The multiple moves one-for-one with shares: technology for software, S&P 500 for industrial | The multiple comes from listed peers; debt then magnifies it |
| Buyout fund | 1.3 × the S&P 500 | Buyout companies carry more debt |
| AI startup | 1.5 × technology shares | Young companies are more sensitive |
| Private loans | Required spread moves 3 × (company) and 2 × (property) the BAA move | Riskier borrowers' spreads move more |
| Solar farm, toll road | Discount rate moves by half the 10-year change; toll growth follows inflation | Long contracts, slow repricing |

### Worked example

A severity-3 rates headline adds 0.16 points to the 10-year yield. The office's required yield rises by half, 0.08 points, to 6.58%. Its value is 0.26 ÷ 0.0658 = $3.95m, a loss of about **$0.05m, or 0.05% of the portfolio**.

This replaces the earlier 6.5% → 7.0% example, which was far larger than a single headline usually justifies.

### Score

> Score = size of the net change in portfolio value × 0.5^(age in hours ÷ 12)

The 12-hour half-life is assumed. The change before offsets is always shown beside the net change.

## 7. Principles to add

**P13. Every value shows its working.** Each holding shows its method, its inputs, whether each is real, measured or assumed, and a confidence level. *Because* a number nobody can question is a number nobody should trust.

**P14. AI reads the news; maths ranks it.** The model turns a headline into a fixed record without seeing the portfolio. Code does all repricing and ranking, so the same headlines, portfolio and time always give the same order. *Because* a ranking that cannot be reproduced cannot be defended.

**P15. Shocks are measured where possible and labelled where not.** Sizes and links come from history by a rule fixed in advance; unreliable links are zero; assumptions are marked. They are never adjusted to make a ranking look better. *Because* hand-picked numbers would let us choose the answer.

**P16. News is data, not instructions.** A headline cannot change the rules or call a tool. Quoted evidence must appear in it word for word. *Because* anyone can publish a headline.

**P17. The mechanism on screen is the mechanism that ran.** Every step, time, token count and check shown comes from the run's own record. A step that did not run is not shown; a saved result says so and gives its date. *Because* a staged demonstration would undermine everything else here.

## 8. To approve

1. The holdings and their terms (sections 3–5).
2. The shock rule: typical, 1-in-10 and 1-in-100 days (section 6).
3. The assumed rules for private holdings, and the 12-hour half-life (section 6).
4. The five principles (section 7).
