"""Offline tests of check_keys.py, with Meko and the model faked.

No network calls and no real keys: the keys below are made up.
"""

import asyncio
from contextlib import asynccontextmanager

import check_keys

MEKO_KEY = "mk-FAKE-meko-secret-0123456789"
MODEL_KEY = "sk-ant-FAKE-model-secret-9876543210"
ENV = {"MEKO_API_KEY": MEKO_KEY, "MEKO_DATAPACK_ID": "dp-1", "ANTHROPIC_API_KEY": MODEL_KEY,
       "MODEL": "test-model"}


class AuthenticationError(Exception):
    pass


class FakeMeko:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail
        self.datapack_id = "dp-1"

    async def check_access(self):
        self.calls.append("check_access")
        if self.fail:
            raise self.fail
        return self.datapack_id


class Opener:
    def __init__(self, fail=None, group=False):
        self.meko = FakeMeko(fail if not group else None)
        self.fail_on_connect = fail if group else None
        self.args = None

    def __call__(self, api_key, datapack_id, agent_id):
        self.args = (api_key, datapack_id, agent_id)

        @asynccontextmanager
        async def connection():
            if self.fail_on_connect:
                # A failed MCP connection arrives wrapped in an exception group.
                raise ExceptionGroup("connection failed", [self.fail_on_connect])
            yield self.meko
        return connection()


class FakeClient:
    def __init__(self, fail=None):
        self.messages = self
        self.fail = fail
        self.requests = []

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        if self.fail:
            raise self.fail


def run(env=ENV, opener=None, client=None):
    opener = opener or Opener()
    client = client or FakeClient()
    keys_given = []

    def make_client(key):
        keys_given.append(key)
        return client
    lines = asyncio.run(check_keys.run_checks(env, opener, make_client))
    return lines, opener, client, keys_given


def test_both_ok_with_one_cheap_call_each():
    lines, opener, client, keys = run()
    assert lines == ["Meko:  OK", "Model: OK (test-model)"]
    assert opener.meko.calls == ["check_access"]               # not a knowledge search
    assert opener.args == (MEKO_KEY, "dp-1", "procurement_audit")
    assert keys == [MODEL_KEY]
    (request,) = client.requests
    assert request["model"] == "test-model" and request["max_tokens"] == 1


def test_failures_name_the_error_type_and_never_the_key():
    leak = f"invalid key {MEKO_KEY} / {MODEL_KEY}"
    lines, *_ = run(opener=Opener(fail=AuthenticationError(leak), group=True),
                    client=FakeClient(fail=AuthenticationError(leak)))
    assert lines == ["Meko:  FAILED (AuthenticationError)",
                     "Model: FAILED (AuthenticationError) for test-model"]
    text = "\n".join(lines)
    for key in (MEKO_KEY, MODEL_KEY):
        for piece in (key[:6], key[-6:], key[8:14]):
            assert piece not in text


def test_a_failed_meko_call_is_reported():
    lines, *_ = run(opener=Opener(fail=RuntimeError("datapack not found")))
    assert lines[0] == "Meko:  FAILED (RuntimeError)"


def test_missing_values_are_named_without_calling_anything():
    lines, opener, client, _ = run(env={"MODEL": ""})
    assert lines == ["Meko:  FAILED (missing MEKO_API_KEY, MEKO_DATAPACK_ID in .env)",
                     "Model: FAILED (missing ANTHROPIC_API_KEY in .env)"]
    assert opener.args is None and client.requests == []


def test_default_model_when_model_is_not_set():
    lines, _, client, _ = run(env={**ENV, "MODEL": ""})
    assert lines[1] == "Model: OK (claude-haiku-5-5)"
    assert client.requests[0]["model"] == "claude-haiku-5-5"


def test_meko_answering_for_another_datapack_fails():
    opener = Opener()
    opener.meko.datapack_id = "dp-other"
    lines, *_ = run(opener=opener)
    assert lines[0] == "Meko:  FAILED (DatapackMismatch)"


def test_meko_access_check_is_a_read_that_is_not_a_search():
    import json
    from types import SimpleNamespace
    from agents.meko_client import Meko

    class Session:
        async def call_tool(self, tool, arguments):
            self.tool, self.arguments = tool, arguments
            return SimpleNamespace(is_error=False, content=[SimpleNamespace(
                type="text", text=json.dumps({"datapack_id": "dp-1", "conversations": []}))])

    session = Session()
    meko = Meko(session, "dp-1", "procurement_audit")
    assert asyncio.run(meko.check_access()) == "dp-1"
    assert session.tool == "conversation_list" and session.arguments["limit"] == 1
    assert meko.knowledge_searches == 0
