# Procurement decisions: audit report

Generated on December 10, 2026 (UTC) from the decision traces stored in Meko. Harbor Ridge Distribution is a fictional company; all requests, people and vendors are sample data.

## 1. What was audited and where the data came from

- **Decisions audited:** 19 purchase requests, dated November 2, 2026 to November 16, 2026.
- **Source:** one Meko conversation per request. Each conversation is the trace of one decision: the Intake, Policy and Approver agents each recorded their own step in it. The traces were read with Meko's call for reading back a stored conversation, with all its messages, and saved in the traces folder.
- **One change from what Meko returned:** in 19 of 19 traces the Meko account identifier was replaced with "[removed]" before saving, so the account is not published. It plays no part in any decision or check; everything else is saved as Meko returned it.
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

Pieces of the knowledge base are the parts of the policy and reference data (budgets, vendor list, IT catalog) that Meko returned and the Policy agent used. Memories are Meko's stored notes of earlier decisions; the Policy agent searched them for earlier orders by the same person to the same vendor.

| Request | Steps recorded | Policy and reference data | Knowledge base pieces used | Text of each piece in the trace | Memories returned by the search | Memories used | Earlier request found |
|---|---|---|---|---|---|---|---|
| PR-001 | 3 | Retrieved for this request alone | 10 | no | 162 | 0 | none |
| PR-002 | 3 | Retrieved for this request alone | 10 | no | 163 | 0 | none |
| PR-003 | 3 | Retrieved for this request alone | 13 | no | 160 | 0 | none |
| PR-004 | 3 | Retrieved for this request alone | 10 | no | 166 | 0 | none |
| PR-005 | 3 | Retrieved for this request alone | 11 | no | 166 | 0 | none |
| PR-006 | 3 | Retrieved for this request alone | 11 | no | 169 | 0 | none |
| PR-007 | 3 | Retrieved for this request alone | 11 | no | 170 | 1 | PR-006 |
| PR-008 | 3 | Retrieved for this request alone | 11 | no | 162 | 0 | none |
| PR-009 | 3 | Retrieved for this request alone | 11 | no | 168 | 0 | none |
| PR-010 | 3 | Retrieved for this request alone | 11 | no | 171 | 1 | PR-009 |
| PR-013 | 3 | Retrieved for this request alone | 10 | no | 159 | 0 | none |
| PR-011 | 3 | Retrieved for this request alone | 13 | no | 183 | 1 | PR-003 |
| PR-012 | 3 | Retrieved for this request alone | 10 | no | 119 | 0 | none |
| PR-014 | 3 | Retrieved for this request alone | 10 | no | 165 | 1 | PR-013 |
| PR-015 | 3 | Retrieved for this request alone | 10 | no | 195 | 0 | none |
| PR-016 | 3 | Retrieved for this request alone | 12 | no | 180 | 0 | none |
| PR-017 | 3 | Retrieved for this request alone | 10 | no | 198 | 1 | PR-015 |
| PR-018 | 3 | Retrieved for this request alone | 10 | no | 200 | 0 | none |
| PR-019 | 3 | Retrieved for this request alone | 11 | no | 200 | 0 | none |

**How the policy and reference data were retrieved.** Retrieved for the request alone, in its own Meko conversation: 19 of 19. Retrieved once for a whole run, in a separate Meko conversation, and shared by every request in that run: 0 of 19. Either way the memory search was made for each request on its own. Traces saved before December 10, 2026 do not name the way of retrieving; every one of them was made for the request alone and is counted so here.

Totals: 57 steps recorded, 205 knowledge base pieces used (10.8 per decision), 3,256 memories returned by memory searches and 5 used.

## 8. AI model use (tokens)

A token is a word or part of a word; model cost is charged per token. **Meko's conversation record does not include token counts** (they were sent to Meko with its token-tracking call, and reading back a conversation does not return them), so these figures come from the local records in runs/, not from the traces.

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

## 10. Each decision explained

For each request: the reason in plain words, written from the facts in the trace, and then the explanation exactly as the Approver agent recorded it in the trace. Where the recorded text uses a code or a field name, a key below it says what it means.

### PR-001: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. Summit Office Supply is on the company's Approved Vendor List, marked approved. This order, for $420.00, fits within the $12,000.00 the HR department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order is under that.

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'approved'. $420.00 is within the department's remaining budget of $12,000.00. $420.00 is under $1,000, so no manager sign-off is needed.

### PR-002: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. Ironclad Pallet & Rack is on the company's Approved Vendor List, marked approved. This order, for $7,800.00, fits within the $45,000.00 the Warehouse department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order has one recorded (Elena Voss).

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'approved'. $7,800.00 is within the department's remaining budget of $45,000.00. $7,800.00 is $1,000 or more and a manager sign-off is recorded.

### PR-003: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. Corvid Systems is on the company's Approved Vendor List, marked approved. This order, for $5,600.00, fits within the $80,000.00 the IT department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order has one recorded (Hannah Cho).

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'approved'. $5,600.00 is within the department's remaining budget of $80,000.00. $5,600.00 is $1,000 or more and a manager sign-off is recorded.

### PR-004: Reject

**In plain words:** This request is rejected. Apex Forklift Leasing is suspended on the company's Approved Vendor List. The company buys only from vendors it has checked and approved, and never from a suspended one.

**As recorded in the trace** (word for word):

> This request is rejected. The vendor's status on the Approved Vendor List is 'suspended'.

### PR-005: Reject

**In plain words:** This request is rejected. Quickship Depot is not on the company's Approved Vendor List. The whole list (10 vendors) was checked. The company buys only from vendors it has checked and approved, and never from a suspended one.

**As recorded in the trace** (word for word):

> This request is rejected. The vendor is not on the Approved Vendor List. The whole list (10 vendors) was retrieved and does not include it.

### PR-006: Reject

**In plain words:** This request is rejected. Orders of $10,000 or more need three competitive quotes, or a statement that only one supplier can provide the item. This order, for $14,500.00, has only 1 quote attached and no such statement. Comparing quotes on large orders makes sure the company does not overpay.

**As recorded in the trace** (word for word):

> This request is rejected. $14,500.00 is $10,000 or more with 1 quote(s) attached and no sole-source justification.

### PR-007: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. Redfern Packaging is on the company's Approved Vendor List, marked approved. This order, for $22,000.00, fits within the $120,000.00 the Operations department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order has one recorded (Victor Lam). Orders of $10,000 or more need three competitive quotes, and this order has 3 quotes attached. Aisha Grant ordered a bulk order of corrugated shipping boxes for $14,500.00 from the same vendor 1 day earlier (PR-006, on November 5, 2026). Together the two orders come to $36,500.00. That total needs no more sign-off or quotes than the largest order alone, so this is not treated as a split purchase. The earlier order was found in Meko's memory.

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'approved'. $22,000.00 is within the department's remaining budget of $120,000.00. $22,000.00 is $1,000 or more and a manager sign-off is recorded.

### PR-008: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the Finance Director before it can go ahead. Orders of $50,000 or more need a Finance Director review, and this order, for $64,000.00, is that large. The largest orders carry enough risk that a senior finance officer must check them.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the Finance Director before it can go ahead. $64,000.00 is $50,000 or more.

### PR-009: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the Procurement Manager before it can go ahead. Brightline Janitorial is on probation on the Approved Vendor List because of recent problems, and orders over $2,500 from a vendor on probation must be reviewed. This order, for $3,900.00, is over that. A vendor on probation has had recent problems, so its larger orders are checked before the company commits.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the Procurement Manager before it can go ahead. The vendor's status is 'probation' and $3,900.00 is more than $2,500.

### PR-010: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. This order, for $640.00, fits within the $30,000.00 the Facilities department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order is under that. Brightline Janitorial is on probation on the Approved Vendor List because of recent problems, and orders over $2,500 from a vendor on probation must be reviewed. This order is not. Lena Fischer ordered a deep-clean contract for the main warehouse floor for $3,900.00 from the same vendor earlier the same day (PR-009, on November 9, 2026). Together the two orders come to $4,540.00. That total needs no more sign-off or quotes than the largest order alone, so this is not treated as a split purchase. The earlier order was found in Meko's memory.

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'probation'. $640.00 is within the department's remaining budget of $30,000.00. $640.00 is under $1,000, so no manager sign-off is needed.

### PR-013: Approve

**In plain words:** This request is approved. It meets every rule in the procurement policy. Keystone Safety Gear is on the company's Approved Vendor List, marked approved. This order, for $900.00, fits within the $45,000.00 the Warehouse department has left this quarter. Orders of $1,000 or more need a manager's sign-off, and this order is under that.

**As recorded in the trace** (word for word):

> This request is approved. It meets every rule in the procurement policy. The vendor is on the Approved Vendor List with status 'approved'. $900.00 is within the department's remaining budget of $45,000.00. $900.00 is under $1,000, so no manager sign-off is needed.

### PR-011: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the IT Security team before it can go ahead. The request, for one GPU workstation for route-optimization modeling, is for IT hardware or software that is not on the company's Pre-Approved IT Catalog. Computers and software that are not on the pre-approved list could put company systems or data at risk, so IT Security checks them first.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the IT Security team before it can go ahead. The category is IT hardware or software and the item is not in the Pre-Approved IT Catalog.

### PR-012: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the Compliance Officer before it can go ahead. Naomi Clarke declared a personal or financial relationship with Halcyon Print Studio. The note on the request says: The requester's spouse is a co-owner of Halcyon Print Studio. An employee with a personal or financial tie to a vendor may not choose fairly, so someone independent checks the purchase.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the Compliance Officer before it can go ahead. The requester's spouse is a co-owner of Halcyon Print Studio, and the conflict of interest is declared (conflict_of_interest_declared: true).

Key to the recorded text: "conflict_of_interest_declared" in the quote means whether the requester declared a personal or financial tie to the vendor.

### PR-014: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the Procurement Manager before it can go ahead. Daniel Okafor ordered sixty high-visibility vests for $900.00 from the same vendor 3 days earlier (PR-013, on November 9, 2026). Together the two orders come to $1,750.00. Orders of $1,000 or more need a manager's sign-off, and each order alone is under that, so this may be one purchase split in two. The earlier order was found in Meko's memory.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the Procurement Manager before it can go ahead. With PR-013, the combined amount is $1,750.00 (tier T2). The highest tier of any single request is T1, so the combined tier is higher.

Key to the recorded text: T1 means orders under $1,000 need no extra sign-off. T2 means orders of $1,000 to $9,999.99 need a manager's sign-off.

### PR-015: Reject

**In plain words:** This request is rejected. This order, for $13,200.00, is more than the $12,000.00 the HR department has left in its budget this quarter. A department may not spend more than it has left in its budget for the quarter.

**As recorded in the trace** (word for word):

> This request is rejected. $13,200.00 is more than the department's remaining budget of $12,000.00.

### PR-016: Escalate

**In plain words:** This request is not rejected, but it must be reviewed by the IT Security team and the Procurement Manager before it can go ahead. Orders of $10,000 or more normally need three competitive quotes. Instead, this order, for $11,400.00, has a statement attached that only one supplier can provide the item (a sole-source justification). Skipping the usual three quotes is allowed only when just one supplier can provide the item, and someone must confirm that is true. The request, for a Lanternsoft Insight analytics platform, annual license, is for IT hardware or software that is not on the company's Pre-Approved IT Catalog. Computers and software that are not on the pre-approved list could put company systems or data at risk, so IT Security checks them first.

**As recorded in the trace** (word for word):

> This request is not rejected, but it must be reviewed by the IT Security team and the Procurement Manager before it can go ahead. $11,400.00 is $10,000 or more and a sole-source justification is attached. The category is IT hardware or software and the item is not in the Pre-Approved IT Catalog.

### PR-017: Reject

**In plain words:** This request is rejected. The AI model read the request and judged that the request, for twenty $25 gift cards for staff recognition, is for gift cards, alcohol or items for personal use. Company money may not be spent on gift cards, alcohol or items for personal use.

**As recorded in the trace** (word for word):

> This request is rejected. The request is for twenty $25 gift cards, which is a prohibited item (category: gift_cards).

Key to the recorded text: "gift_cards" in the quote means the category gift cards.

### PR-018: Reject

**In plain words:** This request is rejected. Orders of $1,000 or more need a manager's sign-off, and this order, for $1,600.00, has none recorded. A manager must know about and agree to larger spending.

**As recorded in the trace** (word for word):

> This request is rejected. $1,600.00 is $1,000 or more and a manager sign-off is not recorded.

### PR-019: Reject

**In plain words:** This request is rejected. The request leaves out the business reason for the purchase. A request must give every piece of required information so that it can be checked.

**As recorded in the trace** (word for word):

> This request is rejected. Missing required fields: justification.

## 11. Test verification only: comparison with the answer key

This section is for testing the system, not part of the audit evidence. It compares each decision in the traces with data/expected_decisions.json, an answer key written by hand and never shown to the agents.

**19 of 19 decisions match the answer key** (decision, deciding rules and reviewers).
