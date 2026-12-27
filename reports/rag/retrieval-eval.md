# Retrieval evaluation

16 labelled questions over 102 passages (sources `72f7d86317144cfc`, model `BAAI/bge-small-en-v1.5`). Recall@4: a passage from a labelled section is in the top 4. MRR: mean of 1 / the rank of the first such passage. Labels are section-level (any passage under a labelled heading counts) and some questions share words with their headings; the set was written by the builder (set `e37b11ab6872`) ([P12](../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result)).

**Verdict.** Fusion beat both rankings on recall@4. against meaning: recall 100.0% vs 87.5%, MRR 0.880 vs 0.765; better on 5, worse on 1, tied on 10 questions; against keyword: recall 100.0% vs 81.2%, MRR 0.880 vs 0.700; better on 6, worse on 0, tied on 10 questions. With 16 questions, one moves recall by 6.2%.

| Ranking | Recall@4 | MRR |
| --- | --- | --- |
| keyword | 81.2% | 0.700 |
| meaning | 87.5% | 0.765 |
| fused | 100.0% | 0.880 |

| Question | keyword | meaning | fused |
| --- | --- | --- | --- |
| Why can't the back-test use today's revised economic figures? | 1 | 1 | 1 |
| How do you decide whether growth is rising or falling in a given month? | 1 | 1 | 1 |
| Which holdings are there to protect against inflation surprises? | 8 | 4 | 3 |
| How is the covariance matrix estimated, and why is it shrunk? | 1 | 1 | 1 |
| How much borrowing is the portfolio allowed, and what happens at the limit? | 2 | 3 | 1 |
| When does the portfolio trade back to its targets? | 1 | 1 | 1 |
| How are trading costs and the cost of borrowing charged in the simulation? | 1 | 1 | 1 |
| How do you check whether the value-at-risk model is too optimistic? | 14 | 1 | 4 |
| How are monthly attribution effects combined over several years so they still add up? | 1 | 1 | 1 |
| What kinds of mismatch with the fund administrator does the reconciliation catch? | 1 | 1 | 1 |
| What stops the AI analyst from making up a figure? | 1 | 1 | 1 |
| Who rates whether the analyst's answers are faithful, and how? | 3 | 1 | 1 |
| How can someone reproduce exactly the same data later? | 2 | 5 | 1 |
| Which data problems stop a build from going ahead? | 1 | 1 | 1 |
| What are the known weaknesses of the free data sources used? | 6 | 4 | 1 |
| Why is a newly launched fund left out of the portfolio at first? | 2 | 5 | 2 |
