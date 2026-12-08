"""Offline tests of fetch_traces.py and audit_report.py, with faked Meko traces.

A decision is made with the faked Meko and model from the agent tests; the
messages the fake recorded are shaped like Meko's conversation_get answer and
fed to the report. Nothing calls Meko or the model.
"""

import asyncio
import copy
import json
import re

import pytest

import audit_report
import fetch_traces
from agents.workflow import decide
from test_policy_agent_offline import FakeMeko, FakeModel, findings, load_request

FETCHED = "2026-12-07T18:00:00+00:00"


def make_decision(request_id="PR-014", applies=("E6",), tier="T1"):
    """(record, trace) for one decision made with the faked Meko and model."""
    meko = FakeMeko()
    record = asyncio.run(decide(load_request(request_id), meko,
                                FakeModel(findings(set(applies), tier=tier)), "test-model"))
    messages = []
    for number, message in enumerate(meko.messages, start=1):
        messages.append({
            "message_id": f"msg-{number}", "conversation_id": message["conversation_id"],
            # Meko returns the JSON it was given as parsed data.
            "input": json.loads(message["input"]), "output": json.loads(message["output"]),
            "reasoning": message.get("reasoning"), "plan": message.get("plan"),
            "metadata": message.get("metadata"),
            "created_at": f"2026-11-21 21:46:3{number}.000000+00:00",
        })
    trace = {"request_id": record["request_id"], "conversation_id": record["conversation_id"],
             "fetched_at": FETCHED, "source": "test",
             "conversation": {"id": record["conversation_id"], "message_count": len(messages),
                              "messages": messages}}
    return record, trace


def write_runs(tmp_path, *records):
    runs = tmp_path / "runs"
    runs.mkdir(exist_ok=True)
    for record in records:
        (runs / f"{record['request_id']}.json").write_text(json.dumps(record), encoding="utf-8")
    return runs


def write_key(tmp_path, entries):
    path = tmp_path / "expected.json"
    path.write_text(json.dumps({"decisions": entries}), encoding="utf-8")
    return path


def report(tmp_path, traces, records, key=None):
    runs = write_runs(tmp_path, *records)
    key_path = write_key(tmp_path, key if key is not None else [
        {"request_id": "PR-014", "decision": "ESCALATE", "rules": ["E6"],
         "reviewers": ["Procurement Manager"]}])
    return audit_report.build_report(traces, runs, key_path)


def section(text, number):
    start = text.index(f"## {number}.")
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else None]


# ---------------------------------------------------------------- the report


def test_clean_trace_passes_every_check_and_fills_every_section(tmp_path):
    record, trace = make_decision()
    text = report(tmp_path, [trace], [record])

    assert "Fetched from Meko on:** December 7, 2026" in text
    assert "| Escalate | a named person must review it before it can go ahead | 1 |" in text
    row = ("| PR-014 | November 12, 2026 | Daniel Okafor | Keystone Safety Gear | $850.00 | "
           "Escalate | E6 (possible split purchase) | Procurement Manager | conv-1 |")
    assert row in text
    assert "| E6 (possible split purchase) | 1 | PR-014 |" in section(text, 4)
    assert "| Procurement Manager | 1 | PR-014 |" in section(text, 5)
    assert "| Code (a calculation or lookup) | 10 |" in text
    assert "| AI model (a judgement on the wording) | 2 |" in text
    assert "Cases where code overruled the AI model:** none" in text
    assert "| PR-014 | 3 |" in section(text, 7) and "| PR-013 |" in section(text, 7)
    assert "| Read by the model (input) | 1,200 |" in text
    assert "does not include token counts" in text
    integrity = section(text, 9)
    assert integrity.count("| 1 of 1 | Pass |") == 4
    assert "**Exceptions:** none." in integrity
    assert "**1 of 1 decisions match the answer key**" in section(text, 11)
    assert "Test verification only" in section(text, 11)


def test_every_overrule_is_listed(tmp_path):
    # The model says R2 applies; code finds the vendor approved and overrules it.
    record, trace = make_decision(applies=("E6", "R2"))
    text = section(report(tmp_path, [trace], [record]), 6)
    assert "Cases where code overruled the AI model:** 1." in text
    assert ("- PR-014, R2 (vendor not eligible): the model said the rule applies; code found "
            "it does not apply.") in text


def test_missing_or_out_of_order_steps_are_exceptions(tmp_path):
    record, trace = make_decision()
    missing = copy.deepcopy(trace)
    missing["conversation"]["messages"].pop()            # no Approver step
    text = section(report(tmp_path, [missing], [record]), 9)
    assert "| Each trace has the Intake, Policy and Approver steps, in that order | 0 of 1 |" in text
    assert "- PR-014 (each trace has the intake, policy and approver steps, in that order): " \
           "the trace's steps are intake, policy" in text

    swapped = copy.deepcopy(trace)
    first, second = swapped["conversation"]["messages"][:2]
    first["created_at"], second["created_at"] = second["created_at"], first["created_at"]
    assert "steps are policy, intake, approver" in section(report(tmp_path, [swapped], [record]), 9)


def test_a_rule_not_checked_is_an_exception(tmp_path):
    record, trace = make_decision()
    approver = trace["conversation"]["messages"][2]["output"]
    approver["rule_checks"] = [c for c in approver["rule_checks"] if c["rule"] != "E5"]
    text = section(report(tmp_path, [trace], [record]), 9)
    assert "| All 12 rules were checked | 0 of 1 |" in text
    assert "the Approver step has no check for E5 (conflict of interest)" in text


def test_an_explanation_that_contradicts_the_decision_is_an_exception(tmp_path):
    record, trace = make_decision()
    trace["conversation"]["messages"][2]["output"]["explanation"] = "This request is approved."
    text = section(report(tmp_path, [trace], [record]), 9)
    assert "the decision is ESCALATE but the explanation begins \"This request is approved.\"" in text
    assert "the explanation does not name the reviewer Procurement Manager" in text


def test_a_decision_that_does_not_follow_from_the_checks_is_an_exception(tmp_path):
    record, trace = make_decision()
    output = trace["conversation"]["messages"][2]["output"]
    output.update({"decision": "APPROVE", "rules": [], "reviewers": [],
                   "explanation": "This request is approved."})
    text = section(report(tmp_path, [trace], [record]), 9)
    assert ("the rule checks lead to ESCALATE under E6 (possible split purchase), but the "
            "recorded decision is APPROVE") in text
    assert "the Approver step's label says ESCALATE but its output says APPROVE" in text


def test_a_local_record_that_disagrees_with_meko_is_an_exception(tmp_path):
    record, trace = make_decision()
    changed = copy.deepcopy(record)
    changed["decision"]["decision"] = "APPROVE"
    changed["steps"][1]["message_id"] = "msg-other"
    text = section(report(tmp_path, [trace], [changed]), 9)
    assert "| The local record in runs/ agrees with the Meko trace | 0 of 1 |" in text
    assert "the decision differs" in text and "the policy step's message ID differs" in text

    (tmp_path / "runs" / "PR-014.json").unlink()
    runs = tmp_path / "runs"
    alone = audit_report.build_report([trace], runs, write_key(tmp_path, []))
    assert "there is no local record runs/PR-014.json" in alone


def test_answer_key_differences_are_listed_in_the_test_section_only(tmp_path):
    record, trace = make_decision()
    key = [{"request_id": "PR-014", "decision": "APPROVE", "rules": []},
           {"request_id": "PR-099", "decision": "APPROVE", "rules": []}]
    text = report(tmp_path, [trace], [record], key)
    tests = section(text, 11)
    assert "**0 of 1 decisions match the answer key**" in tests
    assert ("- PR-014: expected APPROVE under none (no rule applied); the trace has ESCALATE "
            "under E6 (possible split purchase).") in tests
    assert "In the answer key but with no trace: PR-099." in tests
    assert "answer key" not in text[:text.index("## 11.")].lower()


def test_report_numbers_come_from_the_traces(tmp_path):
    """Two decisions: the counts add up from what is in the traces."""
    first, first_trace = make_decision("PR-004", applies=("R2",), tier="T2")
    second, second_trace = make_decision()
    text = report(tmp_path, [second_trace, first_trace], [first, second])
    assert "| Reject | the purchase may not go ahead as submitted | 1 |" in text
    assert "| **Total** |  | 2 |" in text
    assert "| Code (a calculation or lookup) | 20 |" in text
    assert "| Read by the model (input) | 2,400 |" in text
    # Sorted by request date: PR-004 (November 4) before PR-014 (November 12).
    assert text.index("| PR-004 | November 4, 2026") < text.index("| PR-014 | November 12, 2026")


OLD_STYLE = ("This request is not rejected, but it must be reviewed by the Procurement Manager "
             "before it can go ahead. With PR-013, the combined amount is $1,750.00 (tier T2). "
             "The highest tier of any single request is T1, so the combined tier is higher.")


def test_each_explanation_is_quoted_exactly_as_recorded_in_the_trace(tmp_path):
    record, trace = make_decision()
    trace["conversation"]["messages"][2]["output"]["explanation"] = OLD_STYLE
    record["decision"]["explanation"] = OLD_STYLE
    text = section(report(tmp_path, [trace], [record]), 10)
    assert "**As recorded in the trace** (word for word):\n\n> " + OLD_STYLE + "\n" in text
    # Its tier codes are explained by the plain-language key.
    assert ("Key to the recorded text: T1 means orders under $1,000 need no extra sign-off. "
            "T2 means orders of $1,000 to $9,999.99 need a manager's sign-off.") in text


def test_plain_words_come_from_plain_language_and_the_traces(tmp_path):
    """The earlier order's item is read from its own trace, not made up."""
    from agents.plain_language import explain_decision

    earlier, earlier_trace = make_decision("PR-013", applies=(), tier="T1")
    record, trace = make_decision()
    text = section(report(tmp_path, [trace, earlier_trace], [record, earlier]), 10)
    assert ("Daniel Okafor ordered sixty high-visibility vests for $900.00 from the same "
            "vendor 3 days earlier (PR-013, on November 9, 2026).") in text
    decision = trace["conversation"]["messages"][2]["output"]
    expected = explain_decision(decision["decision"], decision["rules"], decision["reviewers"],
                                {c["rule"]: c for c in decision["rule_checks"]},
                                decision["computed_facts"],
                                trace["conversation"]["messages"][0]["output"]["fields"], None,
                                {"PR-013": "Sixty high-visibility vests"})
    assert f"**In plain words:** {expected}" in text

    # Without PR-013's trace the item is unknown, and the report does not invent one.
    alone = section(report(tmp_path, [trace], [record]), 10)
    assert "ordered goods for $900.00" in alone and "vests" not in alone


def test_a_trace_without_an_explanation_says_so(tmp_path):
    record, trace = make_decision()
    del trace["conversation"]["messages"][2]["output"]["explanation"]
    text = section(report(tmp_path, [trace], [record]), 10)
    assert "**As recorded in the trace:** the trace holds no explanation." in text


def test_report_uses_no_bare_rule_ids(tmp_path):
    record, trace = make_decision()
    text = report(tmp_path, [trace], [record])
    for match in re.finditer(r"\b[RE][1-6]\b", text):
        assert re.match(r" \(", text[match.end():match.end() + 2]), \
            text[match.start() - 40:match.end() + 20]


def test_report_imports_neither_meko_nor_the_model():
    source = (audit_report.ROOT / "audit_report.py").read_text(encoding="utf-8")
    assert "meko_client" not in source and "anthropic" not in source


# ---------------------------------------------------------------- fetching


class FakeConversations:
    def __init__(self, fail_on=None, error="free_tier_limit_reached"):
        self.calls = []
        self.fail_on, self.error = fail_on, error

    async def get_conversation(self, conversation_id, limit=100):
        self.calls.append(conversation_id)
        if conversation_id == self.fail_on:
            raise RuntimeError(f"conversation_get returned an error: {self.error}")
        return {"id": conversation_id, "message_count": 0, "messages": []}


def runs_with(tmp_path, ids):
    runs = tmp_path / "runs"
    runs.mkdir()
    for n, rid in enumerate(ids):
        (runs / f"{rid}.json").write_text(json.dumps({"request_id": rid,
                                                      "conversation_id": f"conv-{n}"}))
    return runs


def test_fetch_saves_each_trace_once_and_skips_saved_ones(tmp_path):
    runs, traces = runs_with(tmp_path, ["PR-001", "PR-002", "PR-003"]), tmp_path / "traces"
    traces.mkdir()
    (traces / "PR-002.json").write_text("{}")
    meko = FakeConversations()
    summary = asyncio.run(fetch_traces.fetch_all(meko, runs, traces))
    assert summary == {"saved": ["PR-001", "PR-003"], "skipped": ["PR-002"], "stopped": None}
    assert meko.calls == ["conv-0", "conv-2"]                 # one call each, none for PR-002
    saved = json.loads((traces / "PR-001.json").read_text())
    assert saved["conversation"]["id"] == "conv-0" and saved["fetched_at"]
    assert (traces / "PR-002.json").read_text() == "{}"       # left as it was


def test_fetch_stops_at_a_limit_error_and_keeps_what_it_saved(tmp_path):
    runs, traces = runs_with(tmp_path, ["PR-001", "PR-002", "PR-003"]), tmp_path / "traces"
    meko = FakeConversations(fail_on="conv-1")
    summary = asyncio.run(fetch_traces.fetch_all(meko, runs, traces))
    assert summary["saved"] == ["PR-001"]
    assert summary["stopped"].startswith("PR-002") and "limit" in summary["stopped"]
    assert meko.calls == ["conv-0", "conv-1"]                 # nothing after the limit
    assert sorted(p.name for p in traces.iterdir()) == ["PR-001.json"]


def test_fetch_raises_other_errors(tmp_path):
    runs, traces = runs_with(tmp_path, ["PR-001"]), tmp_path / "traces"
    with pytest.raises(RuntimeError, match="connection reset"):
        asyncio.run(fetch_traces.fetch_all(FakeConversations("conv-0", "connection reset"),
                                           runs, traces))


def test_fetch_calls_only_conversation_get():
    source = (fetch_traces.ROOT / "fetch_traces.py").read_text(encoding="utf-8")
    assert "search_knowledge" not in source and "knowledgebase_search" not in source
    assert "anthropic" not in source.lower()
    client = (fetch_traces.ROOT / "agents" / "meko_client.py").read_text(encoding="utf-8")
    method = client[client.index("async def get_conversation"):]
    method = method[:method.index("async def", 10)]
    assert '"conversation_get"' in method and "include_messages=True" in method


# ---------------------------------------------------------------- user_id removed


class FakeConversationsWithAccount(FakeConversations):
    async def get_conversation(self, conversation_id, limit=100):
        found = await super().get_conversation(conversation_id, limit)
        found["user_id"] = "account-1234"
        found["messages"] = [{"message_id": "m1", "user_id": "account-1234", "input": "kept"}]
        return found


def test_fetch_replaces_user_id_at_every_depth(tmp_path):
    runs, traces = runs_with(tmp_path, ["PR-001"]), tmp_path / "traces"
    asyncio.run(fetch_traces.fetch_all(FakeConversationsWithAccount(), runs, traces))
    text = (traces / "PR-001.json").read_text()
    assert "account-1234" not in text
    saved = json.loads(text)["conversation"]
    assert saved["user_id"] == "[removed]"
    assert saved["messages"][0] == {"message_id": "m1", "user_id": "[removed]", "input": "kept"}


def test_traces_saved_earlier_are_cleaned_once(tmp_path):
    traces = tmp_path / "traces"
    traces.mkdir()
    (traces / "PR-001.json").write_text(json.dumps({"conversation": {"user_id": "account-1234",
                                                                    "id": "c"}}))
    (traces / "PR-002.json").write_text(json.dumps({"conversation": {"user_id": None, "id": "d"}}))
    assert fetch_traces.redact_saved(traces) == 1
    assert json.loads((traces / "PR-001.json").read_text())["conversation"] == \
        {"user_id": "[removed]", "id": "c"}
    assert fetch_traces.redact_saved(traces) == 0              # nothing left to change


def test_report_says_when_the_account_id_was_removed(tmp_path):
    record, trace = make_decision()
    assert "the traces are saved unchanged" in section(report(tmp_path, [trace], [record]), 1)
    trace["conversation"]["user_id"] = "[removed]"
    text = section(report(tmp_path, [trace], [record]), 1)
    assert "in 1 of 1 traces the Meko account identifier was replaced with " \
           "\"[removed]\"" in text


def test_saved_traces_hold_no_account_id():
    for path in sorted((audit_report.ROOT / "traces").glob("PR-*.json")):
        conversation = json.loads(path.read_text(encoding="utf-8"))["conversation"]
        assert conversation.get("user_id") in (None, "[removed]"), path.name


FIELD_NAME_PATTERN = r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b"


def field_names_outside_quotes(text):
    """Field-style names (with underscores) that are not part of text quoted from a trace.

    Allowed: lines quoted from a trace ("> ..."), a name in quotation marks on a key
    line, and file paths such as data/expected_decisions.json.
    """
    found = []
    for line in text.splitlines():
        if line.startswith("> "):
            continue
        for match in re.finditer(FIELD_NAME_PATTERN, line):
            before, after = line[:match.start()], line[match.end():]
            quoted_in_key = (line.startswith("Key to the recorded text:")
                             and before.endswith('"') and after.startswith('" in the quote means'))
            in_path = before.endswith("/") or after.startswith((".json", ".md", "/"))
            if not (quoted_in_key or in_path):
                found.append(match.group(0))
    return found


def test_field_names_appear_only_inside_text_quoted_from_a_trace(tmp_path):
    record, trace = make_decision("PR-012", applies=("E5",))
    recorded = ("The requester's spouse is a co-owner, and the conflict of interest is declared "
                "(conflict_of_interest_declared: true; category: gift_cards).")
    trace["conversation"]["messages"][2]["output"]["explanation"] = recorded
    record["decision"]["explanation"] = recorded
    trace["conversation"]["user_id"] = "[removed]"
    text = report(tmp_path, [trace], [record])
    assert "> " + recorded in text                          # quoted word for word
    assert ('"conflict_of_interest_declared" in the quote means whether the requester '
            "declared a personal or financial tie to the vendor.") in text
    assert '"gift_cards" in the quote means the category gift cards.' in text
    assert field_names_outside_quotes(text) == []


def test_the_real_report_has_no_field_names_outside_quotes():
    path = audit_report.REPORT
    if not path.exists():
        pytest.skip("run python audit_report.py first")
    assert field_names_outside_quotes(path.read_text(encoding="utf-8")) == []
