"""The retrieval evaluation (P12, Step 12): recall at k and mean reciprocal rank, hand-checked,
and the labelled set checked against the real documents so a mislabelled heading cannot pass
as a retrieval miss."""

from pathlib import Path

import pytest
import yaml
from test_retrieval import FakeEmbedder, fake_index

from evals import retrieval as reval
from plab import config, retrieval

ROOT = Path(__file__).resolve().parents[1]


def test_recall_and_reciprocal_rank_match_a_hand_calculation():
    relevant = {2, 5}
    assert reval.first_hit([7, 5, 2], relevant) == 2  # rank of the first relevant passage
    assert reval.first_hit([7, 8], relevant) is None
    rows = [{"hit": 1}, {"hit": 3}, {"hit": None}, {"hit": 5}]
    # recall@4: ranks 1 and 3 are within 4 -> 2 of 4. MRR: (1 + 1/3 + 0 + 1/5) / 4.
    assert reval.recall(rows, k=4) == pytest.approx(0.5)
    assert reval.mrr(rows) == pytest.approx((1 + 1 / 3 + 0 + 1 / 5) / 4)


def test_a_passage_is_relevant_when_its_file_and_heading_match_a_label(tmp_path):
    index = fake_index(tmp_path)
    rel = reval.relevant(index, [["PRINCIPLES.md", "P7."], ["docs/DATA.md", "Limitations"]])
    headings = {(index.passages[i].file, index.passages[i].heading) for i in rel}
    assert headings == {("PRINCIPLES.md", "P7. Target a steady level of risk"),
                        ("docs/DATA.md", "Limitations")}


def test_scoring_reports_every_ranking_per_question(tmp_path):
    index = fake_index(tmp_path)
    questions = [{"id": "lev", "question": "leverage borrowing",
                  "relevant": [["PRINCIPLES.md", "P7."]]}]
    out = reval.score(index, FakeEmbedder(), questions, k=2)
    assert set(out["methods"]) == {"keyword", "meaning", "fused"}
    for m in out["methods"].values():
        assert set(m) == {"recall", "mrr"}
    assert out["questions"][0]["fused"] == 1 and out["questions"][0]["keyword"] == 1
    assert out["k"] == 2 and out["count"] == 1


def test_every_label_in_the_set_names_a_real_heading():
    data = yaml.safe_load((ROOT / "evals" / "retrieval_set.yaml").read_text())
    passages = [p for name in config.RAG_SOURCES
                for p in retrieval.chunk(name, (ROOT / name).read_text())]
    for q in data["questions"]:
        for file, prefix in q["relevant"]:
            assert file in config.RAG_SOURCES, (q["id"], file)
            assert any(p.file == file and p.heading.startswith(prefix) for p in passages), (
                q["id"], file, prefix)


def test_the_committed_index_matches_the_committed_documents():
    # A stale index would be refused at run time; catch it here instead (make rag-index).
    index = retrieval.load(ROOT, ROOT / config.RAG_INDEX_DIR)
    assert len(index.passages) == len(index.vectors) > 0


def test_the_report_states_plainly_how_fusion_compared_question_by_question():
    # Review finding 3: whether fusion beat both rankings is stated, with better/worse/tie.
    per = [{"keyword": 3, "meaning": 1, "fused": 2}, {"keyword": None, "meaning": 4, "fused": 1},
           {"keyword": 1, "meaning": 1, "fused": 1}]
    c = reval.compare(per, "fused", "meaning")
    assert c == {"better": 1, "worse": 1, "tie": 1}
    assert reval.compare(per, "fused", "keyword") == {"better": 2, "worse": 0, "tie": 1}
    methods = {"keyword": {"recall": 0.8, "mrr": 0.7}, "meaning": {"recall": 0.9, "mrr": 0.8},
               "fused": {"recall": 0.9, "mrr": 0.9}}
    line = reval.verdict(methods, per, k=4)
    assert line.startswith("Fusion did not beat both rankings on recall@4")
    assert "better on 1, worse on 1, tied on 1" in line
