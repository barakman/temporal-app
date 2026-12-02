from exercise import config, tmprl
from asyncio import Event, new_event_loop

from temporalio.client import Client
from temporalio.worker import Worker


async def run_worker(event: Event) -> None:
    client = await Client.connect(config.TEMPORAL_SERVER_ADDRESS)
    async with Worker(
        client=client,
        task_queue=config.TASK_QUEUE_ID,
        workflows=[tmprl.workflows.Flip],
        activities=[tmprl.activities.flip],
        max_concurrent_activities=config.WORKER_MAX_CONCURRENT_ACTIVITIES,
    ):
        print("Worker started, please use ctrl+c to exit")
        await event.wait()  # Wait until interrupted
        print("Shutting down, please wait for completion")


if __name__ == "__main__":
    event = Event()
    loop = new_event_loop()
    try:
        loop.run_until_complete(run_worker(event))
    except KeyboardInterrupt:
        event.set()
        loop.run_until_complete(loop.shutdown_asyncgens())
