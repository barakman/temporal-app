import uuid
import shutil
from collections.abc import AsyncIterator

import pytest

from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ActivityError, ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from exercise import shared
from exercise.tmprl import workflows


@pytest.fixture(scope="session")
async def env() -> AsyncIterator[WorkflowEnvironment]:
    # A local Temporal dev server; uses the installed Temporal CLI if there is one,
    # otherwise the SDK downloads it on first use.
    async with await WorkflowEnvironment.start_local(
        dev_server_existing_path=shutil.which("temporal"),
    ) as env:
        yield env


class FakeFlip:
    """Replaces the real activity (registered under the same name, "flip"): returns "-" for a
    string listed in `failures` the given number of times, and raises the errors in `errors`
    (one per call, in order) before answering normally."""

    def __init__(self, failures: dict[str, int] | None = None, errors: list[Exception] | None = None):
        self.failures = dict(failures or {})
        self.errors = list(errors or [])
        self.calls: list[list[str]] = []

    @activity.defn(name="flip")
    async def flip(self, strings: list[str]) -> list[str]:
        self.calls.append(list(strings))
        if self.errors:
            raise self.errors.pop(0)
        response = []
        for string in strings:
            if self.failures.get(string, 0) > 0:
                self.failures[string] -= 1
                response.append("-")
            else:
                response.append(string[::-1])
        return response


async def run_workflow(env: WorkflowEnvironment, fake: FakeFlip, strings: list[str]):
    task_queue = f"test-{uuid.uuid4()}"
    async with Worker(
        env.client,
        task_queue=task_queue,
        workflows=[workflows.Flip],
        activities=[fake.flip],
    ):
        handle = await env.client.start_workflow(
            workflows.Flip.run,
            shared.Params(strings=strings),
            id=f"test-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        try:
            result = await handle.result()
        finally:
            # Queries are answered by a worker, so read the counters before it stops
            progress = await handle.query(workflows.Flip.progress)
            strings_flipped = await handle.query(workflows.Flip.num_of_strings_flipped)
            http_ok_received = await handle.query(workflows.Flip.num_of_http_ok_received)
        assert (strings_flipped, http_ok_received) == (
            progress.strings_flipped,
            progress.http_ok_received,
        )
        return result, progress


async def test_flips_all_strings_and_counts(env):
    strings = [f"str{chr(ord('a') + n)}" for n in range(15)]
    fake = FakeFlip(failures={"stra": 1, "strn": 2})
    result, progress = await run_workflow(env, fake, strings)
    assert result.strings == [string[::-1] for string in strings]
    assert progress.strings_flipped == len(strings)
    assert progress.http_ok_received == len(fake.calls)


async def test_invalid_input_fails_without_calling_the_server(env):
    fake = FakeFlip()
    with pytest.raises(WorkflowFailureError) as error:
        await run_workflow(env, fake, ["hello", "World"])
    assert isinstance(error.value.cause, ApplicationError)
    assert error.value.cause.type == "InvalidInput"
    assert fake.calls == []


async def test_retryable_error_is_retried(env):
    error = ApplicationError("500", type="FlipServerTemporaryError", non_retryable=False)
    fake = FakeFlip(errors=[error])
    result, progress = await run_workflow(env, fake, ["hello"])
    assert result.strings == ["olleh"]
    assert len(fake.calls) == 2
    assert progress.http_ok_received == 1  # The failed attempt is not an HTTP 200


async def test_non_retryable_error_fails_the_workflow(env):
    error = ApplicationError("400", type="FlipServerFatalError", non_retryable=True)
    fake = FakeFlip(errors=[error])
    with pytest.raises(WorkflowFailureError) as failure:
        await run_workflow(env, fake, ["hello"])
    assert isinstance(failure.value.cause, ActivityError)
    assert isinstance(failure.value.cause.cause, ApplicationError)
    assert failure.value.cause.cause.type == "FlipServerFatalError"
    assert len(fake.calls) == 1
