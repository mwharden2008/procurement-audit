"""Decide one purchase request, or a few, with the Intake, Policy and Approver agents.

Usage:
  python run_one.py PR-004                          knowledge retrieved once, for this run
  python run_one.py PR-004 --knowledge per-request  the request searches for itself
  python run_one.py PR-013 PR-014                   several requests as one run, in date order

The requests named form one run with its own tag (agents/run_context.py): a
later request finds the memories of earlier ones in the same run, and ignores
memories from any other run. Per-run mode makes 11 Meko knowledge searches for
the run; per-request mode 8 or 9 for each request. The number made is printed
at the end.
"""

import argparse
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from anthropic import AsyncAnthropic
from dotenv import load_dotenv

from agents.facts import IncompleteReferenceData
from agents.knowledge import DEFAULT_MODE, MODES
from agents.meko_client import connect
from agents.run_context import MissingRunMemory, start_run
from agents.workflow import decide

ROOT = Path(__file__).resolve().parent
AGENT_ID = "procurement_audit"


def require(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing {name}. Add it to the .env file (see .env.example).")
    return value


def add_knowledge_option(parser):
    parser.add_argument(
        "--knowledge", choices=MODES, default=DEFAULT_MODE,
        help="per-run (default): retrieve the policy and reference data once for the run "
             "and reuse it for every request. per-request: each request makes its own "
             "searches (8 or 9 each).")


class SearchCount:
    """Meko knowledge searches made across every connection in one run."""

    def __init__(self):
        self.total = 0

    @asynccontextmanager
    async def counting(self, open_meko):
        """Open a Meko connection and add its searches to the total when it closes."""
        meko = None
        try:
            async with open_meko() as meko:
                yield meko
        finally:
            if meko is not None:
                self.total += meko.knowledge_searches


async def begin_run(open_meko, mode, searches):
    """Start the run: its tag, its memory conversation and, in per-run mode, its knowledge.

    Raises IncompleteReferenceData if the per-run knowledge is incomplete.
    """
    async with searches.counting(open_meko) as meko:
        run = await start_run(meko, mode)
    print(f"Run tag: {run.tag}; this run's memories are kept in Meko conversation "
          f"{run.memory_conversation_id}")
    if run.knowledge:
        knowledge = run.knowledge
        print(f"Knowledge for the run: {len(knowledge.results)} chunks from "
              f"{len(knowledge.retrieval)} searches, in Meko conversation {knowledge.conversation_id}")
    return run


def meko_opener():
    """A function that opens a Meko connection with the keys in .env."""
    load_dotenv(ROOT / ".env", override=True)
    meko_key = require("MEKO_API_KEY")
    datapack_id = require("MEKO_DATAPACK_ID")
    require("ANTHROPIC_API_KEY")
    return lambda: connect(meko_key, datapack_id, AGENT_ID)


async def decide_in_run(request, open_meko, llm, model, run, searches):
    async with searches.counting(open_meko) as meko:
        return await decide(request, meko, llm, model, run=run)


async def decide_one(request, open_meko, llm, model, mode, searches):
    """Decide one request as a run of its own."""
    run = await begin_run(open_meko, mode, searches)
    return await decide_in_run(request, open_meko, llm, model, run, searches)


def report(record, model, expected):
    request_id = record["request_id"]

    decision = record["decision"]
    print(f"\n{request_id}: {decision['decision']}  rules: {', '.join(decision['rules']) or 'none'}")
    if decision["reviewers"]:
        print(f"Reviewers: {', '.join(decision['reviewers'])}")
    print(f"\n{decision['explanation']}\n")
    print("Facts used:")
    for fact in decision["facts_used"]:
        print(f"  - {fact}")
    print(f"\nTokens: {record['tokens']['input']} in, {record['tokens']['output']} out ({model})")
    print(f"Meko conversation ID: {record['conversation_id']}")
    print(f"Knowledge retrieved in Meko conversation: {record['knowledge_conversation_id']}")
    print(f"Run tag: {record['run_tag']}. Decision memories from this run found: "
          f"{record['memories_from_this_run']}; other memories ignored (without this run's "
          f"tag): {record['memories_ignored_without_this_run_tag']}")
    earlier = record["decision"]["computed_facts"].get(
        "earlier_requests_same_requester_and_vendor_within_7_days") or []
    for e in earlier:
        print(f"  Earlier request used: {e['request_id']} (memory {e['memory_id']})")
    print(f"Saved to runs/{request_id}.json")

    want = expected.get(request_id)
    if want:
        match = (decision["decision"] == want["decision"]
                 and sorted(decision["rules"]) == sorted(want["rules"]))
        print(f"Answer key: {want['decision']} {want['rules']} -> {'MATCH' if match else 'DIFFERENT'}")


async def main(request_ids, mode):
    open_meko = meko_opener()
    model = os.environ.get("MODEL", "claude-haiku-5-5")

    by_id = {r["request_id"]: r for r in json.loads(
        (ROOT / "data/purchase_requests.json").read_text(encoding="utf-8"))}
    unknown = [i for i in request_ids if i not in by_id]
    if unknown:
        sys.exit(f"No request with ID {', '.join(unknown)} in data/purchase_requests.json.")
    requests = sorted((by_id[i] for i in dict.fromkeys(request_ids)),
                      key=lambda r: (r["request_date"], r["request_id"]))

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    searches, llm, records, stopped = SearchCount(), AsyncAnthropic(), [], None
    try:
        run = await begin_run(open_meko, mode, searches)
        for request in requests:
            request_id = request["request_id"]
            try:
                record = await decide_in_run(request, open_meko, llm, model, run, searches)
            except (IncompleteReferenceData, MissingRunMemory) as error:
                stopped = f"{request_id} was not decided, and the run stopped there. {error}"
                break
            (runs / f"{request_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            records.append(record)
    except IncompleteReferenceData as error:
        sys.exit(f"No request was decided. {error}")
    finally:
        print(f"Meko knowledge searches made: {searches.total} ({mode} mode)")

    # The answer key is read only after the decisions, to report the comparison.
    expected = {d["request_id"]: d for d in json.loads(
        (ROOT / "data/expected_decisions.json").read_text(encoding="utf-8"))["decisions"]}
    for record in records:
        report(record, model, expected)
    if stopped:
        sys.exit(f"\n{stopped}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Decide one or more purchase requests as one run.")
    parser.add_argument("request_ids", nargs="+", metavar="request_id", help="for example PR-004")
    add_knowledge_option(parser)
    args = parser.parse_args()
    asyncio.run(main(args.request_ids, args.knowledge))
