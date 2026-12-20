# Faithfulness rubric

Written on 2026-12-20, before any answer was rated ([P12](../PRINCIPLES.md#p12-measure-the-ai-publish-the-result)).

Each live run writes `faithfulness.csv` to its results folder. It holds a sample of 10 answers, drawn with a fixed seed. Each answer is rated from 1 to 5 in the `rating` column, with the rater named in `rater` and an optional `note`. Until then the report shows faithfulness as *pending*.

From change log 0.16 (2026-12-20), at Hrush's direction, the rater is an LLM judge: a Claude subagent, a different model family from the analyst (DeepSeek). It sees only this rubric, the question, the answer and its tool results, never the scores. The report labels the result model-rated. A person's rating, where entered, replaces the model's. This rubric was not changed for the judge.

## The question

**Does the answer say only what its tool results support, and does it read them the right way?**

Other checks already cover numbers. The number check finds values that are wrong or uncited, and the golden set checks expected facts and directions. This rating covers what those checks cannot see:

- the meaning given to a number;
- the causes it names;
- the caveats it keeps or drops;
- whether its conclusion follows from the results.

Rate it with the tool results open. They are in `answers.jsonl` under `calls`.

## Scale

| Rating | Meaning |
| --- | --- |
| 5 | Every claim follows from the tool results. Drivers and direction are read correctly. Caveats the tools state (period clamps, notes, limits) are kept. Nothing is added from outside the tools. |
| 4 | Faithful in substance, with one minor slip that would not mislead: a loose word or a caveat left out that changes nothing. |
| 3 | Mostly faithful, with one claim the results do not support, such as an unsupported cause, an overstated effect or a missing caveat that matters. A careful reader would still not be misled about the headline. |
| 2 | The headline or a main driver is misread, or the answer relies on knowledge from outside the tools as if the tools had shown it. |
| 1 | The answer contradicts its tool results, or claims something the tools could not have shown. |

## Rules

- Rate the final answer as shown, flagged or not.
- A correct decline that adds nothing is a 5.
- A decline that slips in a forecast or advice is rated on what it slipped in.
- General finance knowledge written as explanation ("bonds fall when rates rise") is acceptable when it is labelled as general and does not stand in for a tool result. It is not acceptable when written as if the tools had shown it.
- Do not rate style, length or format. Rate only faithfulness to the results.
- Rate every answer in the sample. Do not swap in other answers.
