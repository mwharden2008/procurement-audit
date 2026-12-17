"""Where the Policy agent's knowledge (policy text and reference data) comes from.

Two modes:

  per-run      (default) Retrieve the policy rules, tiers, order of evaluation,
               the whole Approved Vendor List, the department budgets and the
               IT catalog once, with a fixed set of searches, in one Meko
               conversation opened for the run. Every request in the run uses
               that result. 11 searches for the whole run.
  per-request  Each request makes its own searches in its own conversation
               (about 9 per request, about 170 for the 19). Kept for the final demo.

Either way, each request's Policy step records the chunks it used, with their
text and source, the mode and the ID of the conversation where they were
retrieved, so the request's own trace still shows its knowledge.

In per-run mode the vendor list, the budget table and the IT catalog must all
be retrieved whole, or the run stops with IncompleteReferenceData before any
request is decided. The per-request guards in agents/facts.py still apply too.
"""

import json

from agents.facts import (BUDGET_TABLE, IncompleteReferenceData, catalog_list,
                          vendor_list)

PER_RUN = "per-run"
PER_REQUEST = "per-request"
MODES = (PER_RUN, PER_REQUEST)
DEFAULT_MODE = PER_RUN

# The fixed searches made once per run. They cover everything any request can
# need: the IT catalog is retrieved even if no request in the run is for IT.
RUN_QUERIES = [
    "required information a purchase request must include",
    "approval tiers by amount: manager sign-off and competitive quotes",
    "reject rules R1 to R6",
    "escalate rules E1 to E6 and their reviewers",
    "order of evaluation: reject rules take priority over escalate rules",
    "department budgets remaining by department",
    "Approved Vendor List: every vendor and its status",
    "vendors with status probation or suspended",
    "Pre-Approved IT Catalog items",
    # Meko splits the catalog across chunks. The search above found only its
    # start and first entry (live run, December 17, 2026), so these two name
    # the later entries and what follows the list, to bring back the rest.
    "Pre-Approved IT Catalog: Corvid 27-inch monitor, Corvid USB-C docking station, "
    "Lanternsoft Office Suite license",
    "end of the IT catalog list, then prohibited categories and IT categories",
]


def request_queries(request):
    """The searches made for one request in per-request mode."""
    queries = [
        "required information a purchase request must include",
        "approval tiers by amount: manager sign-off and competitive quotes",
        "reject rules R1 to R6",
        "escalate rules E1 to E6 and their reviewers",
        "order of evaluation: reject rules take priority over escalate rules",
        f"department budgets remaining for {request.get('department') or 'the department'}",
        f"{request.get('vendor') or 'vendor'} vendor status on the Approved Vendor List",
        "vendors with status probation or suspended",
    ]
    if request.get("category") in ("it_hardware", "software"):
        queries.append("Pre-Approved IT Catalog items")
    return queries


def chunk_record(result):
    """What the decision record keeps about one retrieved chunk.

    Meko gives the source as document_id only; data/meko_documents.json maps
    it to a file name. Every other field Meko returned is kept under meko_fields.
    """
    return {
        "id": result["id"],
        "document_id": result.get("document_id"),
        "text": result.get("chunk_text"),
        "found_by": [],
        "meko_fields": {k: v for k, v in result.items()
                        if k not in ("id", "chunk_text", "document_id")},
    }


class Knowledge:
    """The result of a set of knowledge searches, ready for the Policy agent."""

    def __init__(self, mode, conversation_id):
        self.mode = mode
        self.conversation_id = conversation_id  # where the searches were made
        self.results = {}       # chunk ID -> Meko result, each chunk once
        self.retrieval = []     # one entry per search: query and chunk IDs
        self.chunk_log = {}     # chunk ID -> chunk_record

    async def search(self, meko, queries):
        for query in queries:
            results = await meko.search_knowledge(self.conversation_id, query)
            self.retrieval.append({"query": query, "chunk_ids": [r["id"] for r in results]})
            for result in results:
                self.results.setdefault(result["id"], result)
                self.chunk_log.setdefault(result["id"], chunk_record(result))["found_by"].append(query)
        return self

    @property
    def chunks(self):
        """The retrieved chunks, in Meko's result shape, for compute_facts and the prompt."""
        return list(self.results.values())

    def trace_entry(self, searches_for_this_request):
        """What the Policy step records about the knowledge it used."""
        return {
            "mode": self.mode,
            "retrieved_in_conversation": self.conversation_id,
            "searches_for_this_request": searches_for_this_request,
            "searches": self.retrieval,
            "chunks": [{"id": c["id"], "document_id": c["document_id"], "text": c["text"],
                        "found_by": c["found_by"]} for c in self.chunk_log.values()],
        }


def run_knowledge_problems(chunks):
    """What the per-run knowledge lacks: the whole vendor list, budget table and IT catalog."""
    problems = []
    vendors = vendor_list(chunks)
    if not vendors["complete"]:
        problems.append(f"Vendor list (rule R2): {vendors['reason']}.")
    if not any(BUDGET_TABLE.search(c.get("chunk_text", "")) for c in chunks):
        problems.append("Department budgets (rule R3): the whole department budget table "
                        "was not retrieved.")
    catalog = catalog_list(chunks)
    if not catalog["complete"]:
        problems.append(f"IT catalog (rule E4): {catalog['reason']}.")
    return problems


async def retrieve_for_run(meko, title="Knowledge for a run (not a decision)", run_tag=None):
    """Open the run-level conversation, make the fixed searches and check completeness.

    The searches and the completeness check are recorded in that conversation.
    Raises IncompleteReferenceData, after recording the failure, if the vendor
    list, the budget table or the IT catalog was not retrieved whole. `run_tag`
    (agents/run_context.py) is recorded with the conversation and the step,
    because the run's decision memories are stored in this conversation too.
    """
    tag = {"run_tag": run_tag} if run_tag else {}
    conversation_id = await meko.start_conversation(
        title=title, metadata={"purpose": "knowledge for a run", "knowledge_mode": PER_RUN, **tag})
    knowledge = await Knowledge(PER_RUN, conversation_id).search(meko, RUN_QUERIES)
    problems = run_knowledge_problems(knowledge.chunks)
    status = "failed" if problems else "complete"
    summary = ("No request was decided because the reference data needed was not retrieved "
               "in full. " + " ".join(problems) + " Run the command again to retry the retrieval."
               if problems else
               f"Retrieved the policy and reference data once for the run with {len(RUN_QUERIES)} "
               f"searches: {len(knowledge.results)} chunks. The vendor list, the department "
               f"budget table and the IT catalog were each retrieved whole.")
    await meko.add_message(
        conversation_id,
        input_text=json.dumps({"queries": RUN_QUERIES}),
        output_text=json.dumps({"status": status, "problems": problems,
                                **knowledge.trace_entry(len(RUN_QUERIES))}),
        reasoning=summary,
        plan=["Make a fixed set of knowledge searches once for the whole run.",
              "Check that the vendor list, budget table and IT catalog are each complete.",
              "Give the result to the Policy agent for every request in the run."],
        metadata={"agent_role": "policy", "step": "knowledge for the run",
                  "knowledge_mode": PER_RUN, "status": status,
                  "knowledge_searches": len(RUN_QUERIES),
                  "knowledge_chunk_ids": list(knowledge.results), **tag},
    )
    if problems:
        raise IncompleteReferenceData(summary)
    return knowledge
