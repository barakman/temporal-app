from dataclasses import dataclass


WORKFLOW_NAME = "Flip"
PROGRESS_QUERY_NAME = "progress"
NUM_OF_STRINGS_FLIPPED_QUERY_NAME = "num_of_strings_flipped"
NUM_OF_HTTP_OK_RECEIVED_QUERY_NAME = "num_of_http_ok_received"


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
