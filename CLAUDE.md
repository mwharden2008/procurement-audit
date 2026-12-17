# procurement-audit: project handoff

Read this first. It carries over the context from the chat sessions where this
project was started (November 16 to 19, 2026).

## What this is

A solo entry by Michael Harden (GitHub: mwharden2008) for the ContextCon hackathon,
theme 07 "Show Your Work" (Best Auditability). Every project must use the Meko
context engine (by Yugabyte) as its context layer.

- **Deadline:** January 17, 2027, 11:59 PM PT.
- **Required deliverables:** public GitHub repo with setup instructions, and a demo
  video under 5 minutes.
- **Judging:** Use of Meko 30%, Impact 25%, Technical execution 20%, Innovation 15%,
  Presentation 10%.
- **Theme brief asks for:** a multi-agent system that makes real decisions; traces
  for 10 or more decisions; an "explain this decision" walkthrough for a
  non-technical reader; an audit report generated from trace data; replay or resume
  of a failed workflow (encouraged). The judges' test: someone who has never seen
  the system can explain one decision from its trace within 2 minutes.

The domain is a procurement approval workflow for a fictional company, Harbor Ridge
Distribution. All vendors, employees and requests are invented sample data.

## Layout

| Path | What it is |
|---|---|
| `policy/procurement_policy.md` | Policy PROC-001: reject rules R1 to R6, escalate rules E1 to E6, tiers T1 to T4 |
| `data/reference_data.json` | Department budgets, vendor list with statuses, pre-approved IT catalog |
| `data/purchase_requests.json` | 19 sample requests, PR-001 to PR-019 |
| `data/meko_documents.json` | Meko document ID to file name for the two knowledge base files (as of November 19, 2026). The only place this mapping is kept |
| `data/expected_decisions.json` | Answer key. Never give it to the agents or upload it to Meko. |
| `tests/reference_solver.py` | Plain-Python solver that checks the answer key (19 of 19) |
| `tests/test_policy_agent_offline.py` | Offline tests of the three-agent flow, Meko and the model faked (32 tests) |
| `agents/meko_client.py` | MCP client for Meko (streamable HTTP, Bearer API key, `mcp` 2.x) |
| `agents/workflow.py` | Runs Intake, Policy and Approver for one request in one Meko conversation |
| `agents/run_context.py` | One run: its tag (`new_run_tag`), the Meko conversation holding its memories, the requests it has decided (`Run`), `start_run`, `MissingRunMemory` |
| `agents/intake_agent.py` | Intake agent (step 1): opens the trace, checks and extracts the request fields |
| `agents/knowledge.py` | Knowledge modes: `RUN_QUERIES` (11 fixed searches), `retrieve_for_run` with the run-level completeness check, `request_queries` for per-request mode |
| `agents/policy_agent.py` | Policy agent (step 2): retrieval (or the per-run result), facts, code checks, model call, rule checks |
| `agents/approver_agent.py` | Approver agent (step 3): final decision, reviewers, explanation, memory |
| `agents/rules.py` | Resolve logic: `combine_checks` (Policy), `final_outcome` (Approver), `resolve` |
| `agents/plain_language.py` | The one plain-language explanation (`explain_decision`), used by the Approver for new records and by the page for every record. No rule ID, tier code or field name without its meaning |
| `agents/facts.py` | Arithmetic and lookups done in code, vendor-list completeness, `code_checks` verdicts per rule |
| `explain.py` | "Explain this decision" Streamlit page: `streamlit run explain.py`. Reads only runs/, the policy file and data/purchase_requests.json |
| `tests/test_explain_page.py` | Offline tests of the page and the plain wording: all 19 requests and the two live examples in `tests/fixtures/live_run_2026-12-17/`, PR-014's explanation, no bare tier codes, rule IDs or field names, run-tagged memory wording (92 tests) |
| `fetch_traces.py` | Saves each record's Meko trace (`conversation_get` with messages) to `traces/<request_id>.json`; replaces `user_id` with "[removed]" before saving; skips saved ones; stops on a limit error. No search or model calls |
| `audit_report.py` | Writes `reports/audit_report.md` from `traces/`. Token counts come from `runs/` (the trace has none); section 10 gives each decision in plain words and quotes the recorded explanation exactly; section 11 compares with the answer key, for testing only |
| `tests/test_audit_report.py` | Offline tests of both scripts with faked traces (24 tests) |
| `check_keys.py` | One cheap call to each service, prints OK or FAILED (error type only, never a key). Meko: `conversation_list` limit 1 (`datapack_describe` needs a `conversation_id`), not a search, writes nothing. Model: `max_tokens=1` |
| `tests/test_check_keys.py` | Offline tests of `check_keys.py`, both services faked (7 tests) |
| `run_one.py` | Decide one request, or several as one run in date order: `python run_one.py PR-013 PR-014 [--knowledge per-run/per-request]` |
| `run_all.py` | Decide all 19 in date order; skips decided ones; `--fresh` redoes all; `--knowledge per-run` (default) or `per-request`; prints the knowledge searches made |
| `tests/test_run_memory.py` | Offline tests of run tags: same-run memory found, other runs and untagged memories ignored, missing memory stops the request (10 tests). `tests/conftest.py` gives every test run the tag `run-test` |
| `tests/test_knowledge_modes.py` | Offline tests of both knowledge modes, including the search count for the 19 requests (11 against 155) and the split IT catalog; the page and report on the saved per-run records and on the older records in `tests/fixtures/before_knowledge_modes/` (18 tests) |
| `runs/` | One JSON record per decided request. Records written from November 28, 2026 also hold `request` (Intake's fields) and `chunks` (text and Meko `document_id` of each chunk Meko returned). The current 19 are from the full per-run run of December 17, 2026 and hold both, plus the run tag |
| `traces/` | One saved Meko trace per request, from the same December 17, 2026 run (user ID "[removed]") |
| `tests/fixtures/before_knowledge_modes/` | The 19 records and traces of the November 21, 2026 run (per-request, no `knowledge_mode`), kept as test examples of older records |

## How a decision is made

Three agents share one Meko conversation, which is the trace. Each records its
own step with `conversation_add_message`; the metadata carries `agent_role`
(intake, policy, approver), `step` (1 to 3) and `request_id`. All three use the
same Meko agent ID, `procurement_audit`, so Policy finds the memories Approver writes.

**Intake (step 1), code only**
1. `conversation_create` opens the conversation.
2. Trims text, reads the amount as a number and quotes as a whole number, and
   lists blank required fields for Policy to rule on under R1. It stops the run
   (`IntakeError`) only if the request cannot be read, such as a non-numeric amount.

**Policy (step 2)**
3. Knowledge, in one of two modes (`agents/knowledge.py`, `--knowledge` on both
   run scripts):
   - **per-run** (default since December 10, 2026): before any request,
     `retrieve_for_run` opens a separate Meko conversation ("Knowledge for a run
     (not a decision)"), makes the 11 `RUN_QUERIES` searches and records them
     there. The whole vendor list, the budget table and the IT catalog must be
     retrieved, or the run stops with `IncompleteReferenceData` before any
     decision. Every request reuses the result and makes no searches itself.
   - **per-request** (kept for the final demo; every live run in November): the Policy
     agent makes `request_queries` (8, or 9 for IT requests) in the request's
     own conversation. 155 searches for the 19.
   In both modes the Policy step records `knowledge_mode`,
   `knowledge_conversation_id` and `knowledge_searches_for_this_request` in its
   metadata, and a `knowledge` block (searches, and each chunk's ID,
   `document_id`, text and `found_by`) in its output. Records gain the same three
   fields.
4. `memory_search` (limit 200, Meko `run_id` set to the run's memory
   conversation) finds earlier requests of this run; code keeps only memories with
   this run's `run_tag` and filters them to the same requester and vendor using
   metadata stored with each decision memory. If an earlier request decided in this
   run should count for E6 but is not found after retries (2, 4, 8 seconds), Policy
   records a failed step and raises `MissingRunMemory` before any model call.
5. `facts.compute_facts` works out tier, threshold comparisons, department budget,
   vendor status, catalog membership and split-purchase sums. Budget and vendor
   status are parsed from the retrieved chunk text, with the chunk ID kept.
6. If the vendor is not found, `facts.vendor_list` reassembles the Approved
   Vendor List from the retrieved chunks (Meko splits it in two overlapping
   chunks). It is complete only if the list's start and closing bracket were
   both retrieved and each piece overlaps the one before; no vendor count is
   hard-coded. Complete: code marks R2 as applying. Incomplete: Policy records a
   failed step and raises `IncompleteReferenceData` before any model call, so the
   request is not decided and `run_all.py` retries it. The same guard covers the
   department budget (R3: fails if the budget table or the department's entry was
   not retrieved; a blank department is left to R1) and the IT catalog (E4: a
   named item not found fails the request unless the whole JSON catalog list was
   retrieved; an item found, or no item named, settles E4 without it).
7. `facts.code_checks` gives a verdict for every rule those facts settle. Only R6
   and E5 are always left to the model.
8. The model (Claude Haiku 5.5 through the Anthropic API) checks all 12 rules.
   `rules.combine_checks` merges them with the code checks; where they disagree
   the code verdict wins and the disagreement is saved under
   `model_overruled_by_code_checks`. `track_token_usage` is recorded on this step.

**Approver (step 3), code only**
9. `rules.final_outcome` applies reject-before-escalate and names the reviewers.
10. `plain_language.explain_decision` writes the plain-language explanation from
    the final decision, the facts for its deciding rules, the request and the Meko
    memories used, so the two cannot disagree. The page uses the same function;
    where it differs from an older record's saved text, the page also shows the
    saved text word for word in its technical section. The
    model's draft explanation stays in the Policy step of the trace but is not used.
11. `memory_add` stores a memory of the outcome with structured metadata, under the
    run's memory conversation (in per-run mode, the knowledge conversation; in
    per-request mode, one opened for the run), with `run_tag` and
    `decision_conversation_id` in its metadata.

## Meko

- Datapack: `procurement-audit`, ID `06edb990-0f4d-4572-a438-378c0d7d07c9`.
- Knowledge base holds `procurement_policy.md` and `reference_data.json`.
- Meko's indexer drops text in backticks, so the policy must use plain double-quoted
  words (for example "suspended"), never backticks. The copy in Meko already has
  that wording (verified by search on November 18, 2026). The repo copy of
  `policy/procurement_policy.md` still had backticks until November 28, 2026, when
  it was brought in line; it was not re-uploaded.
- Meko also extracts its own memories from each conversation turn. Those have no
  `request_id` metadata and the code ignores them.
- **Free-tier limit:** the Meko free tier allows 1,000 lifetime
  `knowledgebase_search` requests. That limit was reached on November 21, 2026
  and **lifted by December 17, 2026**. A full `run_all.py` run makes 11 searches
  in per-run mode (the default) and 155 in per-request mode, plus repeats for
  retried requests.
- Memory from earlier runs is still in the datapack, including some wrong
  decisions. Since December 17, 2026 each run reads only its own memories (run tag
  and Meko `run_id` filter), so they are ignored. Michael chose this over deleting
  anything; do not delete memories or create a new datapack without asking.
- `memory_search` is cross-agent: the `agent_id` does not filter it. Its
  `run_id` filter limits results to memories stored under one conversation
  (verified live on December 17, 2026).

## Status on November 21, 2026

- Setup is complete: Meko connected, datapack loaded, repo public, API billing on.
- Live results: run 1 scored 16 of 19, run 2 15 of 19. Policy agent with code
  checks: 19 of 19 (commit f9d1615).
- Three agents added (Intake, Policy, Approver, one trace). First live run: 18 of
  19. PR-005 came out APPROVE because the model marked R2 as not applying for an
  unknown vendor while its own evidence said R2 applies.
- Fix: code now settles R2 for an unknown vendor when the whole vendor list was
  retrieved (fails the request otherwise), and the Approver writes the explanation
  from the final decision. Offline tests 21 of 21. **Live run with `--fresh`: 19
  of 19**, 98,111 input and 14,885 output tokens, no model verdicts overruled, every
  explanation matching its decision.
- Note: two inspection conversations titled "Chunk inspection (not a decision)"
  were opened in Meko on November 21 to look at how the vendor list and IT catalog
  are chunked.
- Budget and IT catalog fail guard added after that run. Offline tests 28 of 28.
  **Not yet run live:** the `--fresh` attempt decided only PR-001 (APPROVE, which
  matches) before the Meko free-tier search limit stopped it. The records in
  `runs/` are from the 19 of 19 run (commit 8437779). The failed attempts left
  about 36 Meko conversations holding only an Intake step.
- Next action: upgrade Meko, then `python run_all.py --fresh`.

## Status on December 10, 2026

- Knowledge modes added (`agents/knowledge.py`). Per-run is now the default:
  9 searches for a whole run instead of 155. Explain page and audit report
  (section 7) name the mode in plain words; old records and traces, which have no
  mode, are shown as retrieved per request. Report regenerated from the saved
  traces. Offline tests 148 of 148. **Not run live** (search limit still reached).
- Untested live: whether Meko accepts Policy steps carrying all the chunk text,
  and whether the 9 fixed queries return the whole vendor list, budget table and
  IT catalog (if not, the run stops before any decision; adjust `RUN_QUERIES`).
- In per-run mode every request's prompt holds all the run's chunks, so tokens
  per request may rise a little.
- `check_keys.py` added and run once on December 10, 2026: Meko OK, Model OK
  (claude-haiku-5-5). Offline tests 155 of 155.

## Status on December 17, 2026

- Meko search limit lifted. `check_keys.py`: Meko OK, Model OK.
- First live per-run attempt on PR-016 stopped before any decision: the 9 searches
  returned only the start and first entry of the IT catalog (Meko splits it across
  chunks). Two catalog searches added to `RUN_QUERIES` (11 in all, commit a7f86b9).
- Live retry of PR-016 in per-run mode: 11 searches, 13 chunks; vendor list,
  budgets and IT catalog each complete; all three trace steps accepted by Meko
  (including the Policy step with all chunk text); ESCALATE (E2, E4), matching the
  answer key; 5,631 input and 847 output tokens. `runs/` was restored afterwards,
  so it still holds the 19 of 19 records. Offline tests 157 of 157.
- Both PR-016 attempts wrote to Meko (two run-level knowledge conversations, one
  full decision conversation, and one decision memory for PR-016).
- Run tags added (`agents/run_context.py`). Live test, `python run_one.py PR-013
  PR-014` in per-run mode, tag `run-20261217T204925Z-4479f1`: 11 searches;
  PR-013 APPROVE and PR-014 ESCALATE (E6), both matching; PR-014 found only this
  run's PR-013 memory. Meko's `run_id` filter returned only memories of the run's
  conversation; the 4 PR-014 ignored were Meko's own extracted notes from the
  knowledge step (no tag), not older runs. Tokens: PR-013 5,411 in and 682 out;
  PR-014 5,695 in and 805 out. `runs/` restored afterwards. Offline tests 167 of 167.
- Explain page fixed for new records: it now says the memory search covered only
  the run (with the run tag and the run's memory conversation ID) and how many
  untagged notes were set aside; older records keep the older wording. Its tests run
  on both the old records and the two live records saved as test examples in
  `tests/fixtures/live_run_2026-12-17/` (no user ID or other personal value was
  found in them), and decide what to expect from each record's format, so they
  keep passing when the full run replaces `runs/`. Offline tests 181 of 181.
- **Full run, `python run_all.py --fresh --knowledge per-run`: 19 of 19.** Run tag
  `run-20261217T221914Z-85a59a`; knowledge and memory conversation
  `8cb3fc378c45441b91ab515d174ec6c1`. 11 searches, 13 chunks. Decisions: 6
  approve, 7 reject, 6 escalate; all 19 match the answer key. 105,271 input and
  14,874 output tokens. Split checks found only this run's memories (PR-007 from
  PR-006, PR-010 from PR-009, PR-011 from PR-003, PR-014 from PR-013, PR-017 from
  PR-015).
- Old `traces/` files deleted and refetched (`fetch_traces.py` skips saved ones),
  report regenerated: 228 rule checks (190 code, 38 model), no model verdicts
  overruled, all 4 integrity checks pass on 19 of 19, no exceptions. user_id is
  "[removed]" in all 19 traces; no email or key in `runs/` or `traces/`.
- Two tests in `tests/test_knowledge_modes.py` assumed `runs/` and `traces/` held
  the older per-request records. They now read the November 21 records and traces
  copied from git into `tests/fixtures/before_knowledge_modes/`, with the same
  checks, and two new tests check the saved per-run records. Committed as 15243d6.
  Offline tests 183 of 183.

## What is left to build

1. ~~Get the Policy agent to 19 of 19 live.~~ Done.
2. ~~Add the Intake and Approver agents so three agents share one trace.~~ Done.
3. ~~"Explain this decision" page for a non-technical reader.~~ Done: `explain.py`.
   Chunk text and source appear for records from December 17, 2026 on. Meko gives only a
   `document_id`; `data/meko_documents.json` maps it to the file name.
4. ~~Audit report generated from the trace data.~~ Done: `python fetch_traces.py`, then
   `python audit_report.py`. First report (traces fetched December 7, 2026, US time):
   19 of 19 on every integrity check, no exceptions, no model overrules. Current
   report from the December 17, 2026 per-run traces: the same.
5. Replay or resume of a failed run. `run_all.py` already resumes and retries a
   request that fails on incomplete reference data; a per-step replay from the
   Meko trace would be stronger.
6. Baseline measurement with and without Meko (tokens and answer quality).
7. README with full setup instructions, then the demo video.
8. Run the budget and IT catalog guard live. Done in per-run mode (full run,
   December 17, 2026); not yet in per-request mode.
9. ~~First live run in per-run mode, then a full 19-request run~~ (December 17,
   2026: 19 of 19). Still to do: a per-request run for the final demo.

Rough plan: agents and traces by early December, viewer and report by
mid-December, buffer over the holidays, video and README in early January.

## Security: do this first

- `.env` holds `ANTHROPIC_API_KEY` and `MEKO_API_KEY`. It is in `.gitignore`. Never
  print it, open it in the editor, or commit it.
- **Both keys were visible in photos shared during setup and should be replaced.**
  Meko: Settings, API Keys. Claude: platform.claude.com, Keys. Then update `.env`.
- Confirm `.env` is not tracked: `git ls-files .env` must print nothing.

## Working with Michael

- He is comfortable with Python projects but newer to terminals, Git and Windows
  file paths. Give short numbered steps and exact commands he can copy and paste.
- Environment: Windows 11, PowerShell in VS Code, Python 3.14, Git 2.55,
  project at `C:\Users\mwhar\procurement-audit`.
- Report results plainly, including failures and anything not yet tested.
