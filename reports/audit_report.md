# Procurement decisions: audit report

Generated on December 8, 2026 (UTC) from the decision traces stored in Meko. Harbor Ridge Distribution is a fictional company; all requests, people and vendors are sample data.

## 1. What was audited and where the data came from

- **Decisions audited:** 19 purchase requests, dated November 2, 2026 to November 16, 2026.
- **Source:** one Meko conversation per request. Each conversation is the trace of one decision: the Intake, Policy and Approver agents each recorded their own step in it. The traces were read with Meko's conversation_get call (messages included) and saved unchanged in the traces folder.
- **Fetched from Meko on:** December 8, 2026 (UTC).
- **Decisions were made on:** November 21, 2026 (UTC).
- **Other sources:** none for the audit figures, except where a section says otherwise (the local-record check and the token counts).

## 2. Decisions at a glance

| Decision | Meaning | Requests |
|---|---|---|
| Approve | the purchase may go ahead | 6 |
| Reject | the purchase may not go ahead as submitted | 7 |
| Escalate | a named person must review it before it can go ahead | 6 |
| **Total** |  | 19 |

## 3. Every decision

| Request | Date | Requester | Vendor | Amount | Decision | Deciding rules | Reviewer | Meko conversation ID |
|---|---|---|---|---|---|---|---|---|
| PR-001 | November 2, 2026 | Priya Nair | Summit Office Supply | $420.00 | Approve | none (no rule applied) | none | fa4155bebfb4438886d56b92dbe009b4 |
| PR-002 | November 3, 2026 | Marcus Bell | Ironclad Pallet & Rack | $7,800.00 | Approve | none (no rule applied) | none | 80b599ed3a59430db1fdccb2666a0100 |
| PR-003 | November 3, 2026 | Tomas Reyes | Corvid Systems | $5,600.00 | Approve | none (no rule applied) | none | a1472a9aec114574a27d17073e77b38f |
| PR-004 | November 4, 2026 | Marcus Bell | Apex Forklift Leasing | $9,000.00 | Reject | R2 (vendor not eligible) | none | 21be6518c77e4b67b697124edb8f36f0 |
| PR-005 | November 5, 2026 | Aisha Grant | Quickship Depot | $1,250.00 | Reject | R2 (vendor not eligible) | none | 44845910854e4bf88ba61eb50f887eae |
| PR-006 | November 5, 2026 | Aisha Grant | Redfern Packaging | $14,500.00 | Reject | R5 (missing quotes) | none | 370b67362f574f7a8a27a2756375582e |
| PR-007 | November 6, 2026 | Aisha Grant | Redfern Packaging | $22,000.00 | Approve | none (no rule applied) | none | 59fd5619c125424c90a15a0698669be9 |
| PR-008 | November 6, 2026 | Samuel Ortiz | Bluewater Fleet Services | $64,000.00 | Escalate | E1 (high value) | Finance Director | 1fff410a644448a4889e3567be21eb9a |
| PR-009 | November 9, 2026 | Lena Fischer | Brightline Janitorial | $3,900.00 | Escalate | E3 (vendor on probation) | Procurement Manager | ea053165b19a420a85ed4ef7dac69ea8 |
| PR-010 | November 9, 2026 | Lena Fischer | Brightline Janitorial | $640.00 | Approve | none (no rule applied) | none | 18c095bd76414eb1b314d2b06f25b174 |
| PR-013 | November 9, 2026 | Daniel Okafor | Keystone Safety Gear | $900.00 | Approve | none (no rule applied) | none | 4081c691036143f0ab086892eac3ff1d |
| PR-011 | November 10, 2026 | Tomas Reyes | Corvid Systems | $4,300.00 | Escalate | E4 (IT not in the pre-approved catalog) | IT Security | f520451172a24df3bbe37bcd6dd3791f |
| PR-012 | November 10, 2026 | Naomi Clarke | Halcyon Print Studio | $2,100.00 | Escalate | E5 (conflict of interest) | Compliance Officer | e2eace890b83433ab5a48cfc44974aa7 |
| PR-014 | November 12, 2026 | Daniel Okafor | Keystone Safety Gear | $850.00 | Escalate | E6 (possible split purchase) | Procurement Manager | 3c8609bf873b45c8b719c076203622a8 |
| PR-015 | November 12, 2026 | Priya Nair | Summit Office Supply | $13,200.00 | Reject | R3 (over budget) | none | 68748fd1572c458b9d21fc7ebe572f20 |
| PR-016 | November 13, 2026 | Naomi Clarke | Lanternsoft | $11,400.00 | Escalate | E2 (sole source); E4 (IT not in the pre-approved catalog) | IT Security, Procurement Manager | 34fd4594860d4166b6d3b70a0b68202a |
| PR-017 | November 13, 2026 | Priya Nair | Summit Office Supply | $500.00 | Reject | R6 (prohibited item) | none | c26fcf15c97b48f49f1ebf8c8668b351 |
| PR-018 | November 16, 2026 | Marcus Bell | Ironclad Pallet & Rack | $1,600.00 | Reject | R4 (missing manager sign-off) | none | 5326492ce03941338a7dac73e8f7db99 |
| PR-019 | November 16, 2026 | Lena Fischer | Summit Office Supply | $310.00 | Reject | R1 (incomplete request) | none | 4765fc291e7d41bd9e0671bf56df66f7 |

## 4. How often each rule decided a request

Rules starting with R reject a request; rules starting with E send it to a reviewer. A request can be decided by more than one rule.

| Rule | Requests it decided | Which |
|---|---|---|
| R1 (incomplete request) | 1 | PR-019 |
| R2 (vendor not eligible) | 2 | PR-004, PR-005 |
| R3 (over budget) | 1 | PR-015 |
| R4 (missing manager sign-off) | 1 | PR-018 |
| R5 (missing quotes) | 1 | PR-006 |
| R6 (prohibited item) | 1 | PR-017 |
| E1 (high value) | 1 | PR-008 |
| E2 (sole source) | 1 | PR-016 |
| E3 (vendor on probation) | 1 | PR-009 |
| E4 (IT not in the pre-approved catalog) | 2 | PR-011, PR-016 |
| E5 (conflict of interest) | 1 | PR-012 |
| E6 (possible split purchase) | 1 | PR-014 |

## 5. Escalations by reviewer

| Reviewer | Requests to review | Which |
|---|---|---|
| Compliance Officer | 1 | PR-012 |
| Finance Director | 1 | PR-008 |
| IT Security | 2 | PR-011, PR-016 |
| Procurement Manager | 3 | PR-009, PR-014, PR-016 |

6 requests were escalated. A request with two escalation rules can go to two reviewers, so the reviewer counts can add up to more than that.

## 6. Who settled each rule check: code or the AI model

For every request each of the 12 rules is checked. Code settles a rule when it is a matter of arithmetic or looking something up (amounts, budgets, the vendor list). The AI model settles the rules that need a judgement on the wording (whether an item is prohibited, and conflicts of interest). The model also checks every rule; where it disagrees with code, code wins and the disagreement is recorded.

| Settled by | Rule checks |
|---|---|
| Code (a calculation or lookup) | 190 |
| AI model (a judgement on the wording) | 38 |
| **Total** | 228 |

Rules the AI model settled: E5 (conflict of interest) in 19 requests; R6 (prohibited item) in 19 requests.

**Cases where code overruled the AI model:** none. In every rule check that code settled, the AI model reached the same answer.

## 7. Meko use per decision

Pieces of the knowledge base are the parts of the policy and reference data (budgets, vendor list, IT catalog) that Meko returned to the Policy agent. Memories are Meko's stored notes of earlier decisions; the Policy agent searched them for earlier orders by the same person to the same vendor.

| Request | Steps recorded | Knowledge base pieces retrieved | Memories returned by the search | Memories used | Earlier request found |
|---|---|---|---|---|---|
| PR-001 | 3 | 10 | 162 | 0 | none |
| PR-002 | 3 | 10 | 163 | 0 | none |
| PR-003 | 3 | 13 | 160 | 0 | none |
| PR-004 | 3 | 10 | 166 | 0 | none |
| PR-005 | 3 | 11 | 166 | 0 | none |
| PR-006 | 3 | 11 | 169 | 0 | none |
| PR-007 | 3 | 11 | 170 | 1 | PR-006 |
| PR-008 | 3 | 11 | 162 | 0 | none |
| PR-009 | 3 | 11 | 168 | 0 | none |
| PR-010 | 3 | 11 | 171 | 1 | PR-009 |
| PR-013 | 3 | 10 | 159 | 0 | none |
| PR-011 | 3 | 13 | 183 | 1 | PR-003 |
| PR-012 | 3 | 10 | 119 | 0 | none |
| PR-014 | 3 | 10 | 165 | 1 | PR-013 |
| PR-015 | 3 | 10 | 195 | 0 | none |
| PR-016 | 3 | 12 | 180 | 0 | none |
| PR-017 | 3 | 10 | 198 | 1 | PR-015 |
| PR-018 | 3 | 10 | 200 | 0 | none |
| PR-019 | 3 | 11 | 200 | 0 | none |

Totals: 57 steps recorded, 205 knowledge base pieces retrieved (10.8 per decision), 3,256 memories returned by memory searches and 5 used.

## 8. AI model use (tokens)

A token is a word or part of a word; model cost is charged per token. **Meko's conversation record does not include token counts** (they were sent to Meko with its token-tracking call, which conversation_get does not return), so these figures come from the local records in runs/, not from the traces.

| Tokens | Count |
|---|---|
| Read by the model (input) | 98,111 |
| Written by the model (output) | 14,885 |
| Total | 112,996 |

Model named in the traces: claude-haiku-5-5. Average per decision: 5,947 tokens.

## 9. Integrity checks

| Check | Traces that pass | Result |
|---|---|---|
| Each trace has the Intake, Policy and Approver steps, in that order | 19 of 19 | Pass |
| All 12 rules were checked | 19 of 19 | Pass |
| The explanation matches the decision, and the decision follows from the rule checks | 19 of 19 | Pass |
| The local record in runs/ agrees with the Meko trace | 19 of 19 | Pass |

**Exceptions:** none.

## 10. Test verification only: comparison with the answer key

This section is for testing the system, not part of the audit evidence. It compares each decision in the traces with data/expected_decisions.json, an answer key written by hand and never shown to the agents.

**19 of 19 decisions match the answer key** (decision, deciding rules and reviewers).
