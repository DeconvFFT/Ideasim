"""How often the judge's trace blocks a true sentence and catches a false one, on sentences it was not written with.

THESE SENTENCES ARE HELD OUT: do not tune the check on them, and do not add a word to its lists because a sentence
here needs it. Write new sentences for that (tests/test_judge_order.py, tests/test_judge_true_summaries.py).

A reviewer wrote and froze the 266 sentences (166 true, 100 false) on 16 made-up reports on 2026-12-22, before opening
judge.py or its tests (the frozen file's sha256 starts ec489a3b7af3). No label was changed since. The reports use the
repo's own statistics and claim wording; "failed_controls" names the controls a sentence may call failed.

What the figures say: order_reasons blocked none of the true sentences (95% Wilson interval 0 to 2.3%) and caught 40
of the false ones (31% to 50%), so it is no full guard: the two model judges read what it misses. The whole trace
first blocked 32 true ones, 31 for a number in an offer's name and 1 for a numbered list. Both faults were then fixed,
so its 0 of 166 here shows that they stay fixed and is not a fresh measurement."""
import hashlib
import json
from pathlib import Path

import pytest

from ideasim import judge

DATA = Path(__file__).resolve().parent / "data"
FROZEN = {"judge_held_out_sentences.jsonl": "808f741721297fa3e726b80ef06295993398667124d0c7db7f29b44d7fabb38d",
          "judge_held_out_reports.jsonl": "622ad37a0f43173875d899b56233d85d2ce1c8bb591aab69c7ff4457b3fb3fce"}


def _rows(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


REPORTS = {r["id"]: r for r in _rows("judge_held_out_reports.jsonl")}
SENTENCES = _rows("judge_held_out_sentences.jsonl")


def _whole(sentence):
    """The sentence inside a whole summary: claim C1 in a real writer's words before it, the usual caution after it."""
    top = REPORTS[sentence["report"]]["arms"][0]["arm"]
    return (f"**Summary**\n\n{top[0].upper()}{top[1:]} had the highest average purchase intent of the offers tested "
            f"[C1].\n\n{sentence['text']}\n\n**Keep in mind:** These results come from simulated personas. They rank "
            "the offers against each other. They do not predict how many real people will buy or how much revenue "
            "either offer will bring in.")


def _blocked(check, label, summary):
    """The ids of the sentences with this label that the check finds something wrong in."""
    return [s["id"] for s in SENTENCES if s["label"] is label
            and check(dict(REPORTS[s["report"]], summary=summary(s)))]


def test_the_held_out_sentences_are_the_ones_the_reviewer_froze():
    assert {name: hashlib.sha256((DATA / name).read_bytes()).hexdigest() for name in FROZEN} == FROZEN
    assert [sum(s["label"] is label for s in SENTENCES) for label in (True, False)] == [166, 100]


@pytest.mark.parametrize("check, summary", [(judge.order_reasons, lambda s: s["text"]), (judge.trace, _whole)],
                         ids=["order_reasons", "trace"])
def test_no_true_held_out_sentence_is_blocked(check, summary):
    assert _blocked(check, True, summary) == []


def test_order_reasons_still_catches_at_least_40_of_the_100_false_held_out_sentences():
    assert len(_blocked(judge.order_reasons, False, lambda s: s["text"])) >= 40
