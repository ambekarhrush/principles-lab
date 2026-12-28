# How the headlines were labelled

*28 December 2026 · 640 headlines from GDELT, 7 to 18 December 2026 · AI-labelled under published rules*

The labels are what the headline reader is scored against (P12). They are the judgement of Claude agents applying [the rulebook](../../agent/reading_rules.md). They are not facts, and no person has checked them.

1. **Two labellers.** One Claude Opus and one Claude Sonnet agent for each batch of 160, eight agents in all. Each judged every headline from its words. None saw DeepSeek's readings, the other labels, the group a headline was drawn from, or which half it belonged to.
2. **A third settled the differences.** The two gave the same label to 606 of 640. A Claude Opus agent settled the other 34 from the rulebook. It was not told which labeller had said what.
3. **A second look at ten more.** At least two labellers said they had used an index's level from memory to size a move given only in points. The rulebook allows only the headline's words. So the third agent also looked at the ten listed headlines of that kind on which the two had agreed. It changed one, `f92c118d9caa`, from severity 1 to 2.
4. **Frozen.** Labels were committed before the reader ran on any of these headlines, and are not changed afterwards.

## Where the rulebook was unclear

The third agent had to choose a convention where the rulebook has none. Another careful reader could choose differently.

| Gap | What was done |
| --- | --- |
| A move given only in index points | Judged by the verb: plunge, tank, slump, tumble and dive are 2; fall, drop, shed, slip and sink are 1 |
| Size bands for one company | The bands are for US shares as a whole, so a large move in one company is 2, not 3 |
| "AI stocks" as a group | `technology` |
| Routine company news | 1 if the direction is clear, otherwise 0 |
| Two markets moving by different amounts | The severity of the one the headline leads with |
| Futures pointing to an open | A preview: 0 |

## Files

`sample.json` has the files drawn and the size of each group. `labellers-*.jsonl` has what each labeller said, and `labels-*.jsonl` the final labels. All are by story number. The wording of real headlines is not published.
