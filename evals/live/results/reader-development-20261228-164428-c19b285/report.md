# Headline reader: development half, 2026-12-28

**This is the development half, not the final result.** The final result comes from the held-out half.
The model listed **76%** of important headlines (severity 2 or 3), 95% range 41% to 100%. Behind it: 10, 10, 10 of 12 over the repeats. As some stand for many more stories than others, they tell us as much as about 8 equally weighted headlines.
The headlines are AI-labelled under published rules.
It scored higher than the keyword baseline on F1 (+6.1 points, 95% range -2.7 to +15.6), but the range includes zero: the difference is within the noise.
Thinking on changed F1 by +12.1 points (95% range +2.2 to +23.5). The range does not include zero.

| Metric | Model | Keyword baseline | Thinking on | Behind it |
| --- | --- | --- | --- | --- |
| Important headlines listed | 76% (41% to 100%) | 57% (17% to 87%) | 100% (67% to 100%) | model 10, 10, 10 of 12; keyword 6 of 12; thinking 12 of 12 important |
| Important headlines rated important | 52% (20% to 95%) | 57% (17% to 87%) | 81% (45% to 100%) | model 8, 8, 8 of 12; keyword 6 of 12; thinking 11 of 12 important |
| Precision | 63% (46% to 80%) | 61% (42% to 80%) | 79% (61% to 95%) | model 40 of 56, 38 of 52, 40 of 57; keyword 29 of 43; thinking 43 of 48 listed by the reader |
| Recall | 67% (49% to 85%) | 57% (39% to 75%) | 76% (58% to 93%) | model 40, 38, 40 of 49; keyword 29 of 49; thinking 43 of 49 labelled as listed |
| F1 | 65% (51% to 78%) | 59% (43% to 73%) | 77% (64% to 89%) | model 40 of 65, 38 of 63, 40 of 66; keyword 29 of 63; thinking 43 of 54 listed by either |
| Same market and direction | 69% (49% to 87%) | 71% (47% to 89%) | 90% (73% to 97%) | model 28 of 40, 28 of 38, 30 of 40; keyword 20 of 29; thinking 36 of 43 listed by both |
| Same severity | 39% (25% to 54%) | 39% (25% to 55%) | 52% (35% to 70%) | model 30 of 65, 29 of 63, 31 of 66; keyword 28 of 63; thinking 37 of 54 listed by either |
| Severity within one | 85% (71% to 96%) | 88% (74% to 97%) | 92% (79% to 100%) | model 59 of 65, 57 of 63, 59 of 66; keyword 56 of 63; thinking 52 of 54 listed by either |

200 headlines were read, standing for 1,087 stories. 49 were labelled severity 1 or more, and 12 of those 2 or 3. Percentages are weighted back to all stories read, so they differ from the counts beside them. The model's figures are the average of 3 repeats. Each percentage except F1 has the wider of two ranges: one from redrawing the headlines at random, one from a standard formula for small counts.

Refused: model 0 of 600 (0 on headlines labelled severity 0); thinking 0 of 200 (0 on headlines labelled severity 0). A refusal counts as not listed, so on a headline labelled severity 0 it does no harm to the scores above.

## What the free filter dropped

| Group dropped | Titles | Labelled | Listable found | Listable lost (estimate) | Important found | Important lost (estimate) |
| --- | --- | --- | --- | --- | --- | --- |
| far | 22,459 | 50 | 1 | 449 (0 to 1,348) | 0 | 0 (at most 1,348) |
| near miss | 2,120 | 50 | 3 | 127 (0 to 297) | 1 | 42 (0 to 127) |
| over cap | 414 | 20 | 0 | 0 (at most 62) | 0 | 0 (at most 62) |

The dropped groups count titles. The headlines kept are stories: copies with nearly the same title were merged. The filter is therefore probably a little better than shown.

- The filter kept 23% of listable headlines (95% range 3% to 81%): about 174 stories kept and 576 titles lost, at most 1,622 lost. Behind it: 49 labelled among those kept, 4 among those dropped.
- The filter kept 49% of important headlines (95% range 1% to 100%): about 41 stories kept and 42 titles lost, at most 1,475 lost. Behind it: 12 labelled among those kept, 1 among those dropped.

## Repeats

The same severity, markets and directions in every repeat:

- all headlines read: 97% (93% to 99%), 189 of 200. Most are severity 0 each time, which flatters this figure.
- headlines listed at least once: 83% (68% to 94%), 47 of 58

Lowest and highest repeat: important headlines listed 76% to 76%; important headlines rated important 52% to 52%; precision 62% to 65%; recall 64% to 69%; F1 64% to 66%; same market and direction 66% to 72%; same severity 37% to 39%; severity within one 84% to 87%.

## How far the labellers agreed

Before the third agent settled the differences, the two agreed on:

- severity: 97% (310 of 320)
- listed or not: 97% (311 of 320)
- market and direction, where both listed it: 90% (43 of 48)
- listed or not, beyond chance (Cohen's kappa; 1 is perfect, 0 is chance): 0.90

The third agent settled 17 headlines. On 2 of them the two had agreed: those were given a second look, for the reason in [labelling.md](../../labelling.md).

A reader cannot be expected to agree with the labels more than the labellers agreed with each other.

## Cost, time and refusals

| | Headlines read | Requests | Refused | Failed | Cost | Per 1,000 | Median time | Slowest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Thinking off | 600 | 601 | 0 | 0 | $0.067 | $0.11 | 0.7s | 1.7s |
| Thinking on | 200 | 200 | 0 | 0 | $0.099 | $0.49 | 1.3s | 14.4s |

Time is per headline, a second try included, with 32 requests at once. Prices are the peak prices of 2026-12-20. A refused reading counts as not listed.
Right market, opposite direction: model 0, 0, 0; keyword 2; thinking 0.

## Limits

- The labels are the judgement of AI agents, not proof of what is correct.
- Important headlines are rare, so a few of them decide the first metric. Read the range, not only the percentage.
- F1 and the F1 differences are not proportions of headlines, so their ranges come from the redraws alone. With few headlines, those are probably too narrow.
- A range covers the draw of headlines within these files. It does not cover other weeks, or mistakes in the labels.
- A group with no labelled example adds nothing to a range, except in the filter's table, where its worst case is included.
- All companies we have not modelled count as one market, "other". Naming the wrong one can therefore count as a match, which slightly flatters "same market and direction".
- Titles stay private, so others can repeat the scoring but not the reading.

Rules: [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result). Model `deepseek-flash`, rulebook `b191ebdb6a38`, commit `c19b285`, labels `92f8642419d42516`, sample `1f86039030b0de62`.
