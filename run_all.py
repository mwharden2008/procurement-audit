"""Decide every purchase request, in date order, with the three agents.

Requests that already have a record in runs/ are skipped, so a run that
stopped partway can be resumed by running the same command again.

Usage:
  python run_all.py                          decide the requests that have no record yet
  python run_all.py --fresh                  decide all of them again
  python run_all.py --knowledge per-request  each request searches Meko for itself

Knowledge modes (agents/knowledge.py):
  per-run      (default) the policy and reference data are retrieved once, with
               11 searches, in one Meko conversation for the run, and reused
               for every request. If the vendor list, the budget table or the IT
               catalog is not retrieved whole, the run stops before any decision.
  per-request  each request makes its own searches: about 9 per request, about
               170 for all 19.

Each run gets its own tag (agents/run_context.py). Decision memories are kept
under the run's memory conversation with that tag, and later requests in the
run ignore memories from any other run.

The number of Meko knowledge searches the run made is printed at the end.
"""

import argparse
import asyncio
import json
import os

from anthropic import AsyncAnthropic

from agents.facts import IncompleteReferenceData
from agents.workflow import decide
from run_one import ROOT, SearchCount, add_knowledge_option, begin_run, meko_opener


def describe(error):
    """Name the underlying error when it is wrapped in an exception group."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return f"{type(error).__name__}: {error}"


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


async def decide_all(requests, open_meko, llm, model, mode, runs, fresh):
    """Decide each request that needs it and save its record in `runs`.

    Returns (failed request IDs, knowledge searches made, run error or None).
    """
    searches = SearchCount()
    todo = [r for r in requests if fresh or not (runs / f"{r['request_id']}.json").exists()]
    for request in requests:
        if request not in todo:
            print(f"{request['request_id']}  already decided, skipped")

    run = None
    if todo:
        try:
            run = await begin_run(open_meko, mode, searches)
        except IncompleteReferenceData as error:
            return [], searches.total, str(error)
        except Exception as error:
            return [], searches.total, f"The run could not be started: {describe(error)}"

    failed = []
    for request in todo:
        request_id = request["request_id"]
        record_path = runs / f"{request_id}.json"
        if record_path.exists():
            record_path.unlink()  # a fresh decision replaces the old record
        record = None
        for attempt in (1, 2):
            try:
                # One Meko connection per request, so a dropped connection
                # stops only that request.
                async with searches.counting(open_meko) as meko:
                    record = await decide(request, meko, llm, model, run=run)
                break
            except Exception as error:  # keep going; the request can be retried
                print(f"{request_id}  attempt {attempt} failed: {describe(error)}")
        if record is None:
            failed.append(request_id)
            continue
        record_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        decision = record["decision"]
        print(f"{request_id}  {decision['decision']:<8} {', '.join(decision['rules'])}")
    return failed, searches.total, None


def compare_with_answer_key(requests, runs):
    expected = {d["request_id"]: d for d in load_json("data/expected_decisions.json")["decisions"]}
    print("\nResults against the answer key")
    matched = decided = tokens_in = tokens_out = 0
    for request in requests:
        request_id = request["request_id"]
        record_path = runs / f"{request_id}.json"
        if not record_path.exists():
            print(f"  {request_id}  no record")
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        got, want = record["decision"], expected[request_id]
        ok = got["decision"] == want["decision"] and sorted(got["rules"]) == sorted(want["rules"])
        decided += 1
        matched += ok
        tokens_in += record["tokens"]["input"]
        tokens_out += record["tokens"]["output"]
        if not ok:
            print(f"  {request_id}  DIFFERENT: got {got['decision']} {got['rules']}, "
                  f"expected {want['decision']} {want['rules']}")
    print(f"\n{matched} of {decided} decided requests match the answer key "
          f"({len(requests)} requests in total)")
    print(f"Tokens across these records: {tokens_in} in, {tokens_out} out")


async def main(fresh, mode):
    open_meko = meko_opener()
    model = os.environ.get("MODEL", "claude-haiku-5-5")
    requests = sorted(load_json("data/purchase_requests.json"),
                      key=lambda r: (r["request_date"], r["request_id"]))
    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)

    failed, searches, run_error = await decide_all(requests, open_meko, AsyncAnthropic(), model,
                                                   mode, runs, fresh)
    if run_error:
        print(f"\nThe run stopped before any decision. {run_error}")
    else:
        compare_with_answer_key(requests, runs)
        if failed:
            print(f"Failed and not recorded: {', '.join(failed)}. Run the command again to retry them.")
    print(f"Meko knowledge searches made in this run: {searches} ({mode} mode)")
    if run_error:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Decide every purchase request.")
    parser.add_argument("--fresh", action="store_true", help="decide every request again")
    add_knowledge_option(parser)
    args = parser.parse_args()
    asyncio.run(main(args.fresh, args.knowledge))
