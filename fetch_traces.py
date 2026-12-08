"""Fetch the Meko trace of every decided request, for the audit report.

For each record in runs/, call Meko's conversation_get once (with its
messages) and save the answer to traces/<request_id>.json. A trace already
saved is skipped, so the command can be run again after a stop.

Meko's account identifier (user_id) is replaced with "[removed]" before
saving; everything else is saved as Meko returned it.

Only conversation_get is called: no knowledge base search, no model call.
If Meko answers with a limit error, fetching stops and the count saved so far
is printed.

Usage:  python fetch_traces.py
"""

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
TRACES = ROOT / "traces"


class LimitReached(RuntimeError):
    """Meko refused a call because a usage limit was reached."""


def is_limit_error(error):
    text = str(error).lower()
    return "limit" in text or "429" in text or "quota" in text


REDACTED_FIELDS = ("user_id",)
REMOVED = "[removed]"


def redact(value):
    """A copy of Meko's answer with account identifiers (user_id) replaced by "[removed]".

    Applies at any depth, so a user_id inside a message is removed too.
    Everything else is kept unchanged.
    """
    if isinstance(value, dict):
        return {k: (REMOVED if k in REDACTED_FIELDS and v is not None else redact(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def redact_saved(traces_dir=TRACES):
    """Apply `redact` to traces already saved. Returns how many files changed."""
    changed = 0
    for path in sorted(Path(traces_dir).glob("PR-*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        cleaned = redact(saved)
        if cleaned != saved:
            path.write_text(json.dumps(cleaned, indent=2), encoding="utf-8")
            changed += 1
    return changed


def records(runs_dir):
    """(request ID, conversation ID) for each saved decision record, in ID order."""
    found = []
    for path in sorted(Path(runs_dir).glob("PR-*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        found.append((record["request_id"], record["conversation_id"]))
    return found


async def fetch_all(meko, runs_dir=RUNS, traces_dir=TRACES, now=None):
    """Fetch and save each missing trace. Returns a summary dict.

    Stops at the first limit error and reports it in the summary; any other
    error is re-raised after the traces saved so far are kept on disk.
    """
    traces_dir = Path(traces_dir)
    traces_dir.mkdir(exist_ok=True)
    saved, skipped, stopped = [], [], None
    for request_id, conversation_id in records(runs_dir):
        target = traces_dir / f"{request_id}.json"
        if target.exists():
            skipped.append(request_id)
            continue
        try:
            conversation = await meko.get_conversation(conversation_id)
        except Exception as error:  # noqa: BLE001 - classified below
            if is_limit_error(error):
                stopped = f"{request_id}: {error}"
                break
            raise
        if isinstance(conversation, dict) and conversation.get("error"):
            if is_limit_error(conversation["error"]):
                stopped = f"{request_id}: {conversation['error']}"
                break
        fetched_at = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
        target.write_text(json.dumps({
            "request_id": request_id,
            "conversation_id": conversation_id,
            "fetched_at": fetched_at,
            "source": "Meko conversation_get, include_messages=true",
            "conversation": redact(conversation),
        }, indent=2), encoding="utf-8")
        saved.append(request_id)
    return {"saved": saved, "skipped": skipped, "stopped": stopped}


def describe(error):
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return f"{type(error).__name__}: {error}"


async def main():
    from dotenv import load_dotenv

    from agents.meko_client import connect
    from run_one import AGENT_ID, require

    load_dotenv(ROOT / ".env", override=True)
    meko_key = require("MEKO_API_KEY")
    datapack_id = require("MEKO_DATAPACK_ID")

    async with connect(meko_key, datapack_id, AGENT_ID) as meko:
        summary = await fetch_all(meko)

    total = len(summary["saved"]) + len(summary["skipped"])
    print(f"Saved {len(summary['saved'])} new trace(s) to traces/; "
          f"{len(summary['skipped'])} were already saved; {total} in all.")
    if summary["stopped"]:
        print(f"Stopped: Meko returned a limit error ({summary['stopped']}). "
              f"{total} trace(s) are saved. Run again once the limit allows.")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception as error:  # noqa: BLE001
        sys.exit(f"Fetching traces failed: {describe(error)}")
