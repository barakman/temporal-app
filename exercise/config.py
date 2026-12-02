# Used by the worker in order to send requests to the flip server.
FLIP_SERVER_URL = "http://127.0.0.1:8000/flip"

# Used by the client in order to start the workflow, follow its progress and get its result.
# Used by the worker in order to receive workflow and activity tasks and send back their results.
TEMPORAL_SERVER_ADDRESS = "localhost:7233"

# Used by the client in order to tell the temporal server where to enqueue the workflow's tasks.
# Used by the worker in order to receive the workflow's tasks enqueued by the temporal server.
TASK_QUEUE_ID = "flip_task_queue"

# Maximum number of seconds that a request/response call to the flip server may take before timeout.
FLIP_SERVER_CALL_TIMEOUT = 10

# Maximum number of seconds expected for the worker to either process the response received from the
# flip server and send the outcome to the temporal server, or report an error to the temporal server.
PROCESSING_MAX_EXPECTED = 2

# Retry policy upon calling the flip server:
RETRY_POLICY_MAXIMUM_ATTEMPTS = 0  # The maximum number of attempts (0 means no limit)
RETRY_POLICY_INITIAL_INTERVAL = 1  # The initial number of seconds to wait before retrying
RETRY_POLICY_MAXIMUM_INTERVAL = 2  # The maximum number of seconds to wait before retrying
RETRY_POLICY_BACKOFF_COEFFICIENT = 1.2  # The factor by which to multiply the waiting period

# Maximum number of activities that one worker can run at the same time, hence the
# maximum number of requests that one worker can send to the flip server simultaneously.
# Any activities beyond this limit will be pending in the temporal server's task queue,
# though none of them will be subjected to a timeout before being picked by the worker.
# A lower value puts the bottleneck on the worker, while the flip server may remain idle.
# A higher value puts the bottleneck on the flip server, while the worker may remain idle.
WORKER_MAX_CONCURRENT_ACTIVITIES = 100

# Number of seconds between progress updates
CLIENT_PROGRESS_UPDATE_INTERVAL = 1.0
