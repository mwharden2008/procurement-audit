# procurement-audit

**Demo video:** `[PLACEHOLDER: add the demo video link here before submission]`

## 1. What this is

Three software agents decide purchase requests for Harbor Ridge Distribution, a
fictional company, under a written procurement policy: each request is approved,
rejected, or escalated to a named reviewer. Every decision is recorded step by step
in a Meko conversation, which serves as its trace, and anyone can read a decision
back in plain words on an "explain this decision" page or in an audit report
generated from those traces. All 19 sample requests are decided, and the decisions,
traces and report are in this repository.

It answers ContextCon theme **07, "Show Your Work"** (Best Auditability).

## 2. See it without any keys

No Meko or Anthropic key is needed for this section. Nothing here calls Meko or
the AI model: the tests use a fake Meko and a fake model, and the page and report
read the saved files.

**Tested only with Python 3.14.7 on Windows 11, in Windows PowerShell.** The
macOS and Linux commands are given for convenience and have not been tested.

Windows PowerShell:

```powershell
git clone https://github.com/mwharden2008/procurement-audit.git
cd procurement-audit
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m streamlit run explain.py
```

macOS or Linux (not tested):

```bash
git clone https://github.com/mwharden2008/procurement-audit.git
cd procurement-audit
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m streamlit run explain.py
```

- **Tests:** run them with `python -m pytest` as shown, not plain `pytest`, so the
  project folder is on Python's import path. Expected result: `183 passed`.
- **Explain page:** Streamlit prints a "Local URL" in the terminal. Open it in a
  browser: usually http://localhost:8501, or the next port up, such as 8502, if 8501
  is in use. Pick a request from the list, and press Ctrl+C in the terminal to stop
  the page.
- **Audit report:** open [`reports/audit_report.md`](reports/audit_report.md). It
  is generated from the Meko traces saved in `traces/`.
- **Answer-key check:** `python tests/reference_solver.py` applies the policy in
  plain Python and prints `19 of 19 match the answer key`.

## 3. Explain one decision in two minutes: PR-014

Open the explain page and choose **PR-014: ESCALATE**.

1. **The decision and why, at the top.** "In plain words" reads: *"This request is
   not rejected, but it must be reviewed by the Procurement Manager before it can
   go ahead. Daniel Okafor ordered sixty high-visibility vests for $900.00 from the
   same vendor 3 days earlier (PR-013, on November 9, 2026). Together the two orders
   come to $1,750.00. Orders of $1,000 or more need a manager's sign-off, and each
   order alone is under that, so this may be one purchase split in two. The earlier
   order was found in Meko's memory."*
2. **The request.** PR-014 is $850.00 for one hundred pairs of cut-resistant
   gloves from Keystone Safety Gear, dated November 12, 2026. On its own it needs no
   sign-off.
3. **The rule.** "The rules that decided it" shows E6, possible split purchase: the
   policy's wording, why the rule exists, the reviewer it names, and that code (not
   the AI model) settled it.
4. **Where the earlier order came from.** Under "What each of the three agents
   did", step 2 says the Policy agent searched Meko's memory (this run only) and
   found PR-013, dated November 9, 2026, $900.00. It names the run tag
   (`run-20261217T221914Z-85a59a`) and says memories left by earlier runs were not
   used.
5. **The trace itself.** The Meko conversation ID at the bottom
   (`e0a7d09566f148ddb5828dadbd26a278`) is the full trace. The explanation the
   Approver recorded in that trace is the same text as at the top; the technical
   details section quotes the evidence for the deciding rule word for word.

The same decision appears in [`reports/audit_report.md`](reports/audit_report.md),
section 10, and its saved trace is [`traces/PR-014.json`](traces/PR-014.json).

## 4. How Meko is used

The Meko tools called, all through Meko's MCP server
([`agents/meko_client.py`](agents/meko_client.py)):

| Meko tool | Called by | What for |
|---|---|---|
| `conversation_create` | Intake agent; `run_all.py` and `run_one.py` | Opens one conversation per request: the decision's trace. In per-run mode, also one conversation per run for the knowledge searches |
| `conversation_add_message` | All three agents | Each agent records its own step, with `agent_role`, `step` and `request_id` in the metadata |
| `knowledgebase_search` | Policy agent | Retrieves the policy and reference data: 11 searches once per run (per-run mode, the default), or 8 to 9 per request (per-request mode) |
| `memory_search` | Policy agent | Finds earlier decisions of the same run (Meko's `run_id` filter), to check for split purchases |
| `track_token_usage` | Policy agent | Records the AI model's token use against the Policy step |
| `memory_add` | Approver agent | Stores a memory of each outcome, with structured metadata and the run's tag, for later requests in the same run |
| `conversation_get` | `fetch_traces.py` | Reads each trace back, with its messages, for the audit report |

- **Conversations as traces.** All three agents write to the same conversation,
  so one Meko conversation ID shows who did what, in order.
- **Knowledge base.** The datapack's knowledge base holds two files:
  `policy/procurement_policy.md` and `data/reference_data.json`. Budgets and vendor
  statuses are read from the text Meko returns, and the ID of the piece of text
  each came from is kept. If the vendor list or IT catalog was only partly
  retrieved, the request fails rather than being decided on partial data, and
  `run_all.py` retries it.
- **Two knowledge modes** ([`agents/knowledge.py`](agents/knowledge.py)).
  *Per-run* (the default): `run_all.py` opens one Meko conversation for the run,
  makes a fixed set of 11 searches (policy rules, tiers, order of evaluation, the
  whole vendor list, department budgets, IT catalog) and reuses the result for
  every request. If the vendor list, the budget table or the IT catalog is not
  retrieved whole, the run stops with a clear error before any decision.
  *Per-request*: each request makes its own searches in its own conversation, as
  in the runs so far. In both modes each request's Policy step records the mode,
  the ID of the conversation where the knowledge was retrieved, and the text and
  source of every piece it used, so the request's own trace still shows its
  knowledge. The memory search is made for each request in both modes. Both
  scripts print the number of knowledge searches made at the end.
- **Memory, one run at a time.** Each run gets its own tag (for example
  `run-20261217T204925Z-4479f1`, [`agents/run_context.py`](agents/run_context.py)).
  Each decision is stored as a memory under one Meko conversation for the run,
  with the tag in its metadata. The next request by the same person to the same
  vendor finds it with `memory_search`, using Meko's `run_id` filter for that
  conversation; code then keeps only memories with this run's tag and filters
  them by the metadata stored with them. Memories from earlier runs are ignored,
  and nothing is deleted. If an earlier request of the same run should count but
  its memory is not found after a few retries, the request stops undecided. This
  is how PR-014 finds PR-013.
- **Reading traces back.** `fetch_traces.py` calls `conversation_get` once per
  decided request and saves the result in `traces/`, with the Meko account
  identifier replaced by "[removed]". `audit_report.py` builds the report from
  those files.

## 5. How a decision is made

| Step | Agent | Uses the AI model? | What it does |
|---|---|---|---|
| 1 | Intake | No | Opens the trace, reads the request, lists any blank required fields |
| 2 | Policy | Yes | Uses the policy and reference data (retrieved once for the run, or for this request alone), searches memory, works out the facts in code, asks the model to check all 12 rules, merges the answers |
| 3 | Approver | No | Applies reject-before-escalate, names reviewers, writes the explanation, stores a memory |

- **What code settles:** everything that is arithmetic or a lookup: the approval
  band for the amount, the remaining department budget, the vendor's status, the
  IT catalog, the manager sign-off and quote requirements, and the split-purchase
  sums. There are 12 rules (R1 to R6 reject, E1 to E6 escalate); in every saved
  decision, code settled 10 of them.
- **What the AI model settles:** the two rules that need a judgement on the
  wording: R6 (is the item gift cards, alcohol or for personal use?) and E5
  (conflict of interest). The model is Claude Haiku 5.5, called through the
  Anthropic API.
- **Why:** language models are unreliable at arithmetic and at finding one value in
  a long list, so those are done in code (see [`agents/facts.py`](agents/facts.py)).
  The model still checks every rule. Where it disagrees with code, the code's
  answer is used and the disagreement is saved in the record and the trace.
- **The explanation is written in code** from the final decision and its facts
  ([`agents/plain_language.py`](agents/plain_language.py)), so it cannot say
  something different from the decision.

## 6. Results

| Live run | Date | Score against the answer key |
|---|---|---|
| Policy agent only, run 1 | November 19, 2026 | 16 of 19 |
| Policy agent only, run 2 | November 19, 2026 | 15 of 19 |
| Policy agent with code checks | November 21, 2026 (commit f9d1615) | 19 of 19 |
| Three agents, first live run | November 21, 2026 | 18 of 19 (PR-005 approved; it should have been rejected under R2) |
| Three agents, after the fix, `run_all.py --fresh` (per-request knowledge) | November 21, 2026 | 19 of 19 |
| Three agents, `run_all.py --fresh --knowledge per-run`, run tag `run-20261217T221914Z-85a59a` | December 17, 2026 (commit 15243d6) | **19 of 19** |

- The records in `runs/` and the traces in `traces/` are from the last run above.
  The policy and reference data were retrieved once for the whole run, with 11
  knowledge-base searches (13 pieces of text), instead of 155 searches. The run
  used 105,271 input and 14,874 output tokens (about 6,300 per decision), and code
  overruled the model on no rule.
- The audit report ([`reports/audit_report.md`](reports/audit_report.md)) shows,
  from the traces: 6 approved, 7 rejected and 6 escalated; 228 rule checks, 190
  settled by code and 38 by the model (R6 and E5 for each request); all four
  integrity checks pass for 19 of 19 traces, with no exceptions; 19 of 19 match the
  answer key.
- Every split-purchase check found its earlier request among this run's own
  memories only: PR-007 found PR-006, PR-010 found PR-009, PR-011 found PR-003,
  PR-014 found PR-013 and PR-017 found PR-015.
- The records and traces of the November 21 run are kept as test examples in
  `tests/fixtures/before_knowledge_modes/`.

## 7. Full setup for a live run

You need a Meko account, an Anthropic API key, and Python (tested only with 3.14.7
on Windows 11).

1. **Meko account and datapack.** Sign up for Meko, create a datapack, and upload
   two files to its knowledge base: `policy/procurement_policy.md` and
   `data/reference_data.json`. Wait until both are indexed. Copy the datapack ID.
   Do not upload `data/expected_decisions.json` (the answer key) or any other file.
2. **Meko API key.** In Meko, open Settings, then API Keys, and create a key.
3. **Anthropic API key.** Create one at platform.claude.com, under Keys.
4. **The `.env` file.** Copy `.env.example` to `.env` and fill in the values.
   `.env` is listed in `.gitignore`; never commit it.

   ```
   ANTHROPIC_API_KEY=your Anthropic key
   MEKO_API_KEY=your Meko key
   MEKO_DATAPACK_ID=your datapack ID
   MODEL=claude-haiku-5-5
   ```

   In `.env.example` the datapack ID is left empty; paste your own.
5. **Install** as in section 2.
6. **Check the keys** before a live run:

   ```powershell
   .\.venv\Scripts\python.exe check_keys.py
   ```

   (macOS or Linux: `.venv/bin/python check_keys.py`.) It makes one cheap call
   to each service and prints one line each, for example `Meko:  OK` and
   `Model: OK (claude-haiku-5-5)`, or `FAILED` with the type of error. For Meko
   it lists at most one conversation in your datapack and checks that Meko
   answers for that datapack; this is not a knowledge search, so it does not
   count toward the free-tier search limit, and it writes nothing. For the
   model it sends the smallest possible request (one token out) to the model
   named in `MODEL`. It never prints a key or any part of one.
7. **Run.** Windows PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe run_one.py PR-004
   .\.venv\Scripts\python.exe run_all.py
   .\.venv\Scripts\python.exe run_all.py --fresh
   .\.venv\Scripts\python.exe run_all.py --fresh --knowledge per-request
   .\.venv\Scripts\python.exe fetch_traces.py
   .\.venv\Scripts\python.exe audit_report.py
   ```

   macOS or Linux (not tested):

   ```bash
   .venv/bin/python run_one.py PR-004
   .venv/bin/python run_all.py
   .venv/bin/python run_all.py --fresh
   .venv/bin/python run_all.py --fresh --knowledge per-request
   .venv/bin/python fetch_traces.py
   .venv/bin/python audit_report.py
   ```

   - `run_one.py PR-004` decides one request and saves `runs/PR-004.json`.
     `run_one.py PR-013 PR-014` decides both, in date order, as one run.
   - `run_all.py` decides all 19 in date order, skips any already decided, and
     compares the results with the answer key. `--fresh` decides all 19 again.
     Requests must run in date order, because later ones look for earlier ones in
     Meko's memory.
   - `--knowledge per-run` (the default) retrieves the policy and reference data
     once for the whole run, with 11 knowledge searches. `--knowledge per-request`
     has each request search for itself: 155 searches for all 19. Both
     `run_one.py` and `run_all.py` take the option and print the number of
     knowledge searches made at the end.
   - `fetch_traces.py` saves each decision's Meko trace to `traces/`; it skips
     traces already saved. `audit_report.py` then rewrites the report.
   - The explain page names knowledge-base files using `data/meko_documents.json`,
     which holds the document IDs of the author's uploads. With your own datapack,
     the page shows the document ID instead until you update that file.

## 8. Known limits

- **Meko free tier.** It allows 1,000 knowledge-base searches in total, for the
  life of the account. A full run of the 19 requests now makes 11 searches in the
  default per-run mode, against 155 in per-request mode (the November runs used
  per-request mode; a retried request searches again). The author's account
  reached the limit on November 21, 2026; the limit was lifted by December 17,
  2026. With an account on the free tier, a full run in per-request mode uses up
  a large share of it.
- **Per-run mode depends on how Meko chunks the files.** On December 17, 2026 the
  first attempt (PR-016) stopped before any decision: Meko splits the IT catalog
  across chunks and the original 9 searches found only its start. With two more
  searches (11 in all) the vendor list, budget table and IT catalog were each
  retrieved whole, and the full 19-request run that day decided all 19 correctly.
  If Meko's chunks change, the run stops before any decision and the queries in
  `agents/knowledge.py` would need adjusting.
- **Per-request mode has not run live since the safeguards were added.** The
  November 21 run used it; the budget and IT-catalog safeguards, the saving of
  chunk text and Intake fields in records, and run tags have run live in per-run
  mode only.
- **Per-run mode gives every request all the retrieved text.** The model's
  prompt for each request holds every piece the run retrieved, so a request
  may see more text (and use more tokens) than in per-request mode.
- **Bigger Policy steps.** Each request's Policy step now carries the text of
  every piece of knowledge it used. Meko accepted it for all 19 requests of the
  December 17, 2026 run (13 pieces of text each).
- **Code overruling the model has been tested offline only.** In both live 19 of 19
  runs, code and the model agreed on every rule, so that path has never run live.
- **Budgets do not decrease.** Each request is checked against the department's
  remaining budget in `data/reference_data.json`. Approving a request does not
  reduce that figure for later requests.
- **Meko memory still holds earlier test runs,** including some wrong decisions.
  They have not been cleared, but runs from December 17, 2026 on ignore them:
  each run reads only the memories it stored itself, under its own tag.
- **Older records hold older explanation wording.** Records made before the
  current plain-language wording (such as the November 21 examples in
  `tests/fixtures/before_knowledge_modes/`) are shown with the current wording, and
  the page and report also quote the recorded explanation word for word.

## 9. Repository layout

| Path | What it is |
|---|---|
| `policy/procurement_policy.md` | Policy PROC-001: reject rules R1 to R6, escalate rules E1 to E6, approval bands T1 to T4 |
| `data/reference_data.json` | Department budgets, Approved Vendor List with statuses, Pre-Approved IT Catalog |
| `data/purchase_requests.json` | The 19 sample requests, PR-001 to PR-019 |
| `data/expected_decisions.json` | Answer key, for tests only. Never given to the agents or uploaded to Meko |
| `data/meko_documents.json` | Meko document ID to file name, for the author's two uploads |
| `agents/knowledge.py` | The two knowledge modes: the fixed per-run searches and their completeness check |
| `agents/workflow.py` | Runs Intake, Policy and Approver for one request in one Meko conversation |
| `agents/intake_agent.py`, `policy_agent.py`, `approver_agent.py` | The three agents |
| `agents/facts.py` | Arithmetic and lookups done in code, and the code's verdict on each rule |
| `agents/rules.py` | Merges code and model checks; applies reject-before-escalate |
| `agents/plain_language.py` | The plain-language explanation, shared by the Approver, the page and the report |
| `agents/meko_client.py` | Meko MCP client |
| `check_keys.py` | Checks both keys with one cheap call to each service |
| `run_one.py`, `run_all.py` | Live runs (need keys) |
| `explain.py` | The "explain this decision" page |
| `fetch_traces.py`, `audit_report.py` | Read traces back from Meko; write the audit report |
| `runs/` | One decision record per request |
| `traces/` | One Meko trace per request, as read back by `fetch_traces.py` |
| `reports/audit_report.md` | The audit report |
| `tests/` | Offline tests (183) and `reference_solver.py` |

**All data is fictional.** Harbor Ridge Distribution, its vendors, its employees
and its purchase requests are invented sample data for the ContextCon hackathon.
