"""Offline tests of run tags (agents/run_context.py).

Each run stores its decision memories under its own Meko conversation, with its
own tag, and later requests find only memories from the same run. Meko and the
model are faked; nothing calls the network or needs keys.
"""

import asyncio
import json
import re

import pytest

import run_one
from agents.knowledge import PER_REQUEST, PER_RUN
from agents.run_context import MissingRunMemory, Run, new_run_tag, start_run
from agents.workflow import decide
from test_knowledge_modes import Connections, CountingMeko
from test_policy_agent_offline import FakeModel, findings, load_request


def model():
    return FakeModel(findings(set(), tier="T1"))


def new_run(meko, tag, **kwargs):
    conversation_id = asyncio.run(meko.start_conversation("Memories for a run (not a decision)"))
    return Run(tag, conversation_id, **kwargs)


def decide_in(run, request_id, meko):
    return asyncio.run(decide(load_request(request_id), meko, model(), "test-model", run=run))


class MekoIgnoringRunFilter(CountingMeko):
    """A Meko whose run_id filter does nothing: every memory comes back."""

    async def search_memory(self, conversation_id, query, limit=100, run_id=None):
        return await super().search_memory(conversation_id, query, limit, None)


def test_run_tag_names_the_time_and_a_random_part():
    assert re.fullmatch(r"run-\d{8}T\d{6}Z-[0-9a-f]{6}", new_run_tag())
    assert new_run_tag() != new_run_tag()


def test_later_request_finds_the_earlier_one_from_the_same_run():
    meko = CountingMeko(sample_memory=False)
    run = new_run(meko, "run-A")
    first = decide_in(run, "PR-013", meko)
    second = decide_in(run, "PR-014", meko)

    # The memory is stored under the run's conversation, with the tag and a link
    # back to the request's own conversation.
    (stored,) = [m for m in meko.memory_store if m["metadata"]["request_id"] == "PR-013"]
    assert stored["run_id"] == run.memory_conversation_id != first["conversation_id"]
    assert stored["metadata"]["run_tag"] == "run-A"
    assert stored["metadata"]["decision_conversation_id"] == first["conversation_id"]

    # PR-014 searched with Meko's run filter and found exactly that memory.
    assert meko.memory_searches[-1] == run.memory_conversation_id
    earlier = second["decision"]["computed_facts"]["earlier_requests_same_requester_and_vendor_within_7_days"]
    assert [(e["request_id"], e["memory_id"]) for e in earlier] == [("PR-013", stored["id"])]
    assert (second["decision"]["decision"], second["decision"]["rules"]) == ("ESCALATE", ["E6"])
    assert second["run_tag"] == "run-A"
    assert second["memories_ignored_without_this_run_tag"] == 0

    policy = next(m for m in meko.messages if m["metadata"].get("step") == 2
                  and m["metadata"]["request_id"] == "PR-014")
    assert policy["metadata"]["run_tag"] == "run-A"
    assert policy["metadata"]["memories_used"] == [stored["id"]]
    approver = meko.messages[-1]["metadata"]
    assert (approver["agent_role"], approver["run_tag"]) == ("approver", "run-A")


def test_memories_from_another_run_are_ignored_even_if_meko_returns_them():
    meko = MekoIgnoringRunFilter(sample_memory=False)
    decide_in(new_run(meko, "run-A"), "PR-013", meko)
    record = decide_in(new_run(meko, "run-B"), "PR-014", meko)

    assert record["memories_searched"] == 1                 # Meko returned run A's memory
    assert record["memories_from_this_run"] == 0
    assert record["memories_ignored_without_this_run_tag"] == 1
    assert record["decision"]["computed_facts"]["earlier_requests_same_requester_and_vendor_within_7_days"] == []
    assert record["memories"] == []
    assert record["decision"]["decision"] == "APPROVE"       # PR-014 alone is not a split purchase


def test_meko_run_filter_keeps_other_runs_out_of_the_search():
    meko = CountingMeko(sample_memory=False)
    decide_in(new_run(meko, "run-A"), "PR-013", meko)
    record = decide_in(new_run(meko, "run-B"), "PR-014", meko)
    assert record["memories_searched"] == 0


def test_untagged_memories_from_older_runs_are_ignored():
    meko = CountingMeko(sample_memory=False)
    run = new_run(meko, "run-A")
    meko.memory_store.append({                               # as the November runs stored it
        "id": "mem-november", "run_id": run.memory_conversation_id,
        "created_at": "2026-11-21T21:46:04", "memory": "Purchase request PR-013 ...",
        "metadata": {"request_id": "PR-013", "requester": "Daniel Okafor",
                     "vendor": "Keystone Safety Gear", "amount_usd": 900.0,
                     "request_date": "2026-11-09", "decision": "APPROVE"}})
    record = decide_in(run, "PR-014", meko)
    assert record["memories_ignored_without_this_run_tag"] == 1
    assert record["decision"]["computed_facts"]["earlier_requests_same_requester_and_vendor_within_7_days"] == []


class MekoThatLosesMemories(CountingMeko):
    async def add_memory(self, conversation_id, text, metadata=None):
        self.calls.append("add_memory")


def test_missing_memory_from_the_same_run_stops_the_request_before_the_model():
    meko = MekoThatLosesMemories(sample_memory=False)
    run = new_run(meko, "run-A", retry_delays=(0, 0))
    decide_in(run, "PR-013", meko)
    llm = model()
    with pytest.raises(MissingRunMemory, match=r"PR-013.*run-A.*3 searches"):
        asyncio.run(decide(load_request("PR-014"), meko, llm, "test-model", run=run))
    assert not hasattr(llm, "request")                       # the model was never asked
    failed = meko.messages[-1]
    assert (failed["metadata"]["agent_role"], failed["metadata"]["status"]) == ("policy", "failed")
    assert json.loads(failed["output"])["missing_memories_of"] == ["PR-013"]
    assert failed["metadata"]["memory_searches"] == 3


def test_request_without_a_run_is_a_run_of_its_own():
    meko = CountingMeko(sample_memory=False)
    record = asyncio.run(decide(load_request("PR-013"), meko, model(), "test-model"))
    (stored,) = meko.memory_store
    assert stored["run_id"] == record["conversation_id"] == record["memory_run_conversation_id"]


def test_start_run_in_each_mode():
    meko = CountingMeko()
    run = asyncio.run(start_run(meko, PER_RUN))
    assert run.knowledge is not None and run.memory_conversation_id == run.knowledge.conversation_id
    (message,) = meko.messages
    assert message["metadata"]["run_tag"] == run.tag
    assert meko.conversations[-1][2]["run_tag"] == run.tag

    meko = CountingMeko()
    run = asyncio.run(start_run(meko, PER_REQUEST))
    assert run.knowledge is None and meko.knowledge_searches == 0
    conversation_id, title, metadata = meko.conversations[-1]
    assert run.memory_conversation_id == conversation_id
    assert "not a decision" in title and metadata["run_tag"] == run.tag


@pytest.mark.parametrize("mode", [PER_RUN, PER_REQUEST])
def test_run_one_decides_two_requests_as_one_run(mode):
    connections = Connections(sample_memory=False)
    searches = run_one.SearchCount()
    run = asyncio.run(run_one.begin_run(connections, mode, searches))
    records = [asyncio.run(run_one.decide_in_run(load_request(i), connections, model(),
                                                 "test-model", run, searches))
               for i in ("PR-013", "PR-014")]
    assert {r["run_tag"] for r in records} == {run.tag}
    assert records[1]["decision"]["rules"] == ["E6"]
    assert searches.total == (11 if mode == PER_RUN else
                              sum(len(r["retrieval"]) for r in records))
