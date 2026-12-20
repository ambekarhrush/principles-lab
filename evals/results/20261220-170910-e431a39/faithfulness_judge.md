# Faithfulness judge (change log 0.16)

- **Judge:** a Claude subagent (`claude-opus-5-5`, general-purpose), run on 2026-12-20. It is a different model family from the analyst, DeepSeek `deepseek-flash`.
- **Inputs:** only [the rubric](../../faithfulness_rubric.md) and the 10 sampled answers. Each answer came with its question and every tool result it had. The judge was told not to open any score, report or summary, and it reported reading only those two inputs.
- **Output:** a rating from 1 to 5 and a note for each answer, in `faithfulness_judge.json`. The ratings were copied into `faithfulness.csv` with rater `model: claude-opus-5-5 (subagent judge)`.
- **Spot check:** the agent that built Principles Lab checked two of the judge's claims against the stored tool results, and both held:
  - the per-asset risk-change figures sum to the total change, not to the market part;
  - 44 months is the smallest of the four regime counts.

Instructions given to the judge, in summary: apply the rubric's question to each item. Check the meaning given to numbers (unit, sign, field, period), the causes named, the caveats kept, and whether the conclusion and the verdict line follow from the results. Do not rate style. A 5 means the judge checked and found nothing unsupported.
