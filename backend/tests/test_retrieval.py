import json
from pathlib import Path

from app.retrieval import HybridRetriever, tokenize

CASES = json.loads((Path(__file__).parent / "retrieval_cases.json").read_text(encoding="utf-8"))


def test_every_eval_question_finds_its_source_in_top_3() -> None:
    r = HybridRetriever()
    misses = [(c["q"], c["expect"], [h.chunk.id for h in r.search(c["q"], 3)])
              for c in CASES if c["expect"] not in [h.chunk.id for h in r.search(c["q"], 3)]]
    assert not misses, misses


def test_top_1_accuracy_is_high() -> None:
    r = HybridRetriever()
    top1 = sum(1 for c in CASES if r.search(c["q"], 1)[0].chunk.id == c["expect"])
    assert top1 / len(CASES) >= 0.85, top1


def test_off_topic_question_returns_nothing() -> None:
    assert HybridRetriever().search("what is the capital of France") == []


def test_tokenizer_folds_synonyms_and_a_level() -> None:
    assert tokenize("A-Level prices") == ["alevel", "fees"]
    assert "fees" in tokenize("كم الرسوم")
