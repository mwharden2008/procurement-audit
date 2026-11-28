"""Explain this decision: a page for a reader who has never seen this system.

Run it with:  streamlit run explain.py

It reads only the saved decision records in runs/ and the local policy file,
policy/procurement_policy.md. It does not call Meko or the model.
"""

import json
import re
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
POLICY = ROOT / "policy" / "procurement_policy.md"

RULE_ORDER = ["R1", "R2", "R3", "R4", "R5", "R6", "E1", "E2", "E3", "E4", "E5", "E6"]

DECISION_WORDS = {
    "APPROVE": "Approved: the purchase may go ahead.",
    "REJECT": "Rejected: the purchase may not go ahead as submitted. "
              "The requester may fix the problem and resubmit.",
    "ESCALATE": "Escalated: a named person must review it. The system does not decide.",
}

SETTLED_BY = {
    "code check": "Code (a calculation or lookup)",
    "model": "AI model (a judgement on the wording)",
}


# ---------------------------------------------------------------- loading


def load_records():
    """All saved decision records, keyed by request ID, in ID order."""
    records = {}
    for path in sorted(RUNS.glob("PR-*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        records[record["request_id"]] = record
    return records


def load_policy():
    """Rule wording, escalation reviewers and tier bands from the policy file."""
    text = POLICY.read_text(encoding="utf-8")
    rules, tiers = {}, {}

    # Reject rules: "- **R1. Incomplete request.** Any item ..." with wrapped lines.
    current = None
    for line in text.splitlines():
        match = re.match(r"^- \*\*(R\d)\. (.+?)\*\*\s*(.*)$", line)
        if match:
            current = match.group(1)
            rules[current] = {"title": match.group(2).rstrip("."), "wording": match.group(3),
                              "kind": "reject", "reviewer": None}
        elif current and line.startswith("  ") and line.strip():
            rules[current]["wording"] += " " + line.strip()
        else:
            current = None

    # Escalate rules: "| **E1. High value** | condition | reviewer |"
    for match in re.finditer(r"^\| \*\*(E\d)\. (.+?)\*\* \| (.+?) \| (.+?) \|$", text, re.M):
        rules[match.group(1)] = {"title": match.group(2), "wording": match.group(3),
                                 "kind": "escalate", "reviewer": match.group(4)}

    # Tiers: "| T1 | Under $1,000 | None |"
    for match in re.finditer(r"^\| (T\d) \| (.+?) \| (.+?) \|$", text, re.M):
        tiers[match.group(1)] = {"amount": match.group(2), "extra": match.group(3)}

    return rules, tiers


# ---------------------------------------------------------------- helpers


def money(value):
    return "not recorded" if value is None else f"${value:,.2f}"


def yes_no(value):
    return "not recorded" if value is None else ("Yes" if value else "No")


def plain(text):
    """Policy text uses `status` in backticks; show it as plain quoted words."""
    return re.sub(r"`([^`]+)`", r"'\1'", text)


def rule_name(rule, policy_rules):
    info = policy_rules.get(rule)
    return f"{rule}. {info['title']}" if info else rule


# ---------------------------------------------------------------- sections


def show_decision(record):
    decision = record["decision"]
    outcome = decision["decision"]
    st.header(f"Decision: {outcome}")
    box = {"APPROVE": st.success, "REJECT": st.error, "ESCALATE": st.warning}.get(outcome, st.info)
    box(DECISION_WORDS.get(outcome, outcome))
    st.markdown(f"**In plain words:** {decision['explanation']}")
    if decision["reviewers"]:
        st.markdown("**Who must review it:** " + ", ".join(decision["reviewers"]))


def show_request_summary(record, tiers):
    facts = record["decision"]["computed_facts"]
    st.subheader("The request, in short")
    tier = facts.get("tier") or record["decision"].get("tier")
    band = tiers.get(tier, {})
    lines = [
        f"- **Amount:** {money(facts.get('amount_usd'))}"
        + (f", which is tier {tier} ({band['amount']}; extra requirements: {band['extra']})"
           if band else (f", tier {tier}" if tier else "")),
        f"- **Department's remaining budget this quarter:** "
        f"{money(facts.get('department_budget_remaining_usd'))}",
        f"- **Vendor's status on the Approved Vendor List:** "
        f"{facts.get('vendor_status') or 'not on the list'}",
        f"- **Manager sign-off recorded:** {yes_no(facts.get('manager_signoff_recorded'))}",
        f"- **Quotes attached:** {facts.get('quotes_attached', 'not recorded')}",
        f"- **Sole-source justification attached:** "
        f"{yes_no(facts.get('sole_source_justification_attached'))}",
        f"- **Requester declared a conflict of interest:** "
        f"{yes_no(facts.get('conflict_of_interest_declared'))}",
        f"- **IT hardware or software:** {yes_no(facts.get('category_is_it_hardware_or_software'))}",
    ]
    missing = facts.get("missing_required_fields") or []
    lines.append("- **Required information missing:** " + (", ".join(missing) if missing else "none"))
    st.markdown("\n".join(lines))
    st.caption("The saved record does not include the requester's name, the vendor's name, "
               "the item or the request date, so they are not shown here.")


def show_deciding_rules(record, policy_rules):
    decision = record["decision"]
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    st.subheader("The rules that decided it")
    if not decision["rules"]:
        st.markdown("No rule applied. The policy says a request that no reject rule and no "
                    "escalate rule applies to is approved. Every rule is listed in the "
                    "checklist further down.")
        return
    if decision["decision"] == "REJECT":
        st.markdown("Reject rules are checked first. Any one that applies means the request "
                    "is rejected.")
    elif decision["decision"] == "ESCALATE":
        st.markdown("No reject rule applied. Escalate rules are checked next. Each one that "
                    "applies sends the request to its named reviewer.")
    for rule in decision["rules"]:
        info = policy_rules.get(rule, {})
        check = checks.get(rule, {})
        with st.container(border=True):
            st.markdown(f"**{rule_name(rule, policy_rules)}**")
            st.markdown(f"*What the policy says:* {plain(info.get('wording', 'Not found in the policy file.'))}")
            if info.get("reviewer"):
                st.markdown(f"*Reviewer named by the policy:* {info['reviewer']}")
            st.markdown(f"*Evidence for this request:* {check.get('evidence', 'not recorded')}")
            st.markdown(f"*Settled by:* {SETTLED_BY.get(check.get('decided_by'), check.get('decided_by', 'not recorded'))}")


def show_agent_steps(record):
    decision = record["decision"]
    steps = {s["step"]: s for s in record["steps"]}
    checks = decision["rule_checks"]
    by_code = [c["rule"] for c in checks if c["decided_by"] == "code check"]
    by_model = [c["rule"] for c in checks if c["decided_by"] == "model"]
    overruled = decision.get("model_overruled_by_code_checks") or []
    tokens = record.get("tokens") or {}

    st.subheader("What each of the three agents did")

    intake = steps.get(1, {})
    st.markdown(
        "**Step 1: Intake agent** (code only, no AI)\n\n"
        "- Opened the Meko conversation that holds this decision's trace.\n"
        "- Read the request and checked that every required field was filled in.\n"
        f"- Result: {intake.get('status', 'not recorded')}. {intake.get('summary', '')}")

    policy = steps.get(2, {})
    applies = policy.get("rules_that_apply") or []
    overruled_text = (", ".join(o["rule"] if isinstance(o, dict) else str(o) for o in overruled)
                      if overruled else "none")
    st.markdown(
        "**Step 2: Policy agent** (code plus an AI model)\n\n"
        f"- Searched the Meko knowledge base {len(record.get('retrieval', []))} times for the "
        "policy and reference data (budgets, vendor list, IT catalog).\n"
        f"- Searched Meko memory for earlier requests; {len(record.get('memories', []))} "
        "relevant one(s) found.\n"
        f"- Code worked out the amounts, tier, budget and vendor status, and settled "
        f"{len(by_code)} of the 12 rules: {', '.join(by_code) or 'none'}.\n"
        f"- The AI model ({record.get('model', 'not recorded')}) checked all 12 rules. "
        f"Its answer was used for the rules code cannot settle: {', '.join(by_model) or 'none'}.\n"
        f"- Rules where code overruled the model: {overruled_text}.\n"
        f"- Rules found to apply: {', '.join(applies) or 'none'}.\n"
        f"- Model usage: {tokens.get('input', 'not recorded')} input and "
        f"{tokens.get('output', 'not recorded')} output tokens.")

    approver = steps.get(3, {})
    st.markdown(
        "**Step 3: Approver agent** (code only, no AI)\n\n"
        "- Applied the policy's order: reject rules first, then escalate rules, "
        "otherwise approve.\n"
        f"- Final decision: {approver.get('decision', 'not recorded')}; rules cited: "
        f"{', '.join(approver.get('rules') or []) or 'none'}; reviewers: "
        f"{', '.join(approver.get('reviewers') or []) or 'none'}.\n"
        "- Wrote the plain-language explanation from that final decision.\n"
        "- Stored a memory of the outcome in Meko so later requests can find it.")

    st.caption("Meko message IDs: " + "; ".join(
        f"step {n} {steps[n].get('agent_role', '')}: {steps[n].get('message_id', 'not recorded')}"
        for n in sorted(steps)))


def show_meko_lookups(record):
    facts = record["decision"]["computed_facts"]
    st.subheader("What was looked up in Meko")

    st.markdown("**Knowledge base searches** (policy and reference data)")
    retrieval = record.get("retrieval") or []
    if retrieval:
        st.dataframe(
            [{"Search": r["query"], "Pieces of text found": len(r.get("chunk_ids", [])),
              "Chunk IDs": ", ".join(r.get("chunk_ids", []))} for r in retrieval],
            hide_index=True, width="stretch")
    else:
        st.markdown("No knowledge base searches are recorded.")
    sources = []
    if facts.get("department_budget_source_chunk"):
        sources.append(f"- The remaining budget was read from chunk "
                       f"{facts['department_budget_source_chunk']}.")
    if facts.get("vendor_status_source_chunk"):
        sources.append(f"- The vendor status was read from chunk "
                       f"{facts['vendor_status_source_chunk']}.")
    if sources:
        st.markdown("\n".join(sources))
    st.caption("The record keeps the chunk IDs, not the text of each chunk.")

    st.markdown("**Memory search** (earlier decisions)")
    st.markdown(f"Meko returned {record.get('memories_searched', 0)} stored memories. Code kept "
                "only earlier requests by the same requester to the same vendor.")
    memories = record.get("memories") or []
    if memories:
        for memory in memories:
            st.markdown(f"- {memory}")
    else:
        st.markdown("- No earlier request by this requester to this vendor was found.")
    earlier = facts.get("earlier_requests_same_requester_and_vendor_within_7_days") or []
    if earlier:
        st.markdown("Earlier requests within 7 days, used for the split-purchase rule (E6):")
        st.dataframe(
            [{"Request": e.get("request_id"), "Date": e.get("request_date"),
              "Amount": money(e.get("amount_usd")), "Days before": e.get("days_before"),
              "Memory ID": e.get("memory_id")} for e in earlier],
            hide_index=True, width="stretch")
        if "combined_amount_usd" in facts:
            st.markdown(f"Combined amount: {money(facts['combined_amount_usd'])} "
                        f"(tier {facts.get('combined_tier')}); highest tier of any single "
                        f"request: {facts.get('highest_tier_of_any_single_request')}.")


def show_checklist(record, policy_rules):
    decision = record["decision"]
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    with st.expander("Checklist of all 12 rules", expanded=False):
        rows = []
        for rule in RULE_ORDER:
            check = checks.get(rule)
            rows.append({
                "Rule": rule_name(rule, policy_rules),
                "Applied": ("Yes" if check["applies"] else "No") if check else "Not checked",
                "Settled by": ("Code" if check["decided_by"] == "code check" else "AI model")
                              if check else "",
                "Evidence": check["evidence"] if check else "",
            })
        st.dataframe(rows, hide_index=True, width="stretch")
        not_checked = decision.get("rules_not_checked") or []
        if not_checked:
            st.markdown("Rules the model did not check: " + ", ".join(not_checked))


def main():
    st.set_page_config(page_title="Explain this decision", layout="centered")
    st.title("Explain this decision")
    st.markdown("Harbor Ridge Distribution (a fictional company) uses three software agents to "
                "decide purchase requests under its procurement policy, PROC-001. Pick a request "
                "to see what was decided and why.")

    records = load_records()
    if not records:
        st.error("No saved decisions found in the runs folder.")
        return
    policy_rules, tiers = load_policy()

    request_id = st.selectbox(
        "Purchase request", list(records),
        format_func=lambda rid: f"{rid}: {records[rid]['decision']['decision']}",
        key="request_id")
    record = records[request_id]

    show_decision(record)
    show_request_summary(record, tiers)
    show_deciding_rules(record, policy_rules)
    show_agent_steps(record)
    show_meko_lookups(record)
    show_checklist(record, policy_rules)

    st.subheader("Meko conversation ID")
    st.code(record["conversation_id"], language=None)
    st.caption("The full trace of this decision is the Meko conversation with this ID.")


main()
