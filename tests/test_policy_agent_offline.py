"""Offline tests of the three-agent flow, with Meko and the model faked.

Checks that one decision passes through the Intake, Policy and Approver agents,
that each records its own step in the same Meko conversation, and that the
record returned is complete. It makes no network calls and needs no keys.

Run from the repository root:  python -m pytest tests/test_policy_agent_offline.py
"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents.facts import IncompleteReferenceData, code_checks, compute_facts, vendor_list
from agents.intake_agent import IntakeError, extract
from agents.policy_agent import knowledge_queries
from agents.rules import RULE_IDS, resolve
from agents.workflow import decide

ROOT = Path(__file__).resolve().parent.parent
REFERENCE_TEXT = (ROOT / "data/reference_data.json").read_text(encoding="utf-8")
TEST_RUN_TAG = "run-test"  # tests/conftest.py gives every run this tag


class FakeMeko:
    """A faked Meko connection.

    Memory: the memories stored with add_memory are kept (in `memory_store`,
    which several connections can share) and returned by search_memory, which
    applies the run_id filter as Meko does. Unless `sample_memory` is False,
    search_memory also returns a memory of PR-013 as if stored earlier in the
    same run (the run_id searched and the test run tag).
    """

    def __init__(self, reference_text=None, memory_store=None, sample_memory=True):
        self.calls = []
        self.messages = []
        self.reference_text = reference_text or REFERENCE_TEXT
        self.memory_store = [] if memory_store is None else memory_store
        self.sample_memory = sample_memory
        self.memory_searches = []  # the run_id of each memory search

    async def start_conversation(self, title, metadata=None):
        self.calls.append("start_conversation")
        return "conv-1"

    async def search_knowledge(self, conversation_id, query, limit=4):
        self.calls.append("search_knowledge")
        return [{"id": "ref-1", "chunk_text": self.reference_text},
                {"id": f"chunk-{len(query) % 3}", "chunk_text": f"text for {query}"}]

    async def search_memory(self, conversation_id, query, limit=100, run_id=None):
        self.calls.append("search_memory")
        self.memory_searches.append(run_id)
        found = []
        if self.sample_memory:
            found.append({
                "id": "mem-13", "created_at": "2026-11-19T19:13:50", "run_id": run_id,
                "memory": "PR-013: Daniel Okafor requested $900.00 from Keystone Safety Gear.",
                "metadata": {"request_id": "PR-013", "requester": "Daniel Okafor",
                             "vendor": "Keystone Safety Gear", "amount_usd": 900.0,
                             "request_date": "2026-11-09", "run_tag": TEST_RUN_TAG},
            })
        found += [dict(m) for m in self.memory_store if run_id is None or m["run_id"] == run_id]
        return found[:limit]

    async def add_message(self, conversation_id, input_text, output_text, **kwargs):
        self.calls.append("add_message")
        self.messages.append({"conversation_id": conversation_id, "input": input_text,
                              "output": output_text, **kwargs})
        return {"message_id": f"msg-{len(self.messages)}"}

    async def track_tokens(self, conversation_id, model, input_tokens, output_tokens, message_id=None):
        self.calls.append("track_tokens")
        self.tokens = (input_tokens, output_tokens, message_id)

    async def add_memory(self, conversation_id, text, metadata=None):
        self.calls.append("add_memory")
        self.memory = text
        self.memory_metadata = metadata
        number = len(self.memory_store) + 1
        self.memory_store.append({"id": f"mem-stored-{number}", "run_id": conversation_id,
                                  "created_at": f"2026-12-17T10:00:{number:02d}",
                                  "memory": text, "metadata": dict(metadata or {})})


class FakeModel:
    def __init__(self, decision):
        self.messages = self
        self.decision = decision

    async def create(self, **kwargs):
        self.request = kwargs
        return SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", input=self.decision)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=150),
        )


def load_request(request_id):
    requests = json.loads((ROOT / "data/purchase_requests.json").read_text(encoding="utf-8"))
    return next(r for r in requests if r["request_id"] == request_id)


def findings(applies, tier="T2", explanation="Explained."):
    """Model output in which only the rules in `applies` are marked as applying."""
    return {
        "rule_checks": [
            {"rule": rule, "applies": rule in applies, "evidence": f"evidence for {rule}"}
            for rule in RULE_IDS
        ],
        "tier": tier,
        "explanation": explanation,
    }


def test_decision_flow_records_a_full_trace():
    request = load_request("PR-004")
    meko, model = FakeMeko(), FakeModel(findings({"R2"}))

    record = asyncio.run(decide(request, meko, model, "test-model"))

    lookups = len(knowledge_queries(request))
    assert meko.calls == (
        ["start_conversation", "add_message"]                      # Intake
        + ["search_knowledge"] * lookups
        + ["search_memory", "add_message", "track_tokens"]         # Policy
        + ["add_message", "add_memory"]                            # Approver
    )
    decision = record["decision"]
    assert (decision["decision"], decision["rules"]) == ("REJECT", ["R2"])
    assert len(decision["rule_checks"]) == 12
    assert record["conversation_id"] == "conv-1"
    assert len(record["retrieval"]) == lookups
    assert meko.tokens == (1200, 150, "msg-2")  # tracked against the Policy step
    assert "PR-004" in meko.memory and "REJECT (R2)" in meko.memory
    assert meko.memory_metadata["recorded_by"] == "approver"
    assert json.loads(meko.messages[-1]["output"]) == decision


def test_each_agent_records_its_own_step_in_one_conversation():
    request = load_request("PR-004")
    meko, model = FakeMeko(), FakeModel(findings({"R2"}))

    record = asyncio.run(decide(request, meko, model, "test-model"))

    roles = [(m["metadata"]["agent_role"], m["metadata"]["step"]) for m in meko.messages]
    assert roles == [("intake", 1), ("policy", 2), ("approver", 3)]
    assert {m["conversation_id"] for m in meko.messages} == {"conv-1"}
    assert all(m["metadata"]["request_id"] == "PR-004" for m in meko.messages)
    assert [s["agent_role"] for s in record["steps"]] == ["intake", "policy", "approver"]
    assert [s["message_id"] for s in record["steps"]] == ["msg-1", "msg-2", "msg-3"]

    intake, policy, approver = (json.loads(m["output"]) for m in meko.messages)
    assert intake["status"] == "accepted" and intake["fields"]["request_id"] == "PR-004"
    assert len(policy["rule_checks"]) == 12 and "decision" not in policy
    assert approver["decision"] == "REJECT"
    assert meko.messages[2]["metadata"]["reviewers"] == []


def test_intake_lists_blank_required_fields_and_lets_policy_rule_on_them():
    request = load_request("PR-019")
    meko, model = FakeMeko(), FakeModel(findings({"R1"}, tier="T1"))

    record = asyncio.run(decide(request, meko, model, "test-model"))

    assert record["steps"][0]["missing_required_fields"] == ["justification"]
    assert meko.messages[0]["metadata"]["missing_required_fields"] == ["justification"]
    assert (record["decision"]["decision"], record["decision"]["rules"]) == ("REJECT", ["R1"])


def test_intake_extracts_and_normalises_fields():
    raw = {**load_request("PR-002"), "vendor": "  Ironclad Pallet & Rack ",
           "amount_usd": "7800", "quotes_attached": None}
    fields, problems = extract(raw)
    assert problems == []
    assert fields["vendor"] == "Ironclad Pallet & Rack"
    assert fields["amount_usd"] == 7800.0
    assert fields["quotes_attached"] == 0


def test_intake_stops_a_request_it_cannot_read_and_records_why():
    request = {**load_request("PR-002"), "amount_usd": "about eight thousand"}
    meko, model = FakeMeko(), FakeModel(findings(set()))

    with pytest.raises(IntakeError):
        asyncio.run(decide(request, meko, model, "test-model"))

    assert meko.calls == ["start_conversation", "add_message"]
    assert meko.messages[0]["metadata"]["status"] == "invalid"
    assert not hasattr(model, "request")  # the Policy model was never called


def test_model_sees_request_knowledge_and_memories():
    request = load_request("PR-014")
    meko, model = FakeMeko(), FakeModel(findings({"E6"}, tier="T1"))

    record = asyncio.run(decide(request, meko, model, "test-model"))

    prompt = model.request["messages"][0]["content"]
    assert "PR-014" in prompt
    assert "[K1]" in prompt
    assert "[M1] PR-013" in prompt
    assert "COMPUTED FACTS" in prompt
    facts = record["decision"]["computed_facts"]
    assert facts["combined_amount_usd"] == 1750.0
    assert facts["combined_tier_is_higher_than_each_request_alone"] is True
    assert model.request["tool_choice"] == {"type": "tool", "name": "record_decision"}
    assert record["decision"]["reviewers"] == ["Procurement Manager"]
    assert record["decision"]["explanation"].startswith(
        "This request is not rejected, but it must be reviewed by the Procurement Manager")


def test_approver_explains_a_split_purchase_from_the_facts_and_memory():
    """The Approver writes the same plain-language explanation the page shows."""
    from agents.plain_language import explain_decision

    class MemoryInApproverFormat(FakeMeko):
        async def search_memory(self, conversation_id, query, limit=100, run_id=None):
            found = await super().search_memory(conversation_id, query, limit, run_id)
            found[0]["memory"] = (
                "Purchase request PR-013 dated 2026-11-09: Daniel Okafor (Warehouse) requested "
                "$900.00 from Keystone Safety Gear for Sixty high-visibility vests. "
                "Decision: APPROVE (no rules cited).")
            return found

    record = asyncio.run(decide(load_request("PR-014"), MemoryInApproverFormat(),
                                FakeModel(findings({"E6"}, tier="T1")), "test-model"))
    decision = record["decision"]
    explanation = decision["explanation"]
    for words in ("Daniel Okafor", "PR-013", "$900.00", 'ordered sixty high-visibility vests for $900.00',
                  "3 days earlier", "$1,750.00", "manager's sign-off", "split in two",
                  "Meko's memory"):
        assert words in explanation, words
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    assert explanation == explain_decision(decision["decision"], decision["rules"],
                                           decision["reviewers"], checks,
                                           decision["computed_facts"], record["request"],
                                           record["memories"])

    # A memory that does not name the item: the item is left out, not made up.
    plain_memory = asyncio.run(decide(load_request("PR-014"), FakeMeko(),
                                      FakeModel(findings({"E6"}, tier="T1")), "test-model"))
    assert "ordered goods for $900.00" in plain_memory["decision"]["explanation"]
    assert "vests" not in plain_memory["decision"]["explanation"]


def test_only_rules_marked_as_applying_are_cited():
    decision = resolve(findings({"R2"}))
    assert decision["rules"] == ["R2"]
    assert decision["facts_used"] == ["R2: evidence for R2"]


def test_reject_rules_take_priority_over_escalate_rules():
    decision = resolve(findings({"R3", "E1"}))
    assert (decision["decision"], decision["rules"], decision["reviewers"]) == ("REJECT", ["R3"], [])


def test_escalation_names_each_reviewer_once():
    decision = resolve(findings({"E2", "E4", "E6"}))
    assert decision["decision"] == "ESCALATE"
    assert decision["reviewers"] == ["IT Security", "Procurement Manager"]


def test_no_rules_applying_means_approve():
    decision = resolve(findings(set()))
    assert (decision["decision"], decision["rules"]) == ("APPROVE", [])


def test_a_rule_the_model_skipped_is_reported():
    partial = findings({"R2"})
    partial["rule_checks"] = partial["rule_checks"][:-1]
    assert resolve(partial)["rules_not_checked"] == ["E6"]


def test_it_requests_also_look_up_the_catalog():
    assert "Pre-Approved IT Catalog items" in knowledge_queries(load_request("PR-011"))
    assert "Pre-Approved IT Catalog items" not in knowledge_queries(load_request("PR-001"))


def reference_chunks():
    text = (ROOT / "data/reference_data.json").read_text(encoding="utf-8")
    return [{"id": "ref-1", "chunk_text": text}]


def decision_memory(request):
    return {
        "id": f"mem-{request['request_id']}", "created_at": "2026-11-19",
        "metadata": {k: request[k] for k in ("request_id", "requester", "vendor",
                                             "amount_usd", "request_date")},
    }


def test_computed_facts_agree_with_the_reference_solver_on_every_request():
    """The numeric rules, judged from computed facts alone, match the solver."""
    import reference_solver as solver

    reference = json.loads((ROOT / "data/reference_data.json").read_text(encoding="utf-8"))
    requests = sorted(
        json.loads((ROOT / "data/purchase_requests.json").read_text(encoding="utf-8")),
        key=lambda r: (r["request_date"], r["request_id"]))
    for position, request in enumerate(requests):
        earlier = requests[:position]
        facts = compute_facts(request, reference_chunks(), [decision_memory(r) for r in earlier])
        verdicts = code_checks(facts)
        got = {rule for rule, verdict in verdicts.items() if verdict["applies"]}
        decision, rules = solver.decide(request, reference, earlier)
        expected = set(rules) & set(verdicts)
        # The solver stops at reject rules, so compare each group separately.
        if decision == "REJECT":
            assert {r for r in got if r.startswith("R")} == expected, request["request_id"]
        else:
            assert got == expected, request["request_id"]


def test_code_check_overrules_the_model_and_records_it():
    request = load_request("PR-007")
    earlier = [decision_memory(load_request("PR-006"))]
    verdicts = code_checks(compute_facts(request, reference_chunks(), earlier))
    decision = resolve(findings({"E6"}, tier="T3"), verdicts)
    assert (decision["decision"], decision["rules"]) == ("APPROVE", [])
    overruled = decision["model_overruled_by_code_checks"]
    assert [o["rule"] for o in overruled] == ["E6"]
    assert overruled[0]["model_said"] is True
    assert decision["explanation"].startswith("This request is approved.")


def test_model_keeps_its_judgement_on_rules_the_code_cannot_settle():
    request = load_request("PR-017")
    verdicts = code_checks(compute_facts(request, reference_chunks(), []))
    assert "R6" not in verdicts and "E5" not in verdicts
    decision = resolve(findings({"R6"}, tier="T1"), verdicts)
    assert (decision["decision"], decision["rules"]) == ("REJECT", ["R6"])
    assert decision["model_overruled_by_code_checks"] == []


def test_later_and_unrelated_memories_are_ignored():
    request = load_request("PR-013")
    memories = [decision_memory(load_request(i)) for i in ("PR-014", "PR-002", "PR-013")]
    facts = compute_facts(request, reference_chunks(), memories)
    assert facts["earlier_requests_same_requester_and_vendor_within_7_days"] == []


def split_like_meko(text):
    """The vendor list split in two overlapping chunks, as Meko indexes it."""
    first = text[:text.index('{"vendor_id": "V-006"')]
    second = text[text.index('{"vendor_id": "V-005"'):]
    return first, second


def test_unknown_vendor_on_a_complete_list_is_rejected_by_code_check():
    """Complete list retrieved: code settles R2, even if the model says otherwise."""
    first, second = split_like_meko(REFERENCE_TEXT)
    for chunks in ([{"id": "ref-1", "chunk_text": REFERENCE_TEXT}],
                   [{"id": "b", "chunk_text": second}, {"id": "a", "chunk_text": first}]):
        facts = compute_facts(load_request("PR-005"), chunks, [])
        assert facts["vendor_list_complete"] is True
        assert facts["vendor_status"] == "not on the list"
        assert facts["vendor_list_vendor_count"] == 10
        verdicts = code_checks(facts)
        assert verdicts["R2"]["applies"] is True and verdicts["E3"]["applies"] is False

    # The live PR-005 failure: the model marked R2 as not applying.
    decision = resolve(findings(set()), verdicts)
    assert (decision["decision"], decision["rules"]) == ("REJECT", ["R2"])
    assert [o["rule"] for o in decision["model_overruled_by_code_checks"]] == ["R2"]
    assert decision["explanation"].startswith("This request is rejected.")


def test_unknown_vendor_on_an_incomplete_list_fails_without_a_decision():
    """Only part of the list retrieved: no decision, no model call, a clear error."""
    first, _ = split_like_meko(REFERENCE_TEXT)
    meko, model = FakeMeko(reference_text=first), FakeModel(findings(set()))

    with pytest.raises(IncompleteReferenceData, match="No decision was made"):
        asyncio.run(decide(load_request("PR-005"), meko, model, "test-model"))

    assert not hasattr(model, "request")          # the model was never asked
    assert "add_memory" not in meko.calls          # nothing remembered
    assert meko.calls[-1] == "add_message"         # the failed Policy step is in the trace
    failed = meko.messages[-1]["metadata"]
    assert (failed["agent_role"], failed["status"]) == ("policy", "failed")
    assert [m["metadata"]["agent_role"] for m in meko.messages] == ["intake", "policy"]


def test_vendor_list_with_a_gap_or_no_start_is_incomplete():
    first, second = split_like_meko(REFERENCE_TEXT)
    gap_first = first[:first.index('{"vendor_id": "V-004"')]   # V-001 to V-003
    assert vendor_list([{"id": "a", "chunk_text": gap_first},
                        {"id": "b", "chunk_text": second}])["complete"] is False
    assert vendor_list([{"id": "b", "chunk_text": second}])["complete"] is False
    assert vendor_list([{"id": "a", "chunk_text": first}])["complete"] is False


def test_a_vendor_found_on_part_of_the_list_is_still_decided():
    """Completeness matters only when the vendor was not found."""
    _, second = split_like_meko(REFERENCE_TEXT)
    facts = compute_facts(load_request("PR-009"), [{"id": "b", "chunk_text": second}], [])
    assert facts["vendor_status"] == "probation"
    assert "vendor_list_complete" not in facts


def test_explanation_always_matches_the_final_decision():
    """The Approver writes the explanation from the decision, not the model's draft."""
    contradicting = "This request is rejected because the vendor is not approved."
    approve = resolve(findings(set(), explanation=contradicting))
    assert approve["decision"] == "APPROVE"
    assert approve["explanation"].startswith("This request is approved.")
    assert "rejected" not in approve["explanation"]

    reject = resolve(findings({"R6"}, explanation="This request is approved."))
    assert reject["explanation"].startswith("This request is rejected.")
    assert "gift cards, alcohol or items for personal use" in reject["explanation"]
    assert "approved" not in reject["explanation"]

    escalate = resolve(findings({"E1", "E4"}, explanation="Approved."))
    assert escalate["explanation"].startswith(
        "This request is not rejected, but it must be reviewed by the Finance Director "
        "and the IT Security team before it can go ahead.")


def without(text, start_marker, end_marker):
    """The reference text with one block (from start_marker up to end_marker) cut out."""
    return text[:text.index(start_marker)] + text[text.index(end_marker):]


def assert_fails_before_the_model(request, reference_text, rule):
    meko, model = FakeMeko(reference_text=reference_text), FakeModel(findings(set()))
    with pytest.raises(IncompleteReferenceData, match=rf"No decision was made.*{rule}:"):
        asyncio.run(decide(request, meko, model, "test-model"))
    assert not hasattr(model, "request")          # the model never ruled on it
    assert "add_memory" not in meko.calls
    failed = meko.messages[-1]["metadata"]
    assert (failed["agent_role"], failed["status"]) == ("policy", "failed")


def test_missing_budget_table_fails_the_request():
    no_budgets = without(REFERENCE_TEXT, '"department_budgets_remaining_usd"', '"approved_vendor_list"')
    facts = compute_facts(load_request("PR-001"), [{"id": "r", "chunk_text": no_budgets}], [])
    assert facts["department_budget_missing"] == "the department budget table was not retrieved"
    assert "R3" not in code_checks(facts)
    assert_fails_before_the_model(load_request("PR-001"), no_budgets, "R3")


def test_department_missing_from_the_budget_table_fails_the_request():
    request = {**load_request("PR-001"), "department": "Legal"}
    facts = compute_facts(request, reference_chunks(), [])
    assert "has no entry for 'Legal'" in facts["department_budget_missing"]
    assert_fails_before_the_model(request, REFERENCE_TEXT, "R3")


def test_blank_department_does_not_need_the_budget():
    """R1 rejects a request with no department, so the budget is not needed."""
    request = {**load_request("PR-001"), "department": ""}
    facts = compute_facts(request, reference_chunks(), [])
    assert "department_budget_missing" not in facts
    assert code_checks(facts)["R1"]["applies"] is True


def test_named_item_missing_from_a_partial_catalog_fails_the_request():
    # Keep only the first catalog entry, as one chunk can hold.
    first_item = REFERENCE_TEXT.index('{"item": "Corvid 27-inch monitor"')
    partial_catalog = REFERENCE_TEXT[:first_item]
    request = {**load_request("PR-011"), "catalog_item": "Corvid 34-inch curved monitor"}
    facts = compute_facts(request, [{"id": "r", "chunk_text": partial_catalog}], [])
    assert facts["it_catalog_complete"] is False
    assert "E4" not in code_checks(facts)
    assert_fails_before_the_model(request, partial_catalog, "E4")


def test_named_item_missing_from_a_complete_catalog_is_escalated_by_code():
    request = {**load_request("PR-011"), "catalog_item": "Corvid 34-inch curved monitor"}
    facts = compute_facts(request, reference_chunks(), [])
    assert facts["it_catalog_complete"] is True
    assert code_checks(facts)["E4"]["applies"] is True


def test_catalog_item_found_or_not_named_needs_no_complete_catalog():
    partial = REFERENCE_TEXT[:REFERENCE_TEXT.index('{"item": "Corvid 27-inch monitor"')]
    chunks = [{"id": "r", "chunk_text": partial}]
    found = compute_facts(load_request("PR-003"), chunks, [])        # Corvid C14, first entry
    assert "it_catalog_complete" not in found
    assert code_checks(found)["E4"]["applies"] is False
    unnamed = compute_facts(load_request("PR-011"), [{"id": "r", "chunk_text": "no data"}], [])
    assert unnamed["catalog_item_named"] is False
    assert code_checks(unnamed)["E4"]["applies"] is True


def test_non_it_request_does_not_need_the_catalog():
    facts = compute_facts(load_request("PR-001"), [{"id": "r", "chunk_text": without(
        REFERENCE_TEXT, '"pre_approved_it_catalog"', '"prohibited_categories"')}], [])
    assert "it_catalog_complete" not in facts
    assert code_checks(facts)["E4"]["applies"] is False


POLICY_DOC = "9153808d-6e81-4669-8c3c-b44b3eb90efb"
REFERENCE_DOC = "ae9e9746-9231-4688-8ce2-63f808cf8224"
UNMAPPED_DOC = "00000000-0000-0000-0000-000000000000"
DOCUMENT_OF = {"ref-1": REFERENCE_DOC, "chunk-0": POLICY_DOC, "chunk-1": UNMAPPED_DOC,
               "chunk-2": POLICY_DOC}


class FakeMekoWithSources(FakeMeko):
    """Knowledge results with the fields Meko's knowledgebase_search returns."""

    async def search_knowledge(self, conversation_id, query, limit=4):
        results = await super().search_knowledge(conversation_id, query, limit)
        return [{**r, "document_id": DOCUMENT_OF[r["id"]], "metadata_filters": {},
                 "distance": 0.25, "match_type": "semantic", "rank": rank, "rerank_score": 0.9}
                for rank, r in enumerate(results, start=1)]


def test_record_keeps_intake_fields_and_the_text_of_each_chunk():
    request = load_request("PR-004")
    meko, model = FakeMekoWithSources(), FakeModel(findings({"R2"}))

    record = asyncio.run(decide(request, meko, model, "test-model"))

    assert record["request"]["vendor"] == request["vendor"]
    assert record["request"]["amount_usd"] == float(request["amount_usd"])
    chunks = {c["id"]: c for c in record["chunks"]}
    retrieved = {i for r in record["retrieval"] for i in r["chunk_ids"]}
    assert set(chunks) == retrieved                       # every chunk once, none missing
    assert chunks["ref-1"]["text"] == REFERENCE_TEXT
    assert chunks["ref-1"]["document_id"] == REFERENCE_DOC
    assert len(chunks["ref-1"]["found_by"]) == len(record["retrieval"])
    assert set(chunks["ref-1"]["meko_fields"]) == {"metadata_filters", "distance", "match_type",
                                                   "rank", "rerank_score"}
    json.dumps(record)                                    # the record can be saved


def test_document_id_is_left_blank_when_meko_gives_none():
    record = asyncio.run(decide(load_request("PR-004"), FakeMeko(),
                                FakeModel(findings({"R2"})), "test-model"))
    assert all(c["document_id"] is None for c in record["chunks"])


def test_document_mapping_names_both_knowledge_base_files():
    documents = json.loads((ROOT / "data/meko_documents.json").read_text(encoding="utf-8"))["documents"]
    assert documents == {POLICY_DOC: "procurement_policy.md", REFERENCE_DOC: "reference_data.json"}
