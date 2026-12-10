"""Check that the keys in .env work, with one cheap call to each service.

  Meko:   lists at most one conversation in the datapack named in
          MEKO_DATAPACK_ID and checks that Meko answers for that datapack. Not a
          knowledge search, so it does not use up the free-tier search limit,
          and it writes nothing to Meko.
  Model:  the smallest possible request (one token out) to the model named
          in MODEL (claude-haiku-5-5 if MODEL is not set).

Prints one line per service: OK, or FAILED with the type of error. It never
prints a key, any part of one, or the error's message (which could quote one).

Usage:  python check_keys.py
"""

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENT_ID = "procurement_audit"
DEFAULT_MODEL = "claude-haiku-5-5"


class DatapackMismatch(RuntimeError):
    """Meko answered for a different datapack than MEKO_DATAPACK_ID."""


def error_type(error):
    """The type of the underlying error, unwrapping exception groups. Never the message."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return type(error).__name__


def missing(env, *names):
    absent = [n for n in names if not (env.get(n) or "").strip()]
    return f"FAILED (missing {', '.join(absent)} in .env)" if absent else None


async def check_meko(env, open_meko):
    problem = missing(env, "MEKO_API_KEY", "MEKO_DATAPACK_ID")
    if problem:
        return f"Meko:  {problem}"
    try:
        async with open_meko(env["MEKO_API_KEY"].strip(), env["MEKO_DATAPACK_ID"].strip(),
                             AGENT_ID) as meko:
            answered_for = await meko.check_access()
        if answered_for != env["MEKO_DATAPACK_ID"].strip():
            raise DatapackMismatch()
    except Exception as error:
        return f"Meko:  FAILED ({error_type(error)})"
    return "Meko:  OK"


async def check_model(env, make_client):
    model = (env.get("MODEL") or "").strip() or DEFAULT_MODEL
    problem = missing(env, "ANTHROPIC_API_KEY")
    if problem:
        return f"Model: {problem}"
    try:
        client = make_client(env["ANTHROPIC_API_KEY"].strip())
        await client.messages.create(model=model, max_tokens=1,
                                     messages=[{"role": "user", "content": "Hi"}])
    except Exception as error:
        return f"Model: FAILED ({error_type(error)}) for {model}"
    return f"Model: OK ({model})"


async def run_checks(env, open_meko, make_client):
    return [await check_meko(env, open_meko), await check_model(env, make_client)]


def main():
    from anthropic import AsyncAnthropic
    from dotenv import dotenv_values

    from agents.meko_client import connect

    # Read .env into a dict, without printing it; values set in the shell fill gaps.
    env = {**os.environ, **{k: v for k, v in dotenv_values(ROOT / ".env").items() if v}}
    lines = asyncio.run(run_checks(env, connect, lambda key: AsyncAnthropic(api_key=key)))
    for line in lines:
        print(line)
    sys.exit(0 if all(line.split(None, 2)[1] == "OK" for line in lines) else 1)


if __name__ == "__main__":
    main()
