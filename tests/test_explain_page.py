"""Offline tests of the "explain this decision" page (explain.py).

They load the page with Streamlit's test runner. The page reads only local
files (runs/, the policy file and data/purchase_requests.json). Records come in
two formats, and the page must show both: the older ones saved in runs/, and
newer ones such as the two in tests/fixtures/live_run_2026-12-17/ (PR-013 and
PR-014 from the live run on December 17, 2026, with the Intake fields, chunk
text and run tag; user IDs would be replaced by "[removed]", and there were
none). Other new-format records are made with the faked Meko and model.
Nothing calls Meko or the model.
"""

import ast
import asyncio
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agents.plain_language import TIERS, explain_decision, long_date, tier_meaning
from agents.workflow import decide
from test_policy_agent_offline import (POLICY_DOC, REFERENCE_DOC, UNMAPPED_DOC, FakeMeko,
                                       FakeMekoWithSources, FakeModel, findings, load_request)

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "explain.py"
RUNS = ROOT / "runs"
LIVE = Path(__file__).resolve().parent / "fixtures" / "live_run_2026-12-17"


def record(request_id, runs_dir=RUNS):
    return json.loads((runs_dir / f"{request_id}.json").read_text(encoding="utf-8"))


def load_page(request_id):
    app = AppTest.from_file(str(PAGE), default_timeout=30)
    app.run()
    assert not app.exception, app.exception
    if request_id:
        app.selectbox(key="request_id").set_value(request_id).run()
    assert not app.exception, app.exception
    return app


def table_with(app, column):
    tables = [d.value for d in app.dataframe if column in d.value.columns]
    assert len(tables) == 1
    return tables[0]


def page_text(app):
    """All the text on the page, with the escaped dollar signs shown as "$"."""
    parts = [m.value for m in app.markdown] + [c.value for c in app.caption]
    parts += [b.value for b in app.success] + [b.value for b in app.error] + [b.value for b in app.warning]
    return "\n".join(parts).replace("\\$", "$")


ALL_IDS = [f"PR-{n:03d}" for n in range(1, 20)]
REQUESTS = {r["request_id"]: r for r in json.loads(
    (ROOT / "data" / "purchase_requests.json").read_text(encoding="utf-8"))}


def plain_explanation(request_id, runs_dir=RUNS):
    saved = record(request_id, runs_dir)
    decision = saved["decision"]
    return explain_decision(decision["decision"], decision["rules"], decision["reviewers"],
                            {c["rule"]: c for c in decision["rule_checks"]},
                            decision["computed_facts"], saved.get("request") or REQUESTS[request_id],
                            saved["memories"], {rid: r["item"] for rid, r in REQUESTS.items()})


# Older records in runs/ and new records from the live run on December 17, 2026.
CASES = [pytest.param(RUNS, i, id=f"old-{i}") for i in ("PR-004", "PR-014", "PR-016")] + \
        [pytest.param(LIVE, i, id=f"live-{i}") for i in ("PR-013", "PR-014")]


def use_runs(monkeypatch, runs_dir):
    if runs_dir != RUNS:
        monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(runs_dir))


@pytest.mark.parametrize("runs_dir, request_id", CASES)
def test_page_shows_the_recorded_decision(runs_dir, request_id, monkeypatch):
    use_runs(monkeypatch, runs_dir)
    saved = record(request_id, runs_dir)
    decision = saved["decision"]
    app = load_page(request_id)

    assert app.header[0].value == f"Decision: {decision['decision']}"
    text = page_text(app)
    plain = plain_explanation(request_id, runs_dir)
    assert f"**In plain words:** {plain}" in text
    assert decision["explanation"] in text
    # Older records hold older wording, which is also shown word for word, labelled.
    # A new record's saved explanation is the plain one, so it is not repeated.
    differs = decision["explanation"] != plain
    if "run_tag" in saved:
        assert not differs
    assert ("Explanation as recorded in the trace" in text) == differs
    for rule in decision["rules"]:
        assert f"**{rule}." in text
    for reviewer in decision["reviewers"]:
        assert reviewer in text
    assert any(c.value == saved["conversation_id"] for c in app.code)


@pytest.mark.parametrize("runs_dir, request_id", CASES)
def test_checklist_lists_all_12_rules_as_recorded(runs_dir, request_id, monkeypatch):
    use_runs(monkeypatch, runs_dir)
    checks = {c["rule"]: c for c in record(request_id, runs_dir)["decision"]["rule_checks"]}
    app = load_page(request_id)
    checklist = table_with(app, "Applied")
    assert len(checklist) == 12
    for _, row in checklist.iterrows():
        check = checks[row["Rule"].split(".")[0]]
        assert row["Applied"] == ("Yes" if check["applies"] else "No")
        assert row["Settled by"] == ("Code" if check["decided_by"] == "code check" else "AI model")


def test_split_purchase_shows_the_earlier_request_from_memory():
    app = load_page("PR-014")
    assert "PR-013" in page_text(app)
    assert list(table_with(app, "Memory ID")["Request"]) == ["PR-013"]


def test_reject_decision_quotes_the_policy_wording():
    app = load_page("PR-004")
    assert "The vendor is not on the Approved Vendor List, or its status is \"suspended\"." in page_text(app)


def imports_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported |= {f"{node.module}.{a.name}" if node.module == "agents" else node.module
                         for a in node.names}
    return imported


def test_page_does_not_import_meko_or_the_model():
    assert imports_of(PAGE) <= {"json", "os", "re", "pathlib", "streamlit",
                                "agents.plain_language"}
    assert imports_of(ROOT / "agents" / "plain_language.py") <= {"re"}


@pytest.mark.parametrize("runs_dir, request_id", CASES)
def test_summary_comes_from_the_record_or_the_requests_file(runs_dir, request_id, monkeypatch):
    use_runs(monkeypatch, runs_dir)
    saved = record(request_id, runs_dir)
    raw = saved.get("request") or load_request(request_id)
    text = page_text(load_page(request_id))
    for field in ("requester", "department", "vendor", "item", "justification"):
        assert raw[field] in text
    assert long_date(raw["request_date"]) in text
    if "request" in saved:          # new records hold the fields Intake extracted
        assert "the fields the Intake agent extracted, saved in the record" in text
        assert "data/purchase_requests.json" not in text
    else:                           # older records: the fields come from the requests file
        assert "data/purchase_requests.json" in text


def test_current_record_shows_queries_and_chunk_ids_in_a_collapsed_section():
    saved = record("PR-004")
    app = load_page("PR-004")
    technical = [e for e in app.expander if e.label.startswith("Technical details")]
    assert len(technical) == 1
    ids = table_with(app, "Chunk IDs")
    assert list(ids["Search"]) == [r["query"] for r in saved["retrieval"]]
    assert list(ids["Chunk IDs"]) == [", ".join(r["chunk_ids"]) for r in saved["retrieval"]]


def test_new_record_shows_intake_fields_and_chunk_text_with_its_source(tmp_path, monkeypatch):
    raw = {**load_request("PR-004"), "item": "Forklift lease, as saved by Intake"}
    new = asyncio.run(decide(raw, FakeMekoWithSources(), FakeModel(findings({"R2"})), "test-model"))
    (tmp_path / "PR-004.json").write_text(json.dumps(new), encoding="utf-8")
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(tmp_path))

    app = load_page(None)
    text = page_text(app)
    assert app.header[0].value == "Decision: REJECT"
    assert "Forklift lease, as saved by Intake" in text          # from the record, not the file
    assert "saved in the record" in text
    assert f"From:** reference_data.json (document ID {REFERENCE_DOC})" in text
    assert f"From:** procurement_policy.md (document ID {POLICY_DOC})" in text
    lines = [m.value for m in app.markdown]
    assert f"**From:** document ID {UNMAPPED_DOC}" in lines       # unmapped: ID only
    shown_code = [c.value for c in app.code]
    assert all(c["text"].strip() in shown_code for c in new["chunks"])  # st.code trims the end


def test_chunk_without_a_document_id_says_so(tmp_path, monkeypatch):
    new = asyncio.run(decide(load_request("PR-004"), FakeMeko(), FakeModel(findings({"R2"})),
                             "test-model"))
    (tmp_path / "PR-004.json").write_text(json.dumps(new), encoding="utf-8")
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(tmp_path))
    assert "From:** no document ID given by Meko" in page_text(load_page(None))


# ---------------------------------------------------------------- plain wording


def test_pr014_explanation_names_the_earlier_order_and_meko_memory():
    expected = ("This request is not rejected, but it must be reviewed by the Procurement "
                "Manager before it can go ahead. Daniel Okafor ordered sixty high-visibility "
                "vests for $900.00 from the same vendor 3 days earlier (PR-013, on November 9, "
                "2026). Together the two orders come to $1,750.00. Orders of $1,000 or more "
                "need a manager's sign-off, and each order alone is under that, so this may "
                "be one purchase split in two. The earlier order was found in Meko's memory.")
    assert plain_explanation("PR-014") == expected
    text = page_text(load_page("PR-014"))
    for words in ("PR-013", "$900.00", "$1,750.00", "Meko's memory"):
        assert words in text.split("**In plain words:** ")[1].split("\n")[0], words


def test_every_fact_in_pr014_comes_from_the_record_or_the_requests_file():
    saved, earlier = record("PR-014"), REQUESTS["PR-013"]
    facts = saved["decision"]["computed_facts"]
    text = plain_explanation("PR-014")
    assert earlier["requester"] == REQUESTS["PR-014"]["requester"] == "Daniel Okafor"
    assert f"${facts['earlier_requests_same_requester_and_vendor_within_7_days'][0]['amount_usd']:,.2f}" in text
    assert f"${facts['combined_amount_usd']:,.2f}" in text
    assert earlier["item"] in saved["memories"][0] and earlier["item"].lower() in text
    for amount in re.findall(r"\$[\d,]+\.\d\d", text):
        assert amount in ("$900.00", "$1,750.00")
    assert "$1,000 or more" in text                       # the threshold, from the policy


@pytest.mark.parametrize("request_id", ALL_IDS)
def test_no_explanation_states_the_same_amount_twice(request_id):
    amounts = re.findall(r"\$[\d,]+(?:\.\d\d)?\b", plain_explanation(request_id))
    assert len(amounts) == len(set(amounts)), amounts


def test_dates_are_written_out_and_items_read_naturally():
    from agents.plain_language import long_date, natural_item
    assert long_date("2026-11-12") == "November 12, 2026"
    assert long_date("2026-11-09") == "November 9, 2026"
    assert long_date("not a date") == "not a date"
    assert natural_item("Sixty high-visibility vests") == "sixty high-visibility vests"
    assert natural_item("Bulk order of corrugated shipping boxes") == \
        "a bulk order of corrugated shipping boxes"
    assert natural_item("Annual supply of stretch wrap") == "an annual supply of stretch wrap"
    assert natural_item("Printer paper and toner cartridges") == "printer paper and toner cartridges"
    assert natural_item("Four Corvid C14 standard laptops", "Corvid Systems") == \
        "four Corvid C14 standard laptops"
    assert natural_item("Lanternsoft Office Suite license", "Lanternsoft").startswith("a Lanternsoft")
    assert natural_item("GPU workstation") == "a GPU workstation"
    text = page_text(load_page("PR-014"))
    assert "**Request date:** November 12, 2026" in text
    assert "2026-11-12" not in text and "2026-11-09" not in text


@pytest.mark.parametrize("request_id", ALL_IDS)
def test_no_explanation_contains_a_bare_tier_code(request_id):
    for text in (plain_explanation(request_id),):
        assert not re.search(r"\bT[1-4]\b(?! \()", text), text


def split_recorded(app):
    """(page text outside the word-for-word trace text, [(recorded text, its key)])."""
    elements = [m.value.replace("\\$", "$") for m in app.markdown]
    plain_parts, recorded, i = [], [], 0
    while i < len(elements):
        if "as recorded in the trace" in elements[i]:
            plain_parts.append(elements[i])
            key = elements[i + 2] if (i + 2 < len(elements)
                                      and elements[i + 2].startswith("Terms in the recorded")) else ""
            recorded.append((elements[i + 1], key))
            plain_parts.append(key)
            i += 3 if key else 2
        else:
            plain_parts.append(elements[i])
            i += 1
    others = [c.value for c in app.caption] + [b.value for b in app.success]
    others += [b.value for b in app.error] + [b.value for b in app.warning]
    return "\n".join(plain_parts + others).replace("\\$", "$"), recorded


FIELD_NAME = r"\b[a-z]+(?:_[a-z0-9]+)+\b"
FILE_NAME = r"\b[\w/.-]+\.(?:json|md|py)\b"


@pytest.mark.parametrize("runs_dir, request_id", [pytest.param(RUNS, i, id=f"old-{i}") for i in ALL_IDS]
                         + [pytest.param(LIVE, i, id=f"live-{i}") for i in ("PR-013", "PR-014")])
def test_page_shows_no_bare_tier_code_rule_id_or_field_name(runs_dir, request_id, monkeypatch):
    use_runs(monkeypatch, runs_dir)
    text, recorded = split_recorded(load_page(request_id))
    # A tier code is followed by its meaning, or starts a key entry "T2 means orders ...".
    for match in re.finditer(r"\bT[1-4]\b", text):
        after = text[match.end():match.end() + 15]
        assert after.startswith((" (orders", " means orders")), text[match.start() - 60:match.end() + 40]
    # A rule ID has its name beside it: "E6. Possible ...", "E6 (possible ...", "E2, sole ...".
    for match in re.finditer(r"\b[RE][1-6]\b", text + "".join(r for r, _ in recorded)):
        whole = text + "".join(r for r, _ in recorded)
        assert re.match(r"(\. [A-Z]| \([A-Za-z]|, [a-z])", whole[match.end():match.end() + 3]), \
            whole[match.start() - 60:match.end() + 40]
    # Field names appear only as key entries ("gift_cards means ..."). File names, such as
    # the source of a chunk ("procurement_policy.md"), are fine.
    words = re.sub(FILE_NAME, "", text)
    for match in re.finditer(FIELD_NAME, words):
        assert words[match.end():].startswith(" means "), words[match.start() - 60:match.end() + 40]
    assert "relevant one(s)" not in text
    # Text recorded word for word keeps its codes, and the key below it explains each one.
    for words, key in recorded:
        for code in set(re.findall(r"\bT[1-4]\b", words)):
            assert f"{code} means orders" in key, (code, key)
        for name in set(re.findall(FIELD_NAME, words)):
            assert f"{name} means " in key, (name, key)


def test_tier_meanings_match_the_policy_file():
    policy = (ROOT / "policy" / "procurement_policy.md").read_text(encoding="utf-8")
    rows = dict((m.group(1), (m.group(2), m.group(3)))
                for m in re.finditer(r"^\| (T\d) \| (.+?) \| (.+?) \|$", policy, re.M))
    assert set(rows) == set(TIERS)
    for tier, (amount, extra) in rows.items():
        assert TIERS[tier]["band"].lower() == amount.lower()
        needs = TIERS[tier]["needs"]
        if extra == "None":
            assert needs is None
        else:
            words = lambda t: set(re.findall(r"[a-z]+", t.lower().replace("manager's", "manager")))
            assert words(needs) - {"a"} == words(extra) - {"a"}, tier
    assert tier_meaning("T2") == "orders of $1,000 to $9,999.99 need a manager's sign-off"


def test_memory_search_names_the_request_found_or_says_none():
    text = page_text(load_page("PR-014"))
    assert ('Found one earlier request by Daniel Okafor to Keystone Safety Gear in the 7 days '
            'before: PR-013, dated November 9, 2026, $900.00, for sixty high-visibility vests. '
            "It came from Meko's memory.") in text
    assert "relevant one(s)" not in text
    requester, vendor = REQUESTS["PR-004"]["requester"], REQUESTS["PR-004"]["vendor"]
    where = "this run's memories in Meko hold" if "run_tag" in record("PR-004") else "Meko's memory holds"
    assert (f"None was found: {where} no earlier request by {requester} to {vendor} "
            "in the 7 days before this one.") in page_text(load_page("PR-004"))


def test_agent_steps_are_normal_text():
    app = load_page("PR-014")
    steps = [m.value for m in app.markdown if m.value.startswith("**Step ")]
    assert len(steps) == 3
    for step in steps:
        assert ":" + "small" not in step and ":gray" not in step and "<" not in step
        assert step not in [c.value for c in app.caption]
    # Dollar signs are escaped so Streamlit does not render text between them as maths.
    assert "\\$900.00" in steps[1]


# ---------------------------------------------------------------- records from runs with a tag


def test_live_examples_hold_no_account_identifier():
    for path in LIVE.glob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert all(m == '"[removed]"' for m in re.findall(r'"user_id":\s*("[^"]*"|null)', text)), path
        assert "@" not in text, path


def test_live_pr014_memory_search_names_the_run_and_what_was_set_aside(monkeypatch):
    use_runs(monkeypatch, LIVE)
    saved = record("PR-014", LIVE)
    app = load_page("PR-014")
    text = page_text(app)
    assert (f"This decision was made in run {saved['run_tag']}. The search covered only the "
            "memories stored in that run, so memories left in Meko by earlier runs were not used. "
            "Meko returned 5 stored memories: 1 decision memory stored earlier in this run, and 4 "
            "other notes without this run's tag (such as notes Meko writes on its own), which "
            "code set aside.") in text
    assert "Searched Meko's memory (this run only)" in text
    assert "so later requests in the same run can find it" in text
    (earlier,) = saved["decision"]["computed_facts"]["earlier_requests_same_requester_and_vendor_within_7_days"]
    assert list(table_with(app, "Memory ID")["Memory ID"]) == [earlier["memory_id"]]
    assert saved["memory_run_conversation_id"] in [c.value for c in app.code]
    assert f"(run {saved['run_tag']})" in text


def test_live_pr013_says_this_runs_memories_hold_no_earlier_request(monkeypatch):
    use_runs(monkeypatch, LIVE)
    text = page_text(load_page("PR-013"))
    assert ("None was found: this run's memories in Meko hold no earlier request by Daniel "
            "Okafor to Keystone Safety Gear in the 7 days before this one.") in text
    assert "Meko returned 0 stored memories: 0 decision memories" in text


def test_live_record_shows_chunk_text_and_its_source_file(monkeypatch):
    use_runs(monkeypatch, LIVE)
    saved = record("PR-014", LIVE)
    app = load_page("PR-014")
    text = page_text(app)
    assert "From:** reference_data.json (document ID" in text
    assert "From:** procurement_policy.md (document ID" in text
    shown_code = [c.value for c in app.code]
    assert all(c["text"].strip() in shown_code for c in saved["chunks"])


def test_ignored_count_is_read_under_either_field_name(tmp_path, monkeypatch):
    """The live examples were saved before memories_from_other_runs_ignored was renamed."""
    saved = record("PR-014", LIVE)
    assert "memories_from_other_runs_ignored" in saved
    renamed = {k: v for k, v in saved.items() if k != "memories_from_other_runs_ignored"}
    renamed["memories_ignored_without_this_run_tag"] = saved["memories_from_other_runs_ignored"]
    (tmp_path / "PR-014.json").write_text(json.dumps(renamed), encoding="utf-8")
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(tmp_path))
    assert "and 4 other notes without this run's tag" in page_text(load_page("PR-014"))


def test_record_without_a_run_tag_keeps_the_older_memory_wording(tmp_path, monkeypatch):
    untagged = {k: v for k, v in record("PR-014", LIVE).items()
                if k not in ("run_tag", "memory_run_conversation_id", "memories_from_this_run",
                             "memories_from_other_runs_ignored")}
    untagged["memories_searched"] = 165
    (tmp_path / "PR-014.json").write_text(json.dumps(untagged), encoding="utf-8")
    monkeypatch.setenv("EXPLAIN_RUNS_DIR", str(tmp_path))
    text = page_text(load_page("PR-014"))
    assert "Meko returned 165 stored memories. Code kept only earlier requests" in text
    assert "this run" not in text
