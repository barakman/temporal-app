# Solution

This file describes the solution to the assignment given in [ASSIGNMENT.md](ASSIGNMENT.md).

## Architecture

```
       ┌─────────────────────┐
       │   Temporal Client   │
       └──────────┬──────────┘
  start workflow, │ ▲ return progress,
  query progress  ▼ │ return final result
 ┌──────────────────┴──────────────────────────────────────────────────────┐
 │                Temporal Server (every step is recorded)                 │
 │  ┌───────────────────────────────────────────────────────────────────┐  │
 │  │                      +----------------+                           │  │
 │  │                      | internal queue |                           │  │
 │  │                      +----------------+                           │  │
 │  │     workflow tasks                         activity tasks         │  │
 │  └─────────────┬──────────────────────────────────────┬──────────────┘  │
 │                │                                      │                 │
 └────────────────┼──────────────────────────────────────┼─────────────────┘
   (1) deliver a  │ ▲ (2) request activity,  (3) deliver │ ▲ (4) complete
   workflow task, │ │ complete workflow,     an activity │ │ activity and
   relay a query  ▼ │ answer the query       task        ▼ │ return result
 ┌──────────────────┼──────────────────────────────────────┼───────────────┐
 │ Worker           │                                      │               │
 │          ┌───────┴─────────────┐       ┌────────────────┴────┐          │
 │          │ Workflow:           │       │ Activity:           │          │
 │          │ handle user input,  │       │ send a request to   │          │
 │          │ update counters,    │       │ the flip server and │          │
 │          │ answer queries      │       │ return its response │          │
 │          └─────────────────────┘       └─────────────────────┘          │
 │                                                                         │
 └───────────────────────────────────────────────────────┬─────────────────┘
                                                 send a  │ ▲ return the
                                                 request ▼ │ response
                                               ┌───────────┴───────────┐
                                               │      Flip Server      │
                                               └───────────────────────┘
```

Components:

- **Temporal Client** starts one workflow per run.
  While waiting for the result, it prints the progress.
  When the workflow finishes, it prints the final result.
- **Temporal Server** records every step in the workflow's history
  and maintains a single queue with workflow tasks and activity tasks.
- **Worker** polls the task queue for both kinds of tasks and runs them.
- **Workflow** requests an activity task from the temporal server,
  and resumes when the result comes back in a later workflow task.
  Must be deterministic in order to be replayed from history after a crash.
- **Activity** sends a request to the flip server and returns the response.
  The temporal server records the outcomes, allowing for them to be used after a
  crash instead of resending requests and potentially receiving different responses.

The numbered steps in the diagram trace the path that each batch of input strings takes:

1. **Deliver a workflow task:** the temporal server hands a workflow task to the worker,
   which runs that task until the workflow needs to get the input strings flipped.
2. **Request the activity:** the workflow asks the temporal server to schedule an activity.
3. **Deliver an activity task:** the temporal server hands an activity task to the worker;
   the worker runs that task, which in turn sends the input strings to the flip server.
4. **Return the result:** the worker returns the output strings to the temporal server.

These steps repeat until all the input strings are flipped.
The workflow then completes, and the temporal server returns the final result to the client.

A progress query takes a shorter path: the server passes it to the worker (step 1), and the
workflow's answer goes back the same way (step 2), without being recorded in the history.

Summary:

The workflow must be deterministic in order for a worker to be able to rebuild it after a crash.
The worker can rebuild it by replaying its code against its history, recorded in the temporal server.
The activities interact with the outside world, and their results are also recorded in that history.
Thus, replaying the workflow does not require repeating the same interaction with the outside world.

## Algorithm

1. Split the input strings into two lists - 'done' and 'todo'.
2. Send all the strings in the 'todo' list to the flip server.
3. Move the flipped strings from the 'todo' list to the 'done' list.
4. Repeat the process until there are no more strings in the 'todo' list.
5. Rearrange the strings in the 'done' list back into the original order.

## Error Handling

- **Invalid input:** raised by the workflow; not retried.
- **HTTP 200 with failed string-flips:** handled and retried by the workflow.
- **HTTP 500:** returned by the flip server; raised by the activity; retried by the temporal server.
- **Any other HTTP status:** returned by the flip server; raised by the activity; not retried.
- **Flip server timeout errors:** raised by the activity; retried by the temporal server.
- **Flip server connection errors:** raised by the activity; retried by the temporal server.

## Progress Update

Progress updates include the number of strings flipped and the number of HTTP OK responses received.
Both counters are kept by the workflow, so they indicate only what the workflow has acknowledged.
If a response never reaches the temporal server (for example, because the worker has crashed after
receiving it, or because the activity has timed out), then the temporal server will schedule the
corresponding activity again.
Under such a scenario, the flip server has done more work than the counters indicate, i.e.,
it has flipped more strings and sent more HTTP-OK responses than indicated by the counters.

Reading the counters via two separate queries can reflect an inconsistent state.
If the worker receives a response after the first query and before the second query,
then the first query will reflect the state before that response was received
and the second query will reflect the state after that response was received.
Reading both counters in a single query allows reflecting the state correctly,
and the workflow therefore provides a third query, `progress`, which the client uses.

The counters are updated upon each response from the flip server, but since several requests
are sent concurrently on each iteration of the algorithm, and the flip server takes the same
time to process each request, the corresponding responses are typically received at the same
time, and the progress update typically appears "in steps".

## Configuration

All system configuration parameters are defined in [exercise/config.py](exercise/config.py).
They could be made configurable at runtime, either through optional command-line arguments
passed to the client, or using environment variables (or a combination of both).
I have kept them as constants in the code, under the assumption that system
configurability is not within the primary focus of this assignment.

## Prerequisites

- [Temporal CLI](https://docs.temporal.io/cli)
- [Poetry](https://python-poetry.org/)

## Installation

From the root folder, install the project's Python dependencies:

```bash
poetry install
```

## Execution

From the root folder, run each command in its own terminal, in this order:

```bash
temporal server start-dev                        # temporal server
poetry run python exercise/server.py             # flip server
poetry run python -m exercise.worker             # worker
poetry run python -m exercise.client hello world # temporal client
```

The client prints the progress updates to stderr and the final result to stdout.

## Testing

From the root folder, run any of these commands:

```bash
poetry run pytest             # all tests except the system test; starts a temporal server
poetry run pytest -m system   # only the system test; ports 7233 and 8000 must be free
```

Coverage:

- **Algorithm:** a fake flip server drives the algorithm directly, with no temporal server.
- **Activity:** runs against a mocked HTTP server, one test per kind of response.
- **Workflow:** runs on a local temporal server, with a fake activity in place of the real one.
- **System:** starts the temporal server, the flip server and the worker, and then runs the real
  client until completion; finally, it verifies that the result consists of all flipped strings
  in the correct order, and that the reported progress never goes backwards.

## Known Limitations

- The flip server's output is assumed correct: neither structure nor contents are verified.
- The flip server is retried forever: on HTTP 500 responses, on HTTP 200 responses containing
  failed string-flips, on timeout errors and on connection errors (when the server is down).
- The workflow asks the temporal server to schedule all the activities that it needs at once,
  and with each activity sending one request to the flip server, it is left for each worker
  to limit the number of activities that can execute at the same time:
  - **Requests to the flip server:** each worker sends at most a configured number at a time.
    A lower value makes the worker the bottleneck, while the flip server may remain idle;
    a higher value makes the flip server the bottleneck, while the worker may remain idle.
    But with several workers, the flip server may receive that many requests **from each worker**.
  - **Tasks in the temporal server's queue:** reducing the maximum number of requests per worker
    leaves a larger number of activity tasks waiting in the temporal server's queue, because the
    timeout of an activity applies only from the moment that a worker picks it up for execution.
  - **Events recorded in the temporal server:** every request adds a few events to the workflow's
    history, thus a very large input might exceed the event-history limit in the temporal server.

## Deterministic Behavior

The workflow code is deterministic, as required for replaying it from history, but nothing enforces
this because the workflow runs with the temporal sandbox disabled, as given in the original template.

Enabling the sandbox requires configuring it to share the `httpx` module (used in the activity)
with the rest of the worker, since the sandbox otherwise re-imports it in isolation, which fails.

I have kept the template's setting, since the workflow code is small and contains no
non-deterministic calls (all I/O is done by the activity), so the sandbox would add
configuration to the worker and to the tests without changing any actual behavior.
