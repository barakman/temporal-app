from datetime import timedelta
from dataclasses import dataclass
from exercise import config, algorithm
from exercise.tmprl import activities

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError


START_TO_CLOSE_TIMEOUT = timedelta(
    seconds=config.FLIP_SERVER_CALL_TIMEOUT + config.PROCESSING_MAX_EXPECTED
)


RETRY_POLICY = RetryPolicy(
    maximum_attempts=config.RETRY_POLICY_MAXIMUM_ATTEMPTS,
    initial_interval=timedelta(seconds=config.RETRY_POLICY_INITIAL_INTERVAL),
    maximum_interval=timedelta(seconds=config.RETRY_POLICY_MAXIMUM_INTERVAL),
    backoff_coefficient=config.RETRY_POLICY_BACKOFF_COEFFICIENT,
)


@dataclass
class Params:
    strings: list[str]


@dataclass
class Result:
    strings: list[str]


@dataclass
class Progress:
    strings_flipped: int
    http_ok_received: int


@workflow.defn(name="Flip", sandboxed=False)
class Flip:
    def __init__(self) -> None:
        self._num_of_strings_flipped = 0
        self._num_of_http_ok_received = 0

    @workflow.query
    def num_of_strings_flipped(self) -> int:
        return self._num_of_strings_flipped

    @workflow.query
    def num_of_http_ok_received(self) -> int:
        return self._num_of_http_ok_received

    @workflow.query
    def progress(self) -> Progress:
        return Progress(
            strings_flipped=self._num_of_strings_flipped,
            http_ok_received=self._num_of_http_ok_received,
        )

    @workflow.run
    async def run(self, params: Params) -> Result:
        invalid_strings = algorithm.get_invalid_strings(params.strings)
        if invalid_strings:
            raise ApplicationError(
                message=f"Invalid input: {invalid_strings}",
                type="InvalidInput",
                non_retryable=True,
            )
        flipped_strings = await algorithm.get_flipped_strings(
            strings=params.strings,
            send_request=self._send_request,
            on_response=self._on_response,
        )
        return Result(strings=flipped_strings)

    async def _send_request(self, strings: list[str]) -> list[str]:
        return await workflow.execute_activity(
            activity=activities.flip,
            arg=strings,
            start_to_close_timeout=START_TO_CLOSE_TIMEOUT,
            retry_policy=RETRY_POLICY,
        )

    def _on_response(self, num_of_strings_flipped: int) -> None:
        self._num_of_strings_flipped += num_of_strings_flipped
        self._num_of_http_ok_received += 1
