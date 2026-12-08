"""Offline tests of the "explain this decision" page (explain.py).

They load the page with Streamlit's test runner. The page reads only local
files (runs/, the policy file and data/purchase_requests.json); records in the
new format are made with the faked Meko and model. Nothing calls Meko or the model.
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


def record(request_id):
    return json.loads((ROOT / "runs" / f"{request_id}.json").read_text(encoding="utf-8"))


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


def plain_explanation(request_id):
    saved = record(request_id)
    decision = saved["decision"]
    return explain_decision(decision["decision"], decision["rules"], decision["reviewers"],
                            {c["rule"]: c for c in decision["rule_checks"]},
                            decision["computed_facts"], REQUESTS[request_id], saved["memories"],
                            {rid: r["item"] for rid, r in REQUESTS.items()})


@pytest.mark.parametrize("request_id", ["PR-004", "PR-014", "PR-016"])
def test_page_shows_the_recorded_decision(request_id):
    saved = record(request_id)
    decision = saved["decision"]
    app = load_page(request_id)

    assert app.header[0].value == f"Decision: {decision['decision']}"
    text = page_text(app)
    assert f"**In plain words:** {plain_explanation(request_id)}" in text
    # The saved wording differs, so it is also shown word for word, labelled.
    assert decision["explanation"] in text
    assert "Explanation as recorded in the trace" in text
    for rule in decision["rules"]:
        assert f"**{rule}." in text
    for reviewer in decision["reviewers"]:
        assert reviewer in text
    assert any(c.value == saved["conversation_id"] for c in app.code)


@pytest.mark.parametrize("request_id", ["PR-004", "PR-014", "PR-016"])
def test_checklist_lists_all_12_rules_as_recorded(request_id):
    checks = {c["rule"]: c for c in record(request_id)["decision"]["rule_checks"]}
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


@pytest.mark.parametrize("request_id", ["PR-004", "PR-014", "PR-016"])
def test_summary_of_a_current_record_comes_from_the_requests_file(request_id):
    raw = load_request(request_id)
    text = page_text(load_page(request_id))
    for field in ("requester", "department", "vendor", "item", "justification"):
        assert raw[field] in text
    assert long_date(raw["request_date"]) in text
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


@pytest.mark.parametrize("request_id", ALL_IDS)
def test_page_shows_no_bare_tier_code_rule_id_or_field_name(request_id):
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
    # Field names appear only as key entries ("gift_cards means ..."). File names are fine.
    words = text.replace("data/purchase_requests.json", "")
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
    assert (f"None was found: Meko's memory holds no earlier request by {requester} to {vendor} "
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
