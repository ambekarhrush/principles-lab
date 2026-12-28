# Headline reader: held-out half, 2026-12-28

The model, with thinking on, listed **93%** of important headlines (severity 2 or 3), 95% range 63% to 100%. Behind it: 16, 15, 16 of 16 over the repeats. As some stand for many more stories than others, they tell us as much as about 10 equally weighted headlines.
The headlines are AI-labelled under published rules.
It beat the keyword baseline on F1 (+26.4 points, 95% range +12.4 to +40.6).
Thinking off changed F1 by -2.5 points against thinking on (95% range -10.6 to +4.3). The range includes zero, so no difference is shown.
The setting, thinking on, was chosen on [the development half](../reader-development-20261228-164428-c19b285/report.md), before the held-out half was read.

| Metric | Thinking on | Keyword baseline | Thinking off | Behind it |
| --- | --- | --- | --- | --- |
| Important headlines listed | 93% (63% to 100%) | 48% (22% to 88%) | 100% (72% to 100%) | thinking on 16, 15, 16 of 16; keyword 11 of 16; thinking off 16 of 16 important |
| Important headlines rated important | 92% (61% to 100%) | 39% (16% to 75%) | 76% (45% to 100%) | thinking on 16, 14, 16 of 16; keyword 9 of 16; thinking off 14 of 16 important |
| Precision | 91% (74% to 98%) | 59% (39% to 81%) | 93% (78% to 98%) | thinking on 48 of 53, 47 of 50, 48 of 53; keyword 35 of 48; thinking off 46 of 52 listed by the reader |
| Recall | 71% (52% to 89%) | 48% (31% to 69%) | 66% (47% to 86%) | thinking on 48, 47, 48 of 53; keyword 35 of 53; thinking off 46 of 53 labelled as listed |
| F1 | 80% (67% to 91%) | 53% (37% to 70%) | 77% (63% to 90%) | thinking on 48 of 58, 47 of 56, 48 of 58; keyword 35 of 66; thinking off 46 of 59 listed by either |
| Same market and direction | 91% (73% to 98%) | 64% (41% to 85%) | 82% (63% to 93%) | thinking on 41 of 48, 43 of 47, 43 of 48; keyword 24 of 35; thinking off 35 of 46 listed by both |
| Same severity | 57% (39% to 74%) | 29% (17% to 46%) | 53% (35% to 72%) | thinking on 44 of 58, 42 of 56, 43 of 58; keyword 31 of 66; thinking off 40 of 59 listed by either |
| Severity within one | 99% (86% to 100%) | 87% (71% to 97%) | 100% (88% to 100%) | thinking on 58 of 58, 55 of 56, 58 of 58; keyword 58 of 66; thinking off 59 of 59 listed by either |

200 headlines were read, standing for 1,058 stories. 53 were labelled severity 1 or more, and 16 of those 2 or 3. Percentages are weighted back to all stories read, so they differ from the counts beside them. The figures with thinking on are the average of 3 repeats. Each percentage except F1 has the wider of two ranges: one from redrawing the headlines at random, one from a standard formula for small counts.

Refused: thinking on 0 of 600 (0 on headlines labelled severity 0); thinking off 0 of 200 (0 on headlines labelled severity 0). A refusal counts as not listed, so on a headline labelled severity 0 it does no harm to the scores above.

## What the free filter dropped

| Group dropped | Titles | Labelled | Listable found | Listable lost (estimate) | Important found | Important lost (estimate) |
| --- | --- | --- | --- | --- | --- | --- |
| far | 19,710 | 50 | 1 | 394 (0 to 1,183) | 1 | 394 (0 to 1,183) |
| near miss | 1,982 | 50 | 2 | 79 (0 to 198) | 0 | 0 (at most 119) |
| over cap | 280 | 20 | 2 | 28 (0 to 70) | 0 | 0 (at most 42) |

The dropped groups count titles. The headlines kept are stories: copies with nearly the same title were merged. The filter is therefore probably a little better than shown.

- The filter kept 26% of listable headlines (95% range 4% to 86%): about 179 stories kept and 501 titles lost, at most 1,344 lost. Behind it: 53 labelled among those kept, 5 among those dropped.
- The filter kept 8% of important headlines (95% range under 1% to 100%): about 33 stories kept and 394 titles lost, at most 1,302 lost. Behind it: 16 labelled among those kept, 1 among those dropped.

## Repeats

The same severity, markets and directions in every repeat:

- all headlines read: 95% (89% to 98%), 184 of 200. Most are severity 0 each time, which flatters this figure.
- headlines listed at least once: 66% (47% to 84%), 39 of 55

Lowest and highest repeat: important headlines listed 80% to 100%; important headlines rated important 76% to 100%; precision 88% to 93%; recall 69% to 73%; F1 78% to 81%; same market and direction 88% to 95%; same severity 56% to 59%; severity within one 97% to 100%.

## How far the labellers agreed

Before the third agent settled the differences, the two agreed on:

- severity: 96% (307 of 320)
- listed or not: 98% (312 of 320)
- market and direction, where both listed it: 87% (46 of 53)
- listed or not, beyond chance (Cohen's kappa; 1 is perfect, 0 is chance): 0.91

The third agent settled 27 headlines. On 8 of them the two had agreed: those were given a second look, for the reason in [labelling.md](../../labelling.md).

A reader cannot be expected to agree with the labels more than the labellers agreed with each other.

## Cost, time and refusals

| | Headlines read | Requests | Refused | Failed | Cost | Per 1,000 | Median time | Slowest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Thinking on | 600 | 600 | 0 | 0 | $0.249 | $0.41 | 1.4s | 14.6s |
| Thinking off | 200 | 200 | 0 | 0 | $0.022 | $0.11 | 0.7s | 1.3s |

Time is per headline, a second try included, with 32 requests at once. Prices are the peak prices of 2026-12-20. A refused reading counts as not listed.
Right market, opposite direction: thinking on 0, 0, 0; keyword 4; thinking off 0.

## Limits

- The labels are the judgement of AI agents, not proof of what is correct.
- Important headlines are rare, so a few of them decide the first metric. Read the range, not only the percentage.
- F1 and the F1 differences are not proportions of headlines, so their ranges come from the redraws alone. With few headlines, those are probably too narrow.
- A range covers the draw of headlines within these files. It does not cover other weeks, or mistakes in the labels.
- A group with no labelled example adds nothing to a range, except in the filter's table, where its worst case is included.
- All companies we have not modelled count as one market, "other". Naming the wrong one can therefore count as a match, which slightly flatters "same market and direction".
- Titles stay private, so others can repeat the scoring but not the reading.

Rules: [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result). Model `deepseek-flash`, rulebook `856f61f5657a`, commit `6933bce`, labels `a9d488409343dc5a`, sample `cd7da96550fc03dd`.
