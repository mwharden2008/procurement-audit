"""One run of the agents: its tag and the Meko conversation that holds its memories.

Every run (run_all.py, or run_one.py for one or more requests) gets its own tag,
such as "run-20261217T213000Z-4f9a2c". The Approver stores each decision memory
under one Meko conversation for the run (in per-run mode, the conversation where
the run's knowledge was retrieved), with the tag in the memory's metadata. The
Policy agent then searches memory with Meko's run_id filter set to that
conversation and keeps only memories carrying this run's tag. Memories left by
any other run, including test runs and Meko's own extracted memories, are
ignored, and nothing in Meko is deleted.

The run also remembers which requests it has decided. If an earlier request of
this run should count toward the split-purchase rule (E6) but its memory cannot
be found in Meko, the request fails with MissingRunMemory instead of being
decided as if there were no earlier order.
"""

import secrets
from datetime import datetime, timezone

from agents.facts import related_requests
from agents.knowledge import PER_REQUEST, PER_RUN, retrieve_for_run

# Seconds to wait before searching memory again when an earlier request of this
# run is not found yet (Meko may take a moment to make a new memory searchable).
MEMORY_RETRY_DELAYS = (2, 4, 8)


class MissingRunMemory(RuntimeError):
    """An earlier request decided in this run could not be found in Meko memory."""


def new_run_tag(now=None):
    now = now or datetime.now(timezone.utc)
    return f"run-{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"


class Run:
    def __init__(self, tag, memory_conversation_id, knowledge=None,
                 retry_delays=MEMORY_RETRY_DELAYS):
        self.tag = tag
        self.memory_conversation_id = memory_conversation_id  # Meko run_id of this run's memories
        self.knowledge = knowledge          # the per-run knowledge, or None in per-request mode
        self.retry_delays = retry_delays
        self.decided = []                   # fields of the requests decided in this run

    def memories_of_this_run(self, memories):
        """Only the decision memories this run stored."""
        return [m for m in memories if isinstance(m, dict)
                and (m.get("metadata") or {}).get("run_tag") == self.tag]

    def expected_earlier_requests(self, request):
        """Request IDs decided earlier in this run that E6 must take into account."""
        as_memories = [{"id": f["request_id"], "created_at": "",
                        "metadata": {k: f.get(k) for k in ("request_id", "requester", "vendor",
                                                          "amount_usd", "request_date")}}
                       for f in self.decided if f.get("amount_usd") is not None]
        return {r["request_id"] for r in related_requests(request, as_memories)}

    def record_decided(self, request):
        self.decided.append(dict(request))


async def start_run(meko, mode):
    """Give the run its tag and the conversation that will hold its memories.

    Per-run mode: the knowledge is retrieved here (raises IncompleteReferenceData
    if incomplete) and its conversation also holds the run's memories.
    Per-request mode: a conversation is opened for the run's memories alone.
    """
    tag = new_run_tag()
    if mode == PER_RUN:
        knowledge = await retrieve_for_run(meko, run_tag=tag)
        return Run(tag, knowledge.conversation_id, knowledge)
    conversation_id = await meko.start_conversation(
        title="Memories for a run (not a decision)",
        metadata={"purpose": "memories for a run", "run_tag": tag, "knowledge_mode": PER_REQUEST})
    return Run(tag, conversation_id)
