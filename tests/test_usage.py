"""Token use is watched for irregular increases, not capped (P11, change log 0.16)."""

import json

from agent import usage
from plab import config


def write(folder, day, tokens, n=1, start=0):
    for i in range(n):
        log = {"question": "q", "usage": {"prompt_cache_hit_tokens": 0,
                                          "prompt_cache_miss_tokens": tokens,
                                          "completion_tokens": 0}, "cost": 0.001}
        (folder / f"{day}-12000{start + i}-000000-q.json").write_text(json.dumps(log))


def test_tokens_add_every_kind():
    log = {"usage": {"prompt_cache_hit_tokens": 1, "prompt_cache_miss_tokens": 2,
                     "completion_tokens": 3}}
    assert usage.tokens(log) == 6


def test_a_day_well_above_the_recent_median_is_flagged(tmp_path):
    for d in range(1, 8):
        write(tmp_path, f"202612{d:02d}", 1000)
    write(tmp_path, "20261208", 1900)  # under 2x: fine
    write(tmp_path, "20261209", 2500)  # over 2x the previous 7 days' median
    days = usage.daily(usage.load(tmp_path))
    flagged = usage.day_spikes(days)
    assert [d for d, *_ in flagged] == ["20261209"]
    day, per_answer, baseline = flagged[0]
    assert per_answer == 2500 and baseline == 1000


def test_no_flag_without_enough_history(tmp_path):
    write(tmp_path, "20261201", 1000)
    write(tmp_path, "20261202", 9000)
    days = usage.daily(usage.load(tmp_path))
    assert len(days) == 2 and usage.day_spikes(days) == []  # under USAGE_MIN_BASELINE answers


def test_a_single_heavy_answer_is_flagged(tmp_path):
    write(tmp_path, "20261201", 1000, n=config.USAGE_MIN_BASELINE)
    write(tmp_path, "20261201", 5000, start=8)
    heavy = usage.answer_spikes(usage.load(tmp_path))
    assert [usage.tokens(a) for a in heavy] == [5000]


def test_the_check_exits_non_zero_when_anything_is_flagged(tmp_path, capsys):
    write(tmp_path, "20261201", 1000, n=config.USAGE_MIN_BASELINE)
    assert usage.main(tmp_path) == 0
    write(tmp_path, "20261202", 5000)
    assert usage.main(tmp_path) == 1
    assert "flagged" in capsys.readouterr().out
