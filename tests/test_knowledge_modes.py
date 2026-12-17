"""Offline tests of the two knowledge modes (agents/knowledge.py).

per-run      the policy and reference data are retrieved once for the run, in a
             separate Meko conversation, and reused for every request.
per-request  each request makes its own searches.

Meko and the model are faked; nothing calls the network or needs keys.
"""

import asyncio
import itertools
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

import audit_report
import run_all
import run_one
from agents.facts import IncompleteReferenceData, catalog_list, vendor_list
from agents.knowledge import PER_REQUEST, PER_RUN, RUN_QUERIES, request_queries, retrieve_for_run
from agents.meko_client import Meko
from agents.workflow import decide
from test_audit_report import field_names_outside_quotes, report, section
from test_explain_page import load_page, page_text
from test_policy_agent_offline import (REFERENCE_DOC, REFERENCE_TEXT, ROOT, FakeMeko,
                                       FakeMekoWithSources, FakeModel, findings, load_request,
                                       without)

IDS = itertools.count(1)
# Records and traces of the run of November 21, 2026, as committed before the full per-run run of
# December 17, 2026 replaced them (user ID already "[removed]").
OLDER = ROOT / "tests/fixtures/before_knowledge_modes"
ALL_REQUESTS = sorted(json.loads((ROOT / "data/purchase_requests.json").read_text(encoding="utf-8")),
                      key=lambda r: (r["request_date"], r["request_id"]))


class CountingMeko(FakeMekoWithSources):
    """A faked Meko connection that counts its searches and gives each conversation its own ID."""

    def __init__(self, reference_text=None, memory_store=None, sample_memory=True):
        super().__init__(reference_text, memory_store, sample_memory)
        self.knowledge_searches = 0
        self.conversations = []

    async def start_conversation(self, title, metadata=None):
        await super().start_conversation(title, metadata)
        conversation_id = f"conv-{next(IDS)}"
        self.conversations.append((conversation_id, title, metadata))
        return conversation_id

    async def search_knowledge(self, conversation_id, query, limit=4):
        self.knowledge_searches += 1
        return await super().search_knowledge(conversation_id, query, limit)


class Connections:
    """Stands in for agents.meko_client.connect: one CountingMeko per connection.

    The connections share one memory store, as they share one Meko datapack.
    """

    def __init__(self, reference_text=None, memory_store=None, sample_memory=True):
        self.opened = []
        self.reference_text = reference_text
        self.memory_store = [] if memory_store is None else memory_store
        self.sample_memory = sample_memory

    def __call__(self):
        @asynccontextmanager
        async def open_one():
            meko = CountingMeko(self.reference_text, self.memory_store, self.sample_memory)
            self.opened.append(meko)
            yield meko
        return open_one()

    def calls(self, name):
        return sum(m.calls.count(name) for m in self.opened)


def run_everything(tmp_path, mode, reference_text=None):
    connections, model = Connections(reference_text), FakeModel(findings(set()))
    failed, searches, error = asyncio.run(run_all.decide_all(
        ALL_REQUESTS, connections, model, "test-model", mode, tmp_path, fresh=True))
    return connections, model, failed, searches, error


# ---------------------------------------------------------------- counting searches


def test_search_count_for_the_19_requests_in_each_mode(tmp_path, capsys):
    per_request_dir, per_run_dir = tmp_path / "per-request", tmp_path / "per-run"
    per_request_dir.mkdir()
    per_run_dir.mkdir()

    conn_a, _, failed_a, per_request, error_a = run_everything(per_request_dir, PER_REQUEST)
    conn_b, _, failed_b, per_run, error_b = run_everything(per_run_dir, PER_RUN)

    assert (failed_a, error_a, failed_b, error_b) == ([], None, [], None)
    assert per_request == sum(len(request_queries(r)) for r in ALL_REQUESTS)
    assert 150 <= per_request <= 180                      # "about 170"
    assert per_run == len(RUN_QUERIES) == 11
    # The counts are what the fakes actually received.
    assert conn_a.calls("search_knowledge") == per_request
    assert conn_b.calls("search_knowledge") == per_run
    # Memory search stays per request in both modes.
    assert conn_a.calls("search_memory") == conn_b.calls("search_memory") == 19
    assert len(list(per_run_dir.glob("PR-*.json"))) == 19


def test_run_all_prints_the_search_count(tmp_path, monkeypatch, capsys):
    connections = Connections()
    monkeypatch.setattr(run_all, "meko_opener", lambda: connections)
    monkeypatch.setattr(run_all, "AsyncAnthropic", lambda: FakeModel(findings(set())))
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    for name in ("purchase_requests.json", "expected_decisions.json"):
        (tmp_path / "data" / name).write_text((ROOT / "data" / name).read_text(encoding="utf-8"),
                                              encoding="utf-8")
    asyncio.run(run_all.main(fresh=True, mode=PER_RUN))
    out = capsys.readouterr().out
    assert "Meko knowledge searches made in this run: 11 (per-run mode)" in out

    # A second run skips every decided request and searches nothing.
    asyncio.run(run_all.main(fresh=False, mode=PER_RUN))
    assert "Meko knowledge searches made in this run: 0 (per-run mode)" in capsys.readouterr().out


def test_meko_client_counts_its_knowledge_searches():
    class Session:
        async def call_tool(self, tool, arguments):
            self.tool = tool
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps({"results": []}))])

    meko = Meko(Session(), "datapack", "agent")
    for _ in range(3):
        asyncio.run(meko.search_knowledge("conv", "query"))
    asyncio.run(meko.search_memory("conv", "query"))
    assert meko.knowledge_searches == 3


# ---------------------------------------------------------------- the trace in per-run mode


def decide_per_run(request_id="PR-004", applies=("R2",)):
    meko = CountingMeko()
    knowledge = asyncio.run(retrieve_for_run(meko))
    before = meko.knowledge_searches
    record = asyncio.run(decide(load_request(request_id), meko,
                                FakeModel(findings(set(applies))), "test-model", knowledge))
    return meko, knowledge, record, meko.knowledge_searches - before


def test_per_run_request_makes_no_searches_and_records_its_knowledge():
    meko, knowledge, record, searched = decide_per_run()
    assert searched == 0

    run_conversation, title, metadata = meko.conversations[0]
    request_conversation = record["conversation_id"]
    assert run_conversation != request_conversation
    assert "not a decision" in title and metadata["knowledge_mode"] == PER_RUN

    policy = next(m for m in meko.messages if m["metadata"].get("step") == 2)
    assert policy["conversation_id"] == request_conversation
    meta = policy["metadata"]
    assert meta["knowledge_mode"] == PER_RUN
    assert meta["knowledge_conversation_id"] == run_conversation
    assert meta["knowledge_searches_for_this_request"] == 0
    used = json.loads(policy["output"])["knowledge"]
    assert used["mode"] == PER_RUN and used["retrieved_in_conversation"] == run_conversation
    assert [s["query"] for s in used["searches"]] == RUN_QUERIES
    chunks = {c["id"]: c for c in used["chunks"]}
    assert set(chunks) == set(meta["knowledge_chunk_ids"])
    assert chunks["ref-1"]["text"] == REFERENCE_TEXT
    assert chunks["ref-1"]["document_id"] == REFERENCE_DOC

    assert record["knowledge_mode"] == PER_RUN
    assert record["knowledge_conversation_id"] == run_conversation
    assert record["retrieval"] == knowledge.retrieval
    assert (record["decision"]["decision"], record["decision"]["rules"]) == ("REJECT", ["R2"])


def test_per_request_trace_also_records_its_knowledge():
    meko = CountingMeko()
    record = asyncio.run(decide(load_request("PR-004"), meko, FakeModel(findings({"R2"})),
                                "test-model"))
    policy = next(m for m in meko.messages if m["metadata"].get("step") == 2)
    assert policy["metadata"]["knowledge_mode"] == PER_REQUEST
    assert policy["metadata"]["knowledge_conversation_id"] == record["conversation_id"]
    searches = len(request_queries(load_request("PR-004")))
    assert policy["metadata"]["knowledge_searches_for_this_request"] == searches == meko.knowledge_searches
    used = json.loads(policy["output"])["knowledge"]
    assert used["retrieved_in_conversation"] == record["conversation_id"]
    assert all(c["text"] for c in used["chunks"])


def test_run_level_retrieval_is_recorded_in_its_own_conversation():
    meko = CountingMeko()
    knowledge = asyncio.run(retrieve_for_run(meko))
    (message,) = meko.messages
    assert message["conversation_id"] == knowledge.conversation_id
    assert message["metadata"]["status"] == "complete"
    assert message["metadata"]["knowledge_searches"] == 11
    assert json.loads(message["output"])["chunks"][0]["text"] == REFERENCE_TEXT


# ---------------------------------------------------------------- completeness guards


VENDORLESS = REFERENCE_TEXT[:REFERENCE_TEXT.index('{"vendor_id": "V-006"')]
NO_BUDGETS = without(REFERENCE_TEXT, '"department_budgets_remaining_usd"', '"approved_vendor_list"')
PARTIAL_CATALOG = without(REFERENCE_TEXT, '{"item": "Corvid 27-inch monitor"', '"prohibited_categories"')


@pytest.mark.parametrize("reference_text, words", [
    (VENDORLESS, "Vendor list (rule R2)"),
    (NO_BUDGETS, "Department budgets (rule R3)"),
    (PARTIAL_CATALOG, "IT catalog (rule E4)"),
])
def test_incomplete_run_knowledge_stops_the_run_before_any_decision(tmp_path, reference_text, words):
    connections, model, failed, searches, error = run_everything(tmp_path, PER_RUN, reference_text)

    assert error and "No request was decided" in error and words in error
    assert searches == 11
    assert not hasattr(model, "request")                 # the model was never asked
    assert list(tmp_path.glob("PR-*.json")) == []        # nothing saved
    assert len(connections.opened) == 1                  # no request was started
    (message,) = connections.opened[0].messages
    assert message["metadata"]["status"] == "failed"     # the failure is in the run's trace
    assert words in message["reasoning"]


LAPTOP = '{"item": "Corvid C14 standard laptop", "vendor": "Corvid Systems"}'
CATALOG_HEAD = REFERENCE_TEXT[:REFERENCE_TEXT.index(LAPTOP) + len(LAPTOP)]
CATALOG_TAIL = REFERENCE_TEXT[REFERENCE_TEXT.index(LAPTOP):]


class SplitCatalogMeko(CountingMeko):
    """Meko as seen live on December 17, 2026: the IT catalog split across two chunks.

    The first chunk holds everything up to the catalog's first entry; the second,
    which overlaps it by that entry, holds the rest. Only a search that names a
    later catalog entry or what follows the list brings back the second chunk.
    """

    TAIL_WORDS = ("docking station", "lanternsoft", "prohibited categories")

    async def search_knowledge(self, conversation_id, query, limit=4):
        self.knowledge_searches += 1
        self.calls.append("search_knowledge")
        results = [{"id": "ref-head", "chunk_text": CATALOG_HEAD, "document_id": REFERENCE_DOC}]
        if any(word in query.lower() for word in self.TAIL_WORDS):
            results.append({"id": "ref-tail", "chunk_text": CATALOG_TAIL,
                            "document_id": REFERENCE_DOC})
        return results


def test_original_nine_searches_miss_the_split_catalog(monkeypatch):
    monkeypatch.setattr("agents.knowledge.RUN_QUERIES", RUN_QUERIES[:9])
    with pytest.raises(IncompleteReferenceData, match=r"IT catalog \(rule E4\).*1 entries"):
        asyncio.run(retrieve_for_run(SplitCatalogMeko()))


def test_run_queries_retrieve_the_whole_split_catalog():
    meko = SplitCatalogMeko()
    knowledge = asyncio.run(retrieve_for_run(meko))
    (message,) = meko.messages
    assert message["metadata"]["status"] == "complete"
    catalog = catalog_list(knowledge.chunks)
    assert catalog["complete"] and len(catalog["entries"]) == 4
    assert catalog["source_chunks"] == ["ref-head", "ref-tail"]
    assert vendor_list(knowledge.chunks)["complete"]


def test_run_one_works_in_both_modes():
    request = load_request("PR-014")
    for mode, expected_searches in ((PER_RUN, 11), (PER_REQUEST, len(request_queries(request)))):
        connections, searches = Connections(), run_one.SearchCount()
        record = asyncio.run(run_one.decide_one(request, connections,
                                                FakeModel(findings({"E6"}, tier="T1")),
                                                "test-model", mode, searches))
        assert record["knowledge_mode"] == mode
        assert searches.total == expected_searches
        assert record["decision"]["decision"] == "ESCALATE"

    connections = Connections(VENDORLESS)
    with pytest.raises(IncompleteReferenceData):
        asyncio.run(run_one.decide_one(load_request("PR-005"), connections,
                                       FakeModel(findings(set())), "test-model", PER_RUN,
                                       run_one.SearchCount()))


# ---------------------------------------------------------------- page and report


def test_page_names_the_knowledge_mode_in_plain_words(tmp_path, monkeypatch):
    _, knowledge, record, _ = decide_per_run()
    (tmp_path / "PR-004.json").write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(tmp_path))
    app = load_page(None)
    text = page_text(app)
    assert "Retrieved once for the whole run." in text
    assert "This request made no knowledge base searches of its own." in text
    assert f"with 11 searches of the Meko knowledge base in a separate Meko conversation " \
           f"(ID {knowledge.conversation_id})" in text
    assert knowledge.conversation_id in [c.value for c in app.code]
    assert "per-run" not in text and "knowledge_mode" not in text


def test_page_says_an_older_record_was_retrieved_per_request(monkeypatch):
    # An older record, saved before the way of retrieving was recorded (no knowledge_mode).
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(OLDER / "runs"))
    assert "knowledge_mode" not in json.loads((OLDER / "runs/PR-004.json").read_text(encoding="utf-8"))
    text = page_text(load_page("PR-004"))
    assert "Retrieved for this request alone." in text
    assert "saved before the way of retrieving was recorded" in text


def test_page_says_the_saved_record_was_retrieved_once_for_the_run():
    # The record in runs/ from the full run of December 17, 2026, in per-run mode.
    record = json.loads((ROOT / "runs/PR-004.json").read_text(encoding="utf-8"))
    if record.get("knowledge_mode") != PER_RUN:
        pytest.skip("runs/PR-004.json was not made in per-run mode")
    app = load_page("PR-004")
    text = page_text(app)
    assert "Retrieved once for the whole run." in text
    assert "This request made no knowledge base searches of its own." in text
    assert f"with 11 searches of the Meko knowledge base in a separate Meko conversation " \
           f"(ID {record['knowledge_conversation_id']})" in text
    assert record["knowledge_conversation_id"] in [c.value for c in app.code]
    assert "Retrieved for this request alone." not in text
    assert "saved before the way of retrieving was recorded" not in text
    assert "per-run" not in text and "knowledge_mode" not in text


def trace_of(meko, record):
    """A Meko conversation_get answer for the request's own conversation."""
    own = [m for m in meko.messages if m["conversation_id"] == record["conversation_id"]]
    messages = [{"message_id": f"msg-{n}", "conversation_id": m["conversation_id"],
                 "input": json.loads(m["input"]), "output": json.loads(m["output"]),
                 "metadata": m["metadata"], "created_at": f"2026-12-10 10:00:0{n}+00:00"}
                for n, m in enumerate(own, start=1)]
    for step, message in zip(record["steps"], messages):
        step["message_id"] = message["message_id"]
    return {"request_id": record["request_id"], "conversation_id": record["conversation_id"],
            "fetched_at": "2026-12-10T12:00:00+00:00",
            "conversation": {"id": record["conversation_id"], "messages": messages}}


def test_report_names_the_knowledge_mode_in_plain_words(tmp_path):
    meko, knowledge, record, _ = decide_per_run("PR-014", applies=("E6",))
    text = report(tmp_path, [trace_of(meko, record)], [record])
    meko_use = section(text, 7)
    assert "| Retrieved once for the whole run |" in meko_use
    assert "| yes, all |" in meko_use
    assert "Retrieved once for a whole run, in a separate Meko conversation, and shared by " \
           "every request in that run: 1 of 1." in meko_use
    assert f"Retrieved once in Meko conversation {knowledge.conversation_id}, used for: PR-014." in meko_use
    assert "per-run" not in text
    assert field_names_outside_quotes(text) == []
    assert "Pass" in section(text, 9) and "exception" not in section(text, 9)


def test_report_counts_older_traces_as_per_request():
    # The 19 traces fetched on December 7, 2026, before the way of retrieving was recorded.
    traces = audit_report.load_traces(OLDER / "traces")
    assert len(traces) == 19
    meko_use = section(audit_report.build_report(traces, runs_dir=OLDER / "runs"), 7)
    assert f"Retrieved for the request alone, in its own Meko conversation: {len(traces)} of " \
           f"{len(traces)}." in meko_use
    assert "| no |" in meko_use                          # older traces hold IDs, not text


def test_report_counts_the_saved_traces_as_one_run():
    # The traces in traces/ from the full run of December 17, 2026, in per-run mode.
    traces = audit_report.load_traces()
    if not traces:
        pytest.skip("no saved traces")
    metas = [next(m for m in t["conversation"]["messages"]
                  if (m.get("metadata") or {}).get("agent_role") == "policy")["metadata"]
             for t in traces]
    if any(m.get("knowledge_mode") != PER_RUN for m in metas):
        pytest.skip("the saved traces were not all made in per-run mode")
    run_conversations = {m["knowledge_conversation_id"] for m in metas}
    assert len(run_conversations) == 1
    n = len(traces)
    meko_use = section(audit_report.build_report(traces), 7)
    assert f"Retrieved for the request alone, in its own Meko conversation: 0 of {n}." in meko_use
    assert f"Retrieved once for a whole run, in a separate Meko conversation, and shared by " \
           f"every request in that run: {n} of {n}." in meko_use
    dated = sorted(json.loads((ROOT / "data/purchase_requests.json").read_text(encoding="utf-8")),
                   key=lambda r: (r["request_date"], r["request_id"]))
    used_for = ", ".join(r["request_id"] for r in dated
                         if r["request_id"] in {t["request_id"] for t in traces})
    assert f"Retrieved once in Meko conversation {run_conversations.pop()}, used for: " \
           f"{used_for}." in meko_use
    assert meko_use.count("| Retrieved once for the whole run |") == n
    assert meko_use.count("| yes, all |") == n           # these traces hold each piece's text
    assert "| no |" not in meko_use
