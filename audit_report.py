"""Write an audit report from the Meko traces saved by fetch_traces.py.

Reads traces/<request_id>.json (Meko conversation_get results) and writes
reports/audit_report.md for an auditor with no technical background.

Every number in the report is computed from the traces, with two stated
exceptions: the comparison with the local records in runs/ (an integrity
check, which needs those records), and token counts, which Meko's
conversation record does not include, so they are read from runs/ and
labelled as such. The test-verification section at the end compares the
decisions with the answer key, data/expected_decisions.json; it is for testing
only and is not part of the audit evidence.

Nothing here calls Meko or the model.

Usage:  python audit_report.py
"""

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from agents.plain_language import (explain_decision, field_key, knowledge_mode_name,
                                   long_date, rule_label, tier_key)

ROOT = Path(__file__).resolve().parent
TRACES = ROOT / "traces"
RUNS = ROOT / "runs"
EXPECTED = ROOT / "data" / "expected_decisions.json"
REPORT = ROOT / "reports" / "audit_report.md"

RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "E1", "E2", "E3", "E4", "E5", "E6"]
ROLES = ["intake", "policy", "approver"]


# ---------------------------------------------------------------- reading traces


def as_data(value):
    """Meko returns message fields as parsed JSON; accept JSON text too."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def load_traces(traces_dir=TRACES):
    traces = []
    for path in sorted(Path(traces_dir).glob("PR-*.json")):
        traces.append(json.loads(path.read_text(encoding="utf-8")))
    return traces


def parse(trace):
    """The parts of one trace the report uses."""
    conversation = trace.get("conversation") or {}
    messages = sorted(conversation.get("messages") or [], key=lambda m: m.get("created_at") or "")
    steps = []
    for message in messages:
        metadata = as_data(message.get("metadata")) or {}
        steps.append({
            "role": metadata.get("agent_role") if isinstance(metadata, dict) else None,
            "step": metadata.get("step") if isinstance(metadata, dict) else None,
            "metadata": metadata if isinstance(metadata, dict) else {},
            "input": as_data(message.get("input")),
            "output": as_data(message.get("output")),
            "message_id": message.get("message_id"),
            "created_at": message.get("created_at"),
        })
    by_role = {}
    for step in steps:
        by_role.setdefault(step["role"], step)

    intake = by_role.get("intake") or {}
    policy = by_role.get("policy") or {}
    approver = by_role.get("approver") or {}
    intake_out = intake.get("output") if isinstance(intake.get("output"), dict) else {}
    fields = intake_out.get("fields") or (intake.get("input") if isinstance(intake.get("input"), dict) else {})
    policy_out = policy.get("output") if isinstance(policy.get("output"), dict) else {}
    decision = approver.get("output") if isinstance(approver.get("output"), dict) else {}
    return {
        "request_id": trace.get("request_id"),
        "conversation_id": trace.get("conversation_id") or conversation.get("id"),
        "fetched_at": trace.get("fetched_at"),
        "message_count": conversation.get("message_count", len(messages)),
        "steps": steps,
        "fields": fields or {},
        "policy": policy,
        "policy_out": policy_out,
        "decision": decision,
        "approver_metadata": approver.get("metadata") or {},
    }


# ---------------------------------------------------------------- formatting


def money(value):
    return "not recorded" if value is None else f"${float(value):,.2f}"


def plain_rules(rules):
    return "; ".join(rule_label(r) for r in rules) or "none (no rule applied)"


def cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return lines


def date_of(timestamp):
    return long_date(str(timestamp or "")[:10])


# ---------------------------------------------------------------- integrity checks


def check_steps(item):
    roles = [s["role"] for s in item["steps"]]
    numbers = [s["step"] for s in item["steps"]]
    if roles == ROLES and numbers == [1, 2, 3]:
        return None
    return (f"the trace's steps are {', '.join(str(r) for r in roles) or 'missing'} "
            f"(step numbers {', '.join(str(n) for n in numbers) or 'none'}); expected intake, "
            f"policy and approver as steps 1, 2 and 3, in that order")


def check_all_rules(item):
    problems = []
    for name, checks in (("Policy", item["policy_out"].get("rule_checks")),
                         ("Approver", item["decision"].get("rule_checks"))):
        found = [c.get("rule") for c in checks or []]
        missing = [r for r in RULE_IDS if r not in found]
        if missing:
            problems.append(f"the {name} step has no check for {plain_rules(missing)}")
        repeated = sorted({r for r in found if found.count(r) > 1})
        if repeated:
            problems.append(f"the {name} step checks {plain_rules(repeated)} more than once")
    not_checked = item["decision"].get("rules_not_checked") or []
    if not_checked:
        problems.append(f"the Approver lists rules not checked: {plain_rules(not_checked)}")
    return "; ".join(problems) or None


def expected_outcome(rule_checks):
    """The decision the policy's order gives for a set of rule checks."""
    applied = [c["rule"] for c in rule_checks or [] if c.get("applies")]
    reject = [r for r in RULE_IDS if r in applied and r.startswith("R")]
    escalate = [r for r in RULE_IDS if r in applied and r.startswith("E")]
    if reject:
        return "REJECT", reject
    if escalate:
        return "ESCALATE", escalate
    return "APPROVE", []


def check_explanation(item):
    decision = item["decision"]
    outcome = decision.get("decision")
    text = decision.get("explanation") or ""
    problems = []
    openings = {"REJECT": "This request is rejected.",
                "ESCALATE": "This request is not rejected, but it must be reviewed by",
                "APPROVE": "This request is approved."}
    if outcome not in openings:
        problems.append(f"the decision is recorded as {outcome!r}")
    elif not text.startswith(openings[outcome]):
        problems.append(f"the decision is {outcome} but the explanation begins "
                        f"\"{text[:70]}\"")
    for reviewer in decision.get("reviewers") or []:
        if reviewer not in text:
            problems.append(f"the explanation does not name the reviewer {reviewer}")
    should, rules = expected_outcome(decision.get("rule_checks"))
    if (should, rules) != (outcome, decision.get("rules") or []):
        problems.append(f"the rule checks lead to {should} under {plain_rules(rules)}, but "
                        f"the recorded decision is {outcome} under "
                        f"{plain_rules(decision.get('rules') or [])}")
    meta = item["approver_metadata"]
    if meta and meta.get("decision") not in (None, outcome):
        problems.append(f"the Approver step's label says {meta.get('decision')} but its "
                        f"output says {outcome}")
    return "; ".join(problems) or None


def check_local_record(item, runs_dir):
    path = Path(runs_dir) / f"{item['request_id']}.json"
    if not path.exists():
        return f"there is no local record runs/{item['request_id']}.json"
    local = json.loads(path.read_text(encoding="utf-8"))
    ours, theirs = local.get("decision") or {}, item["decision"]
    problems = []
    if local.get("conversation_id") != item["conversation_id"]:
        problems.append("the Meko conversation ID differs")
    for key, name in (("decision", "decision"), ("rules", "deciding rules"),
                      ("reviewers", "reviewers"), ("explanation", "explanation")):
        if ours.get(key) != theirs.get(key):
            problems.append(f"the {name} differs")

    def summary(checks):
        return [(c.get("rule"), c.get("applies"), c.get("decided_by")) for c in checks or []]
    if summary(ours.get("rule_checks")) != summary(theirs.get("rule_checks")):
        problems.append("the rule checks differ")
    local_ids = {s.get("agent_role"): s.get("message_id") for s in local.get("steps") or []}
    trace_ids = {s["role"]: s["message_id"] for s in item["steps"]}
    for role in ROLES:
        if local_ids.get(role) != trace_ids.get(role):
            problems.append(f"the {role} step's message ID differs")
    if (ours.get("computed_facts") or {}).get("amount_usd") != \
            (theirs.get("computed_facts") or {}).get("amount_usd"):
        problems.append("the amount differs")
    return "; ".join(problems) or None


INTEGRITY = [
    ("Each trace has the Intake, Policy and Approver steps, in that order", check_steps),
    ("All 12 rules were checked", check_all_rules),
    ("The explanation matches the decision, and the decision follows from the rule checks",
     check_explanation),
    ("The local record in runs/ agrees with the Meko trace", None),
]


# ---------------------------------------------------------------- the report


def plain_explanation(item, items_by_id):
    """The decision in plain words, from the trace, by the same code as the explain page.

    Earlier requests named under the split-purchase rule take their item from
    their own trace (`items_by_id`), so every fact comes from the trace data.
    """
    decision = item["decision"]
    checks = {c.get("rule"): c for c in decision.get("rule_checks") or []}
    return explain_decision(decision.get("decision"), decision.get("rules") or [],
                            decision.get("reviewers") or [], checks,
                            decision.get("computed_facts"), item["fields"], None, items_by_id)


def quoted_field_key(text):
    """Key entries for field names in recorded text, each name kept in quotation marks
    as a quote from the trace: "gift_cards" in the quote means the category gift cards."""
    entries = []
    for line in field_key(text):
        name, _, meaning = line.partition(" means ")
        entries.append(f'"{name}" in the quote means {meaning}')
    return entries


def quoted(text):
    """Text as a Markdown quote, unchanged: each line prefixed with "> "."""
    return ["> " + line for line in (text or "").split("\n")]


def explained(item, items_by_id):
    decision = item["decision"]
    recorded = decision.get("explanation")
    lines = [f"### {item['request_id']}: {(decision.get('decision') or 'not recorded').title()}", "",
             f"**In plain words:** {plain_explanation(item, items_by_id)}", ""]
    if recorded:
        lines += ["**As recorded in the trace** (word for word):", ""] + quoted(recorded) + [""]
        key = tier_key(recorded) + quoted_field_key(recorded)
        if key:
            lines += ["Key to the recorded text: " + " ".join(key), ""]
    else:
        lines += ["**As recorded in the trace:** the trace holds no explanation.", ""]
    return lines


def build_report(traces, runs_dir=RUNS, expected_path=EXPECTED, generated_at=None):
    items = sorted((parse(t) for t in traces),
                   key=lambda i: (str(i["fields"].get("request_date") or ""), i["request_id"]))
    generated_at = generated_at or datetime.now(timezone.utc)
    n = len(items)
    out = ["# Procurement decisions: audit report", ""]
    out.append(f"Generated on {long_date(generated_at.date().isoformat())} (UTC) from the decision "
               f"traces stored in Meko. Harbor Ridge Distribution is a fictional company; all "
               f"requests, people and vendors are sample data.")
    out.append("")

    # 1. Scope and sources
    fetched = sorted({date_of(i["fetched_at"]) for i in items if i["fetched_at"]})
    decided = sorted(s["created_at"] for i in items for s in i["steps"] if s["created_at"])
    request_dates = sorted(str(i["fields"].get("request_date")) for i in items
                           if i["fields"].get("request_date"))
    out += ["## 1. What was audited and where the data came from", ""]
    out.append(f"- **Decisions audited:** {n} purchase requests"
               + (f", dated {long_date(request_dates[0])} to {long_date(request_dates[-1])}."
                  if request_dates else "."))
    out.append("- **Source:** one Meko conversation per request. Each conversation is the trace "
               "of one decision: the Intake, Policy and Approver agents each recorded their own "
               "step in it. The traces were read with Meko's call for reading back a stored "
               "conversation, with all its messages, and saved in the traces folder.")
    redacted = sum(1 for t in traces if (t.get("conversation") or {}).get("user_id") == "[removed]")
    if redacted:
        out.append(f"- **One change from what Meko returned:** in {redacted} of {n} traces the "
                   "Meko account identifier was replaced with \"[removed]\" before "
                   "saving, so the account is not published. It plays no part in any decision "
                   "or check; everything else is saved as Meko returned it.")
    else:
        out.append("- **Changes from what Meko returned:** none; the traces are saved unchanged.")
    out.append(f"- **Fetched from Meko on:** {', '.join(fetched) or 'not recorded'} (UTC).")
    if decided:
        out.append(f"- **Decisions were made on:** {', '.join(sorted({date_of(d) for d in decided}))} (UTC).")
    out.append("- **Other sources:** none for the audit figures, except where a section says "
               "otherwise (the local-record check and the token counts).")
    out.append("")

    # 2. Counts
    outcomes = Counter(i["decision"].get("decision") or "not recorded" for i in items)
    out += ["## 2. Decisions at a glance", ""]
    out += table(["Decision", "Meaning", "Requests"], [
        ["Approve", "the purchase may go ahead", outcomes.get("APPROVE", 0)],
        ["Reject", "the purchase may not go ahead as submitted", outcomes.get("REJECT", 0)],
        ["Escalate", "a named person must review it before it can go ahead",
         outcomes.get("ESCALATE", 0)],
    ] + ([["Not recorded", "the trace has no final decision", outcomes["not recorded"]]]
         if outcomes.get("not recorded") else []) + [["**Total**", "", n]])
    out.append("")

    # 3. All decisions
    out += ["## 3. Every decision", ""]
    rows = []
    for i in items:
        f, d = i["fields"], i["decision"]
        rows.append([i["request_id"], long_date(f.get("request_date")) or "not recorded",
                     f.get("requester") or "not recorded", f.get("vendor") or "not recorded",
                     money(f.get("amount_usd")), (d.get("decision") or "not recorded").title(),
                     plain_rules(d.get("rules") or []),
                     ", ".join(d.get("reviewers") or []) or "none", i["conversation_id"]])
    out += table(["Request", "Date", "Requester", "Vendor", "Amount", "Decision",
                  "Deciding rules", "Reviewer", "Meko conversation ID"], rows)
    out.append("")

    # 4. Rules that decided requests
    used = Counter(r for i in items for r in i["decision"].get("rules") or [])
    out += ["## 4. How often each rule decided a request", "",
            "Rules starting with R reject a request; rules starting with E send it to a "
            "reviewer. A request can be decided by more than one rule.", ""]
    out += table(["Rule", "Requests it decided", "Which"], [
        [rule_label(r), used.get(r, 0),
         ", ".join(i["request_id"] for i in items if r in (i["decision"].get("rules") or []))
         or "none"] for r in RULE_IDS])
    out.append("")

    # 5. Escalations by reviewer
    by_reviewer = {}
    for i in items:
        if i["decision"].get("decision") == "ESCALATE":
            for reviewer in i["decision"].get("reviewers") or ["no reviewer named"]:
                by_reviewer.setdefault(reviewer, []).append(i["request_id"])
    out += ["## 5. Escalations by reviewer", ""]
    if by_reviewer:
        out += table(["Reviewer", "Requests to review", "Which"],
                     [[r, len(ids), ", ".join(ids)] for r, ids in sorted(by_reviewer.items())])
        out.append("")
        out.append(f"{outcomes.get('ESCALATE', 0)} requests were escalated. A request with two "
                   f"escalation rules can go to two reviewers, so the reviewer counts can add up "
                   f"to more than that.")
    else:
        out.append("No request was escalated.")
    out.append("")

    # 6. Code versus model
    checks = [c for i in items for c in i["decision"].get("rule_checks") or []]
    by = Counter(c.get("decided_by") for c in checks)
    out += ["## 6. Who settled each rule check: code or the AI model", "",
            "For every request each of the 12 rules is checked. Code settles a rule when it "
            "is a matter of arithmetic or looking something up (amounts, budgets, the vendor "
            "list). The AI model settles the rules that need a judgement on the wording "
            "(whether an item is prohibited, and conflicts of interest). The model also "
            "checks every rule; where it disagrees with code, code wins and the disagreement "
            "is recorded.", ""]
    out += table(["Settled by", "Rule checks"], [
        ["Code (a calculation or lookup)", by.get("code check", 0)],
        ["AI model (a judgement on the wording)", by.get("model", 0)],
    ] + [[f"Other: {k}", v] for k, v in by.items() if k not in ("code check", "model")]
      + [["**Total**", len(checks)]])
    out.append("")
    model_rules = Counter(c.get("rule") for c in checks if c.get("decided_by") == "model")
    if model_rules:
        out.append("Rules the AI model settled: " + "; ".join(
            f"{rule_label(r)} in {k} requests" for r, k in sorted(model_rules.items())) + ".")
        out.append("")
    overrules = [(i["request_id"], o) for i in items
                 for o in i["decision"].get("model_overruled_by_code_checks") or []]
    out.append("**Cases where code overruled the AI model:** "
               + (f"{len(overrules)}." if overrules else "none. In every rule check that code "
                  "settled, the AI model reached the same answer."))
    for request_id, o in overrules:
        said = "applies" if o.get("model_said") else "does not apply"
        code = "applies" if o.get("code_check_says") else "does not apply"
        out.append(f"- {request_id}, {rule_label(o.get('rule'))}: the model said the rule "
                   f"{said}; code found it {code}. Code's reason: {o.get('reason')}")
    out.append("")

    # 7. Meko use
    out += ["## 7. Meko use per decision", "",
            "Pieces of the knowledge base are the parts of the policy and reference data "
            "(budgets, vendor list, IT catalog) that Meko returned and the Policy agent used. "
            "Memories are Meko's stored notes of earlier decisions; the Policy agent searched "
            "them for earlier orders by the same person to the same vendor.", ""]
    rows, totals, modes, run_conversations = [], Counter(), Counter(), {}
    for i in items:
        meta = i["policy"].get("metadata") or {}
        pieces = len(meta.get("knowledge_chunk_ids") or [])
        searched = meta.get("memories_searched")
        used_ids = meta.get("memories_used") or []
        totals.update({"messages": len(i["steps"]), "pieces": pieces,
                       "searched": searched or 0, "used": len(used_ids)})
        earlier = [e.get("request_id") for e in (i["decision"].get("computed_facts") or {})
                   .get("earlier_requests_same_requester_and_vendor_within_7_days") or []]
        knowledge = i["policy_out"].get("knowledge") or {}
        texts = knowledge.get("chunks") or []
        text_kept = ("yes, all" if texts and all(c.get("text") for c in texts)
                     and {c.get("id") for c in texts} >= set(meta.get("knowledge_chunk_ids") or [])
                     else "partly" if texts else "no")
        mode = meta.get("knowledge_mode")
        modes[mode or "per-request"] += 1
        if mode == "per-run" and meta.get("knowledge_conversation_id"):
            run_conversations.setdefault(meta["knowledge_conversation_id"], []).append(i["request_id"])
        rows.append([i["request_id"], len(i["steps"]), knowledge_mode_name(mode).capitalize(),
                     pieces, text_kept,
                     searched if searched is not None else "not recorded", len(used_ids),
                     ", ".join(earlier) or "none"])
    out += table(["Request", "Steps recorded", "Policy and reference data",
                  "Knowledge base pieces used", "Text of each piece in the trace",
                  "Memories returned by the search", "Memories used", "Earlier request found"], rows)
    out.append("")
    out.append("**How the policy and reference data were retrieved.** "
               f"Retrieved for the request alone, in its own Meko conversation: "
               f"{modes['per-request']} of {n}. Retrieved once for a whole run, in a separate "
               f"Meko conversation, and shared by every request in that run: "
               f"{modes['per-run']} of {n}. Either way the memory search was made for each "
               "request on its own. Traces saved before December 10, 2026 do not name the way "
               "of retrieving; every one of them was made for the request alone and is counted "
               "so here.")
    for conversation_id, ids in sorted(run_conversations.items()):
        out.append(f"- Retrieved once in Meko conversation {conversation_id}, used for: "
                   f"{', '.join(ids)}.")
    out.append("")
    if n:
        out.append(f"Totals: {totals['messages']} steps recorded, {totals['pieces']} knowledge "
                   f"base pieces used ({totals['pieces'] / n:.1f} per decision), "
                   f"{totals['searched']:,} memories returned by memory searches and {totals['used']} used.")
        out.append("")

    # 8. Tokens
    out += ["## 8. AI model use (tokens)", "",
            "A token is a word or part of a word; model cost is charged per token. **Meko's "
            "conversation record does not include token counts** (they were sent to Meko "
            "with its token-tracking call, and reading back a conversation does not return "
            "them), so these "
            "figures come from the local records in runs/, not from the traces.", ""]
    token_rows, tin, tout, missing_tokens = [], 0, 0, []
    for i in items:
        path = Path(runs_dir) / f"{i['request_id']}.json"
        tokens = (json.loads(path.read_text(encoding="utf-8")).get("tokens")
                  if path.exists() else None) or {}
        if "input" in tokens and "output" in tokens:
            tin, tout = tin + tokens["input"], tout + tokens["output"]
        else:
            missing_tokens.append(i["request_id"])
    models = sorted({(i["policy"].get("metadata") or {}).get("model") for i in items} - {None})
    token_rows = [["Read by the model (input)", f"{tin:,}"], ["Written by the model (output)", f"{tout:,}"],
                  ["Total", f"{tin + tout:,}"]]
    out += table(["Tokens", "Count"], token_rows)
    out.append("")
    out.append(f"Model named in the traces: {', '.join(models) or 'not recorded'}."
               + (f" Average per decision: {(tin + tout) / (n - len(missing_tokens)):,.0f} tokens."
                  if n > len(missing_tokens) else ""))
    if missing_tokens:
        out.append(f"No token counts for: {', '.join(missing_tokens)}.")
    out.append("")

    # 9. Integrity checks
    out += ["## 9. Integrity checks", ""]
    exceptions = []
    rows = []
    for title, check in INTEGRITY:
        failed = []
        for i in items:
            problem = check(i) if check else check_local_record(i, runs_dir)
            if problem:
                failed.append((i["request_id"], problem))
        exceptions += [(title, rid, p) for rid, p in failed]
        rows.append([title, f"{n - len(failed)} of {n}", "Pass" if not failed else
                     f"{len(failed)} exception(s)"])
    out += table(["Check", "Traces that pass", "Result"], rows)
    out.append("")
    out.append("**Exceptions:**" + (" none." if not exceptions else ""))
    for title, rid, problem in exceptions:
        out.append(f"- {rid} ({title.lower()}): {problem}.")
    out.append("")

    # 10. Each decision explained
    out += ["## 10. Each decision explained", "",
            "For each request: the reason in plain words, written from the facts in the "
            "trace, and then the explanation exactly as the Approver agent recorded it in "
            "the trace. Where the recorded text uses a code or a field name, a key below it "
            "says what it means.", ""]
    items_by_id = {i["request_id"]: i["fields"].get("item") for i in items}
    for i in items:
        out += explained(i, items_by_id)

    # 11. Test verification
    out += ["## 11. Test verification only: comparison with the answer key", "",
            "This section is for testing the system, not part of the audit evidence. It "
            "compares each decision in the traces with data/expected_decisions.json, an answer "
            "key written by hand and never shown to the agents.", ""]
    expected_path = Path(expected_path)
    if not expected_path.exists():
        out.append("The answer key was not found, so no comparison was made.")
    else:
        key = {e["request_id"]: e for e in
               json.loads(expected_path.read_text(encoding="utf-8"))["decisions"]}
        matches, differences = 0, []
        for i in items:
            want, got = key.get(i["request_id"]), i["decision"]
            if want is None:
                differences.append(f"{i['request_id']}: not in the answer key.")
                continue
            same = (want["decision"] == got.get("decision")
                    and set(want.get("rules", [])) == set(got.get("rules") or [])
                    and set(want.get("reviewers", [])) == set(got.get("reviewers") or []))
            if same:
                matches += 1
            else:
                differences.append(
                    f"{i['request_id']}: expected {want['decision']} under "
                    f"{plain_rules(want.get('rules', []))}; the trace has "
                    f"{got.get('decision')} under {plain_rules(got.get('rules') or [])}.")
        absent = sorted(set(key) - {i["request_id"] for i in items})
        out.append(f"**{matches} of {n} decisions match the answer key** (decision, deciding "
                   f"rules and reviewers).")
        for line in differences:
            out.append(f"- {line}")
        if absent:
            out.append(f"- In the answer key but with no trace: {', '.join(absent)}.")
    out.append("")
    return "\n".join(out)


def main():
    traces = load_traces()
    if not traces:
        raise SystemExit("No traces found. Run python fetch_traces.py first.")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(build_report(traces), encoding="utf-8")
    print(f"Wrote {REPORT.relative_to(ROOT)} from {len(traces)} trace(s).")


if __name__ == "__main__":
    main()
