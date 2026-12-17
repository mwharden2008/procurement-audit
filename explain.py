"""Explain this decision: a page for a reader who has never seen this system.

Run it with:  streamlit run explain.py

It reads only local files: the saved decision records in runs/, the policy
file policy/procurement_policy.md, the sample requests in
data/purchase_requests.json and the Meko document names in
data/meko_documents.json. It does not call Meko or the model.

The plain-language wording comes from agents/plain_language.py, the same
code the Approver agent uses to write the explanation in new records. Where
the page's wording differs from the explanation saved in a record, the saved
one is shown word for word in the technical details, labelled as recorded in
the trace.

Records written since November 28, 2026 also hold the fields the Intake agent
extracted ("request") and the text of every chunk Meko returned ("chunks").
The page uses those when a record has them; for older records it reads the
request from data/purchase_requests.json and shows chunk IDs only.

Records written since December 10, 2026 also say how the policy and reference
data were retrieved ("knowledge_mode"): once for the whole run, in a separate
Meko conversation, or for the request alone. Older records were all made the
second way.
"""

import json
import os
import re
from pathlib import Path

import streamlit as st

from agents import plain_language as plain

ROOT = Path(__file__).resolve().parent
RUNS = Path(os.environ.get("EXPLAIN_RUNS_DIR") or ROOT / "runs")
POLICY = ROOT / "policy" / "procurement_policy.md"
REQUESTS = ROOT / "data" / "purchase_requests.json"
DOCUMENTS = ROOT / "data" / "meko_documents.json"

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


def load_requests():
    """The sample purchase requests, keyed by request ID."""
    if not REQUESTS.exists():
        return {}
    return {r["request_id"]: r for r in json.loads(REQUESTS.read_text(encoding="utf-8"))}


def load_documents():
    """Meko document ID to file name, from data/meko_documents.json."""
    if not DOCUMENTS.exists():
        return {}
    return json.loads(DOCUMENTS.read_text(encoding="utf-8")).get("documents", {})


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


def md(text):
    """Markdown with dollar signs escaped, so "$900 ... $1,750" is not read as maths."""
    return str(text).replace("$", r"\$")


def money(value):
    return "not recorded" if value is None else f"${value:,.2f}"


def count(value):
    return f"{value:,}" if isinstance(value, int) else "an unrecorded number of"


def yes_no(value):
    return "not recorded" if value is None else ("Yes" if value else "No")


def shown(value):
    """A request field as text, with blanks shown as missing."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return "*(blank)*"
    return str(value)


def rule_name(rule, policy_rules):
    info = policy_rules.get(rule)
    return f"{rule}. {info['title']}" if info else plain.rule_label(rule)


def rule_list(rules, policy_rules):
    """Rule IDs, each with its name: "R1 (Incomplete request), E6 (...)"."""
    named = [f"{r} ({policy_rules[r]['title']})" if r in policy_rules else plain.rule_label(r)
             for r in rules]
    return ", ".join(named) or "none"


def name_rule_ids(text, policy_rules):
    """Put the rule's name beside any bare rule ID in a piece of policy text."""
    def named(match):
        rule = match.group(1)
        title = policy_rules.get(rule, {}).get("title") or plain.RULE_TITLES.get(rule)
        return f"{rule}, {title.lower()}" if title else rule
    return re.sub(r"\b([RE][1-6])\b", named, text)


def source_name(chunk, documents):
    """File name with the Meko document ID beside it; the ID alone if unmapped."""
    document_id = chunk.get("document_id")
    if not document_id:
        return "no document ID given by Meko"
    name = documents.get(document_id)
    return f"{name} (document ID {document_id})" if name else f"document ID {document_id}"


def request_of(record, requests):
    """(request fields, where they came from) for a record."""
    if record.get("request") is not None:
        return record["request"], "the fields the Intake agent extracted, saved in the record"
    return requests.get(record["request_id"]), "the sample requests file, data/purchase_requests.json"


def knowledge_words(record):
    """Where this record's policy and reference data came from, in plain words."""
    return plain.knowledge_source(record.get("knowledge_mode"), len(record.get("retrieval") or []),
                                  record.get("knowledge_conversation_id"))


def earlier_items(requests):
    return {rid: r.get("item") for rid, r in requests.items()}


def page_explanation(record, requests):
    """The plain-language explanation, built by the same code as the Approver's."""
    decision = record["decision"]
    request, _ = request_of(record, requests)
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    return plain.explain_decision(decision["decision"], decision["rules"], decision["reviewers"],
                                  checks, decision.get("computed_facts"), request,
                                  record.get("memories"), earlier_items(requests))


def earlier_found(record, requests):
    return plain.earlier_requests(record["decision"].get("computed_facts"),
                                  record.get("memories"), earlier_items(requests))


def memory_finding(record, requests):
    """One plain sentence on what the memory search found."""
    request, _ = request_of(record, requests)
    who = (request or {}).get("requester") or "this requester"
    vendor = (request or {}).get("vendor") or "this vendor"
    found = earlier_found(record, requests)
    if not found:
        where = "this run's memories in Meko hold" if record.get("run_tag") else "Meko's memory holds"
        return (f"None was found: {where} no earlier request by {who} to {vendor} "
                f"in the 7 days before this one.")
    listed = "; ".join(plain.describe_earlier(e) for e in found)
    return (f"Found {'one' if len(found) == 1 else len(found)} earlier request"
            f"{'' if len(found) == 1 else 's'} by {who} to {vendor} in the 7 days before: "
            f"{listed}. {'It' if len(found) == 1 else 'They'} came from Meko's memory.")


def ignored_memories(record):
    """Memories Meko returned that code set aside; records saved on December 17, 2026
    before a rename hold this count under an older field name."""
    for field in ("memories_ignored_without_this_run_tag", "memories_from_other_runs_ignored"):
        if field in record:
            return record[field]
    return None


def memory_search_words(record):
    """What the memory search covered and what Meko returned, in plain words."""
    returned = record.get("memories_searched", 0)
    if not record.get("run_tag"):
        # Saved before runs had tags: the search covered every stored memory.
        return (f"Meko returned {returned} stored memories. Code kept only earlier requests by "
                "the same requester to the same vendor in the 7 days before.")
    ours, ignored = record.get("memories_from_this_run"), ignored_memories(record)
    words = (f"This decision was made in run {record['run_tag']}. The search covered only the "
             "memories stored in that run, so memories left in Meko by earlier runs were not "
             f"used. Meko returned {returned} stored memor{'y' if returned == 1 else 'ies'}")
    if ours is not None and ignored is not None:
        words += (f": {ours} decision memor{'y' if ours == 1 else 'ies'} stored earlier in this "
                  f"run, and {ignored} other note{'' if ignored == 1 else 's'} without this "
                  "run's tag (such as notes Meko writes on its own), which code set aside")
    return words + (". Code kept only earlier requests by the same requester to the same vendor "
                    "in the 7 days before.")


# ---------------------------------------------------------------- sections


def show_decision(record, requests):
    decision = record["decision"]
    outcome = decision["decision"]
    st.header(f"Decision: {outcome}")
    box = {"APPROVE": st.success, "REJECT": st.error, "ESCALATE": st.warning}.get(outcome, st.info)
    box(DECISION_WORDS.get(outcome, outcome))
    st.markdown(md(f"**In plain words:** {page_explanation(record, requests)}"))
    if decision["reviewers"]:
        st.markdown("**Who must review it:** " + ", ".join(decision["reviewers"]))


def show_request_summary(record, requests):
    facts = record["decision"]["computed_facts"]
    st.subheader("The request, in short")
    request, origin = request_of(record, requests)

    tier = facts.get("tier") or record["decision"].get("tier")
    amount = money(facts.get("amount_usd"))
    if tier in plain.TIERS:
        amount += f", which puts it in {plain.tier_with_meaning(tier)}"

    lines = []
    if request:
        category = plain.category_name(request.get("category"))
        lines += [
            f"- **Requested by:** {shown(request.get('requester'))}, "
            f"{shown(request.get('department'))} department",
            f"- **Vendor:** {shown(request.get('vendor'))}",
            f"- **What for:** {shown(request.get('item'))}",
            f"- **Category:** {shown(category)}"
            + (f" (named as the catalog item \"{request['catalog_item']}\")"
               if request.get("catalog_item") else ""),
            f"- **Request date:** {shown(plain.long_date(request.get('request_date')))}",
            f"- **Business reason given:** {shown(request.get('justification'))}",
        ]
    status = facts.get("vendor_status")
    lines += [
        f"- **Amount:** {amount}",
        f"- **Department's remaining budget this quarter:** "
        f"{money(facts.get('department_budget_remaining_usd'))}",
        f"- **Vendor's standing on the Approved Vendor List:** "
        f"{plain.VENDOR_STATUS.get(status, status or 'not recorded')}",
        f"- **Manager sign-off recorded:** {yes_no(facts.get('manager_signoff_recorded'))}"
        + (f" ({request['manager_signoff']})" if request and request.get("manager_signoff") else ""),
        f"- **Competitive quotes attached:** {facts.get('quotes_attached', 'not recorded')}",
        f"- **Statement that only one supplier can provide it (sole-source justification) "
        f"attached:** {yes_no(facts.get('sole_source_justification_attached'))}",
        f"- **Requester declared a personal or financial tie to the vendor:** "
        f"{yes_no(facts.get('conflict_of_interest_declared'))}"
        + (f" ({request['conflict_of_interest_note']})"
           if request and request.get("conflict_of_interest_note") else ""),
        f"- **IT hardware or software:** {yes_no(facts.get('category_is_it_hardware_or_software'))}",
    ]
    missing = facts.get("missing_required_fields") or []
    lines.append("- **Required information missing:** "
                 + (plain.field_list(missing) if missing else "none"))
    st.markdown(md("\n".join(lines)))
    if request:
        st.caption(md(f"Request details come from {origin}. The amount, budget, vendor standing "
                      "and checks come from the decision record."))
    else:
        st.caption("This request is not in the record or in data/purchase_requests.json, so "
                   "only the figures from the decision record are shown.")


def show_deciding_rules(record, requests, policy_rules):
    decision = record["decision"]
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    request, _ = request_of(record, requests)
    earlier = earlier_found(record, requests)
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
            wording = info.get("wording", "Not found in the policy file.")
            st.markdown(md(f"*What the policy says:* {name_rule_ids(wording, policy_rules)}"))
            st.markdown(md(f"*Why the rule exists:* {plain.GUARDS.get(rule, 'not recorded')}"))
            if info.get("reviewer"):
                st.markdown(f"*Reviewer named by the policy:* {info['reviewer']}")
            facts_text = plain.rule_facts(rule, check, decision.get("computed_facts"), request,
                                          earlier)
            st.markdown(md(f"*What was found for this request:* {plain.sentence(facts_text)}"))
            st.markdown(f"*Settled by:* {SETTLED_BY.get(check.get('decided_by'), check.get('decided_by', 'not recorded'))}")


def show_agent_steps(record, requests, policy_rules):
    decision = record["decision"]
    steps = {s["step"]: s for s in record["steps"]}
    checks = decision["rule_checks"]
    by_code = [c["rule"] for c in checks if c["decided_by"] == "code check"]
    by_model = [c["rule"] for c in checks if c["decided_by"] == "model"]
    overruled = decision.get("model_overruled_by_code_checks") or []
    overruled_rules = [o["rule"] if isinstance(o, dict) else str(o) for o in overruled]
    tokens = record.get("tokens") or {}

    st.subheader("What each of the three agents did")

    intake = steps.get(1, {})
    missing = intake.get("missing_required_fields")
    if missing is None:
        missing = decision.get("computed_facts", {}).get("missing_required_fields") or []
    intake_result = ("it left out " + plain.field_list(missing) + "."
                     if missing else "every piece of required information is filled in.")
    st.markdown(md(
        "**Step 1: Intake agent** (code only, no AI)\n\n"
        "- Opened the Meko conversation that holds this decision's trace.\n"
        "- Read the request and checked that every piece of required information was there.\n"
        f"- Result: the request was {intake.get('status', 'not recorded')}, and "
        f"{intake_result}"))

    policy = steps.get(2, {})
    applies = policy.get("rules_that_apply") or []
    st.markdown(md(
        "**Step 2: Policy agent** (code plus an AI model)\n\n"
        "- Used the policy and reference data (budgets, vendor list, IT catalog) from the "
        f"Meko knowledge base. {knowledge_words(record)}\n"
        f"- Searched Meko's memory{' (this run only)' if record.get('run_tag') else ''} for "
        "earlier requests by the same person to the same vendor "
        f"in the 7 days before. {memory_finding(record, requests)}\n"
        f"- Code worked out the amounts, approval band, budget and vendor standing, and "
        f"settled {len(by_code)} of the 12 rules: {rule_list(by_code, policy_rules)}.\n"
        f"- The AI model ({record.get('model', 'not recorded')}) checked all 12 rules. "
        f"Its answer was used for the rules code cannot settle: "
        f"{rule_list(by_model, policy_rules)}.\n"
        f"- Rules where code overruled the model: {rule_list(overruled_rules, policy_rules)}.\n"
        f"- Rules found to apply: {rule_list(applies, policy_rules)}.\n"
        f"- Size of the AI model's work: it read {count(tokens.get('input'))} "
        f"and wrote {count(tokens.get('output'))} tokens "
        "(a token is a word or part of a word)."))

    approver = steps.get(3, {})
    st.markdown(md(
        "**Step 3: Approver agent** (code only, no AI)\n\n"
        "- Applied the policy's order: reject rules first, then escalate rules, "
        "otherwise approve.\n"
        f"- Final decision: {approver.get('decision', 'not recorded')}. Rules cited: "
        f"{rule_list(approver.get('rules') or [], policy_rules)}. Reviewers: "
        f"{', '.join(approver.get('reviewers') or []) or 'none'}.\n"
        "- Wrote the plain-language explanation from that final decision.\n"
        "- Stored a memory of the outcome in Meko so later requests "
        f"{'in the same run ' if record.get('run_tag') else ''}can find it."))


def show_meko_lookups(record, requests, documents):
    facts = record["decision"]["computed_facts"]
    retrieval = record.get("retrieval") or []
    chunks = {c["id"]: c for c in record.get("chunks") or []}
    st.subheader("What was looked up in Meko")

    st.markdown("**Knowledge base searches** (policy and reference data)")
    st.markdown(md(f"**How it was retrieved:** "
                   f"{plain.knowledge_mode_name(record.get('knowledge_mode')).capitalize()}. "
                   f"{knowledge_words(record)}"))
    if not retrieval:
        st.markdown("No knowledge base searches are recorded.")
    elif chunks:
        st.markdown(f"These are the {len(retrieval)} searches. Open one to read the "
                    "text Meko returned and the document it came from. All of it was given "
                    "to the Policy agent for this request.")
        for search in retrieval:
            found = [chunks[i] for i in search.get("chunk_ids", []) if i in chunks]
            sources = sorted({documents.get(c.get("document_id")) or c.get("document_id")
                              or "unknown document" for c in found})
            with st.expander(f"{search['query']}  ({len(found)} piece(s) from "
                             f"{', '.join(sources) or 'no document'})"):
                for chunk in found:
                    st.markdown(f"**From:** {source_name(chunk, documents)}")
                    st.code(chunk.get("text") or "(no text returned)", language=None,
                            wrap_lines=True)
    else:
        st.markdown(f"These are the {len(retrieval)} searches. This record was saved "
                    "before the text Meko returned was kept, so only the searches and the IDs "
                    "of what they found are available, in the technical details below.")

    st.markdown("**Memory search** (earlier decisions)")
    st.markdown(md(f"{memory_search_words(record)} {memory_finding(record, requests)}"))
    earlier = earlier_found(record, requests)
    if earlier:
        st.markdown("Earlier requests used for the possible split purchase rule (E6, which "
                    "checks whether one purchase was split into smaller orders):")
        st.dataframe(
            [{"Request": e.get("request_id"), "Date": plain.long_date(e.get("request_date")),
              "Amount": money(e.get("amount_usd")), "Item": e.get("item") or "not recorded",
              "Days before": e.get("days_before"), "Memory ID": e.get("memory_id")}
             for e in earlier],
            hide_index=True, width="stretch")
        if "combined_amount_usd" in facts:
            combined, alone = facts.get("combined_tier"), facts.get("highest_tier_of_any_single_request")
            st.markdown(md(
                f"Combined amount: {money(facts['combined_amount_usd'])}, which puts it in "
                f"{plain.tier_with_meaning(combined)}. The largest single request is in "
                f"{plain.tier_with_meaning(alone)}."))

    with st.expander("Technical details: searches, chunk IDs and the trace as recorded",
                     expanded=False):
        show_recorded_text(record, requests)
        if retrieval:
            st.markdown("**Knowledge base searches, word for word as sent to Meko.** Where a "
                        "search names rule IDs, the ones starting with R are the reject rules "
                        "and the ones starting with E the escalate rules; the checklist of all "
                        "12 rules names each one.")
            st.dataframe(
                [{"Search": r["query"], "Chunk IDs": ", ".join(r.get("chunk_ids", []))}
                 for r in retrieval],
                hide_index=True, width="stretch")
        sources = []
        if facts.get("department_budget_source_chunk"):
            sources.append(f"- Remaining budget read from chunk "
                           f"{facts['department_budget_source_chunk']}.")
        if facts.get("vendor_status_source_chunk"):
            sources.append(f"- Vendor standing read from chunk {facts['vendor_status_source_chunk']}.")
        if sources:
            st.markdown("\n".join(sources))
        steps = {s["step"]: s for s in record["steps"]}
        st.markdown("Meko message IDs: " + "; ".join(
            f"step {n} {steps[n].get('agent_role', '')}: {steps[n].get('message_id', 'not recorded')}"
            for n in sorted(steps)))


def show_tier_key(text):
    """Under text shown word for word: what its tier codes and field names mean."""
    key = plain.tier_key(text) + plain.field_key(text)
    if key:
        st.markdown(md("Terms in the recorded text above: " + " ".join(key)))


def show_recorded_text(record, requests):
    """The saved explanation and evidence, word for word, when the page words them differently."""
    decision = record["decision"]
    saved = decision.get("explanation") or ""
    if saved and saved != page_explanation(record, requests):
        st.markdown("**Explanation as recorded in the trace** (word for word; the page above "
                    "words it differently, from the same record)")
        st.markdown(md("> " + saved))
        show_tier_key(saved)
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    evidence = [checks[r] for r in decision["rules"] if r in checks]
    if evidence:
        st.markdown("**Evidence for the deciding rules, as recorded in the trace** (word for word)")
        text = "\n".join(f"- {plain.rule_label(c['rule'])}: {c['evidence']}" for c in evidence)
        st.markdown(md(text))
        show_tier_key(text)


def show_checklist(record, requests, policy_rules):
    decision = record["decision"]
    checks = {c["rule"]: c for c in decision["rule_checks"]}
    request, _ = request_of(record, requests)
    earlier = earlier_found(record, requests)
    with st.expander("Checklist of all 12 rules", expanded=False):
        rows = []
        for rule in RULE_ORDER:
            check = checks.get(rule)
            rows.append({
                "Rule": rule_name(rule, policy_rules),
                "Applied": ("Yes" if check["applies"] else "No") if check else "Not checked",
                "Why the rule exists": plain.GUARDS.get(rule, ""),
                "What was found": plain.sentence(plain.rule_facts(
                    rule, check, decision.get("computed_facts"), request, earlier)) if check else "",
                "Settled by": ("Code" if check["decided_by"] == "code check" else "AI model")
                              if check else "",
            })
        st.dataframe(rows, hide_index=True, width="stretch")
        not_checked = decision.get("rules_not_checked") or []
        if not_checked:
            st.markdown("Rules the model did not check: " + rule_list(not_checked, policy_rules))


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
    policy_rules, _ = load_policy()
    requests = load_requests()
    documents = load_documents()

    request_id = st.selectbox(
        "Purchase request", list(records),
        format_func=lambda rid: f"{rid}: {records[rid]['decision']['decision']}",
        key="request_id")
    record = records[request_id]

    show_decision(record, requests)
    show_request_summary(record, requests)
    show_deciding_rules(record, requests, policy_rules)
    show_agent_steps(record, requests, policy_rules)
    show_meko_lookups(record, requests, documents)
    show_checklist(record, requests, policy_rules)

    st.subheader("Meko conversation ID")
    st.code(record["conversation_id"], language=None)
    st.caption("The full trace of this decision is the Meko conversation with this ID.")
    if record.get("knowledge_mode") == "per-run":
        st.markdown("**Meko conversation where the policy and reference data were retrieved "
                    "for the whole run**")
        st.code(record.get("knowledge_conversation_id") or "not recorded", language=None)
        st.caption("The text of every piece used is also saved in this decision's own trace, "
                   "in the Policy agent's step.")
    if record.get("run_tag"):
        st.markdown(f"**Run tag and the Meko conversation holding this run's memories** "
                    f"(run {record['run_tag']})")
        st.code(record.get("memory_run_conversation_id") or "not recorded", language=None)
        st.caption("Each decision of the run stored its memory there, with the run's tag. "
                   "Later requests in the run searched only those memories.")


main()
