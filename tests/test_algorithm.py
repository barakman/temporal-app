import asyncio

import pytest

from exercise import algorithm


class FakeServer:
    """Stands in for the flip server: flips every string it receives, except that a string listed
    in `failures` comes back as "-" the given number of times before it is flipped."""

    def __init__(self, failures: dict[str, int] | None = None, delays: dict[str, float] | None = None):
        self.failures = dict(failures or {})
        self.delays = delays or {}
        self.requests: list[list[str]] = []
        self.responses: list[int] = []  # Number of strings flipped, per on_response call

    async def send_request(self, strings: list[str]) -> list[str]:
        self.requests.append(list(strings))
        # Let batches finish in a different order from the one they were sent in
        await asyncio.sleep(max((self.delays.get(string, 0) for string in strings), default=0))
        response = []
        for string in strings:
            if self.failures.get(string, 0) > 0:
                self.failures[string] -= 1
                response.append(algorithm.FAILED_STRING)
            else:
                response.append(string[::-1])
        return response

    def on_response(self, num_of_strings_flipped: int) -> None:
        self.responses.append(num_of_strings_flipped)

    async def flip(self, strings: list[str]) -> list[str]:
        return await algorithm.get_flipped_strings(strings, self.send_request, self.on_response)


def make_strings(count: int) -> list[str]:
    return [f"s{chr(ord('a') + n // 26)}{chr(ord('a') + n % 26)}" for n in range(count)]


async def test_empty_input_sends_nothing():
    server = FakeServer()
    assert await server.flip([]) == []
    assert server.requests == []
    assert server.responses == []


async def test_single_batch():
    server = FakeServer()
    assert await server.flip(["hello", "world"]) == ["olleh", "dlrow"]
    assert server.requests == [["hello", "world"]]
    assert server.responses == [2]


async def test_batches_never_exceed_batch_size():
    strings = make_strings(25)
    server = FakeServer()
    await server.flip(strings)
    assert [len(request) for request in server.requests] == [10, 10, 5]


async def test_failed_strings_are_sent_again_until_flipped():
    server = FakeServer(failures={"hello": 2})
    assert await server.flip(["hello", "world"]) == ["olleh", "dlrow"]
    assert server.requests == [["hello", "world"], ["hello"], ["hello"]]
    assert server.responses == [1, 0, 1]


async def test_output_keeps_input_order():
    # Failed strings move to later rounds and late batches finish last, so the 'done' list is
    # built out of order; the result must still follow the input order.
    strings = make_strings(35)
    failures = {strings[0]: 1, strings[12]: 3, strings[34]: 2}
    delays = {strings[0]: 0.03, strings[10]: 0.02}
    server = FakeServer(failures=failures, delays=delays)
    assert await server.flip(strings) == [string[::-1] for string in strings]


async def test_duplicate_strings_are_kept():
    server = FakeServer(failures={"abc": 1})
    assert await server.flip(["abc", "abc", "x"]) == ["cba", "cba", "x"]


async def test_on_response_counts():
    strings = make_strings(23)
    server = FakeServer(failures={strings[0]: 1, strings[1]: 2, strings[22]: 1})
    await server.flip(strings)
    assert len(server.responses) == len(server.requests)
    assert sum(server.responses) == len(strings)


@pytest.mark.parametrize(
    "strings, invalid",
    [
        ([], []),
        (["hello", "world", ""], []),
        (["Hello", "world"], ["Hello"]),
        (["abc1", "a b", "a-b", "ok"], ["abc1", "a b", "a-b"]),
        (["héllo"], ["héllo"]),
    ],
)
def test_get_invalid_strings(strings, invalid):
    assert algorithm.get_invalid_strings(strings) == invalid
