from exercise import config
from asyncio import timeout
from httpx import AsyncClient

from temporalio import activity
from temporalio.exceptions import ApplicationError


@activity.defn
async def flip(strings: list[str]) -> list[str]:
    # Send a request to the flip server and wait for the response
    async with timeout(config.FLIP_SERVER_CALL_TIMEOUT):  # one limit for the entire call
        async with AsyncClient(timeout=None) as client:   # no per-phase limits from httpx
            response = await client.post(config.FLIP_SERVER_URL, json=strings)

    # Hand the outcome back to the temporal server
    match response.status_code:
        case 200:
            # Will be relayed from the temporal server to the workflow
            return response.json()
        case 500:
            # Will be retried by the temporal server
            raise ApplicationError(
                message=f"Flip server temporary error: {response.text}",
                type="FlipServerTemporaryError",
                non_retryable=False,
            )
        case _:
            # Will not be retried by the temporal server
            raise ApplicationError(
                message=f"Flip server fatal error ({response.status_code}): {response.text}",
                type="FlipServerFatalError",
                non_retryable=True,
            )
