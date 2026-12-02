import json
import asyncio

import httpx
import pytest
import respx

from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from exercise import config
from exercise.tmprl import activities


async def run_flip(strings: list[str]) -> list[str]:
    return await ActivityEnvironment().run(activities.flip, strings)


@respx.mock
async def test_ok_returns_the_response_body():
    route = respx.post(config.FLIP_SERVER_URL).respond(200, json=["olleh", "-"])
    assert await run_flip(["hello", "world"]) == ["olleh", "-"]
    assert json.loads(route.calls.last.request.content) == ["hello", "world"]


@respx.mock
async def test_500_raises_a_retryable_error():
    respx.post(config.FLIP_SERVER_URL).respond(500, text="Random immediate failure occurred.")
    with pytest.raises(ApplicationError) as error:
        await run_flip(["hello"])
    assert error.value.type == "FlipServerTemporaryError"
    assert not error.value.non_retryable


@respx.mock
async def test_other_status_raises_a_non_retryable_error():
    respx.post(config.FLIP_SERVER_URL).respond(400, text="Cannot process more than 10 strings.")
    with pytest.raises(ApplicationError) as error:
        await run_flip(["hello"])
    assert error.value.type == "FlipServerFatalError"
    assert error.value.non_retryable


@respx.mock
async def test_slow_server_times_out(monkeypatch):
    monkeypatch.setattr(config, "FLIP_SERVER_CALL_TIMEOUT", 0.1)

    async def slow_response(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json=["olleh"])

    respx.post(config.FLIP_SERVER_URL).mock(side_effect=slow_response)
    with pytest.raises(TimeoutError):
        await run_flip(["hello"])
