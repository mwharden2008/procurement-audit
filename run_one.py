"""Decide one purchase request with the Intake, Policy and Approver agents.

Usage:
  python run_one.py PR-004                          knowledge retrieved once, for this run
  python run_one.py PR-004 --knowledge per-request  the request searches for itself

For one request, per-run mode makes 11 Meko knowledge searches and per-request
mode 8 or 9. The number made is printed at the end.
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
from agents.knowledge import DEFAULT_MODE, MODES, PER_RUN, retrieve_for_run
from agents.meko_client import connect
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
             "searches (about 9 each).")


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


async def knowledge_for_run(open_meko, mode, searches):
    """In per-run mode, retrieve the knowledge once (raises if incomplete); else None."""
    if mode != PER_RUN:
        return None
    async with searches.counting(open_meko) as meko:
        knowledge = await retrieve_for_run(meko)
    print(f"Knowledge for the run: {len(knowledge.results)} chunks from "
          f"{len(knowledge.retrieval)} searches, in Meko conversation {knowledge.conversation_id}")
    return knowledge


def meko_opener():
    """A function that opens a Meko connection with the keys in .env."""
    load_dotenv(ROOT / ".env", override=True)
    meko_key = require("MEKO_API_KEY")
    datapack_id = require("MEKO_DATAPACK_ID")
    require("ANTHROPIC_API_KEY")
    return lambda: connect(meko_key, datapack_id, AGENT_ID)


async def decide_one(request, open_meko, llm, model, mode, searches):
    knowledge = await knowledge_for_run(open_meko, mode, searches)
    async with searches.counting(open_meko) as meko:
        return await decide(request, meko, llm, model, knowledge)


async def main(request_id, mode):
    open_meko = meko_opener()
    model = os.environ.get("MODEL", "claude-haiku-5-5")

    requests = json.loads((ROOT / "data/purchase_requests.json").read_text(encoding="utf-8"))
    request = next((r for r in requests if r["request_id"] == request_id), None)
    if request is None:
        sys.exit(f"No request with ID {request_id} in data/purchase_requests.json.")

    searches = SearchCount()
    try:
        record = await decide_one(request, open_meko, AsyncAnthropic(), model, mode, searches)
    except IncompleteReferenceData as error:
        sys.exit(f"{request_id} was not decided. {error}")
    finally:
        print(f"Meko knowledge searches made: {searches.total} ({mode} mode)")

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    (runs / f"{request_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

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
    print(f"Saved to runs/{request_id}.json")

    # The answer key is read only after the decision, to report the comparison.
    expected = {d["request_id"]: d for d in json.loads(
        (ROOT / "data/expected_decisions.json").read_text(encoding="utf-8"))["decisions"]}
    want = expected.get(request_id)
    if want:
        match = (decision["decision"] == want["decision"]
                 and sorted(decision["rules"]) == sorted(want["rules"]))
        print(f"Answer key: {want['decision']} {want['rules']} -> {'MATCH' if match else 'DIFFERENT'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Decide one purchase request.")
    parser.add_argument("request_id", help="for example PR-004")
    add_knowledge_option(parser)
    args = parser.parse_args()
    asyncio.run(main(args.request_id, args.knowledge))
