"""Offline tests of the "explain this decision" page (explain.py).

They load the page with Streamlit's test runner and read only runs/ and the
policy file. Nothing calls Meko or the model.
"""

import ast
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "explain.py"


def record(request_id):
    return json.loads((ROOT / "runs" / f"{request_id}.json").read_text(encoding="utf-8"))


def load_page(request_id):
    app = AppTest.from_file(str(PAGE), default_timeout=30)
    app.run()
    assert not app.exception, app.exception
    app.selectbox(key="request_id").set_value(request_id).run()
    assert not app.exception, app.exception
    return app


def page_text(app):
    parts = [m.value for m in app.markdown] + [c.value for c in app.caption]
    parts += [b.value for b in app.success] + [b.value for b in app.error] + [b.value for b in app.warning]
    return "\n".join(parts)


@pytest.mark.parametrize("request_id", ["PR-004", "PR-014", "PR-016"])
def test_page_shows_the_recorded_decision(request_id):
    saved = record(request_id)
    decision = saved["decision"]
    app = load_page(request_id)

    assert app.header[0].value == f"Decision: {decision['decision']}"
    text = page_text(app)
    assert decision["explanation"] in text
    for rule in decision["rules"]:
        assert f"**{rule}." in text
    for reviewer in decision["reviewers"]:
        assert reviewer in text
    assert any(c.value == saved["conversation_id"] for c in app.code)


@pytest.mark.parametrize("request_id", ["PR-004", "PR-014", "PR-016"])
def test_checklist_lists_all_12_rules_as_recorded(request_id):
    checks = {c["rule"]: c for c in record(request_id)["decision"]["rule_checks"]}
    app = load_page(request_id)
    checklist = app.dataframe[-1].value
    assert len(checklist) == 12
    for _, row in checklist.iterrows():
        check = checks[row["Rule"].split(".")[0]]
        assert row["Applied"] == ("Yes" if check["applies"] else "No")
        assert row["Settled by"] == ("Code" if check["decided_by"] == "code check" else "AI model")


def test_split_purchase_shows_the_earlier_request_from_memory():
    app = load_page("PR-014")
    assert "PR-013" in page_text(app)
    earlier = [d.value for d in app.dataframe if "Memory ID" in d.value.columns]
    assert earlier and list(earlier[0]["Request"]) == ["PR-013"]


def test_reject_decision_quotes_the_policy_wording():
    app = load_page("PR-004")
    assert "The vendor is not on the Approved Vendor List, or its status is 'suspended'." in page_text(app)


def test_page_does_not_import_meko_or_the_model():
    tree = ast.parse(PAGE.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= {"json", "re", "pathlib", "streamlit"}
