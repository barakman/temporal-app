import sys
import uuid
import asyncio
import contextlib

from exercise import config, shared

from temporalio.service import RPCError
from temporalio.client import Client, WorkflowHandle, WorkflowFailureError
from temporalio.client import WorkflowQueryFailedError, WorkflowQueryRejectedError


async def print_progress(workflow: WorkflowHandle) -> None:
    try:
        progress = await workflow.query(
            query=shared.PROGRESS_QUERY_NAME,
            result_type=shared.Progress,
        )
    except (RPCError, WorkflowQueryFailedError, WorkflowQueryRejectedError) as error:
        print(
            f"Could not query progress "
            f"({type(error).__name__}): {error}",
            file=sys.stderr,
        )
    else:
        print(
            f"{progress.strings_flipped} strings flipped, "
            f"{progress.http_ok_received} HTTP OK received",
            file=sys.stderr,
        )


async def display_progress(workflow: WorkflowHandle, interval: float) -> None:
    while True:
        await print_progress(workflow)
        await asyncio.sleep(interval)


async def flip_strings(strings: list[str]) -> list[str]:
    client = await Client.connect(config.TEMPORAL_SERVER_ADDRESS)

    workflow = await client.start_workflow(
        workflow=shared.WORKFLOW_NAME,
        arg=shared.Params(strings=strings),
        result_type=shared.Result,
        id=f"flip-{uuid.uuid4()}",
        task_queue=config.TASK_QUEUE_ID,
    )

    print(f"Workflow {workflow.id} started", file=sys.stderr)

    task = asyncio.create_task(
        display_progress(workflow, config.CLIENT_PROGRESS_UPDATE_INTERVAL)
    )

    try:
        result = await workflow.result()
    finally:
        # Stop polling the task and wait until it has actually stopped
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    # Print the counters one more time in case the last update is stale
    await print_progress(workflow)

    return result.strings


def reason(error: BaseException) -> str:
    while error.__cause__ is not None:
        error = error.__cause__
    return str(error)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        input_strings = sys.argv[1:]
        try:
            output_strings = asyncio.run(flip_strings(input_strings))
        except WorkflowFailureError as error:
            print(f"Flip failed: {reason(error)}", file=sys.stderr)
            sys.exit(1)
        else:
            print(" ".join(output_strings))
    else:
        print("Usage: python -m exercise.client <string> [<string> ...]", file=sys.stderr)
        sys.exit(1)
