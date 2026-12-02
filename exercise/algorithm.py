from asyncio import gather
from dataclasses import dataclass
from string import ascii_lowercase
from collections.abc import Awaitable, Callable


# Flip server quirks (non-configurable aspects):
BATCH_SIZE = 10  # The server accepts up to 10 strings per request
VALID_CHARS = set(ascii_lowercase)  # The server accepts only lowercase strings
FAILED_STRING = "-"  # The server returns this for a string that it has failed to flip


@dataclass
class Item:
    index: int
    string: str


@dataclass
class Step:
    done: list[Item]
    todo: list[Item]


SendRequest = Callable[[list[str]], Awaitable[list[str]]]
OnResponse = Callable[[int], None]


def get_invalid_strings(strings: list[str]) -> list[str]:
    return [string for string in strings if not set(string).issubset(VALID_CHARS)]


async def get_flipped_strings(
    strings: list[str],
    send_request: SendRequest,
    on_response: OnResponse
) -> list[str]:
    # See description in `README.md`
    step = Step(
        done=[],
        todo=[Item(index, string) for index, string in enumerate(strings)],
    )
    while step.todo:
        batches = [step.todo[n : n + BATCH_SIZE] for n in range(0, len(step.todo), BATCH_SIZE)]
        handles = [_handle_batch(batch, send_request, on_response) for batch in batches]
        results = await gather(*handles)
        step.done += [item for result in results for item in result.done]
        step.todo = [item for result in results for item in result.todo]
    step.done.sort(key=lambda item: item.index)
    return [item.string for item in step.done]


async def _handle_batch(
    items: list[Item],
    send_request: SendRequest,
    on_response: OnResponse
) -> Step:
    # Send a request to flip every string in the batch
    strings = await send_request([item.string for item in items])
    # Split the response into flipped vs non-flipped strings
    result = Step(done=[], todo=[])
    for item, string in zip(items, strings):
        if string == FAILED_STRING:
            result.todo.append(item)
        else:
            result.done.append(Item(item.index, string))
    # Report the number of strings flipped in this batch
    on_response(len(result.done))
    return result
