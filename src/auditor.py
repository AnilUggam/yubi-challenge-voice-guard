import asyncio
import hashlib
from typing import List, Optional, Tuple
from src.models import AuditVerdict, UtteranceEvent
from src.policy_engine import DeterministicPolicyEngine


class ShardedAsyncAuditor:
    """Bounded asynchronous shard dispatcher.

    Events for the same call_id always enter the same FIFO queue, preserving
    their arrival order. Workers cooperatively share the event loop; policy
    evaluation itself is synchronous Python code (not CPU-parallel execution).
    """

    def __init__(self, num_shards: int = 8, queue_maxsize: int = 1024) -> None:
        if num_shards < 1:
            raise ValueError("num_shards must be at least 1")
        if queue_maxsize < 1:
            raise ValueError("queue_maxsize must be at least 1")
        self.num_shards = num_shards
        self.queue_maxsize = queue_maxsize
        self.engines = [DeterministicPolicyEngine() for _ in range(num_shards)]

    def _shard_for(self, call_id: str) -> int:
        digest = hashlib.blake2b(call_id.encode("utf-8"), digest_size=4).digest()
        return int.from_bytes(digest, "big") % self.num_shards

    async def process_batch(self, events: List[UtteranceEvent]) -> List[AuditVerdict]:
        if not events:
            return []

        queues: List[asyncio.Queue] = [
            asyncio.Queue(maxsize=self.queue_maxsize) for _ in range(self.num_shards)
        ]
        results: List[Optional[AuditVerdict]] = [None] * len(events)
        stop = object()

        async def _worker(shard_id: int) -> None:
            queue = queues[shard_id]
            engine = self.engines[shard_id]
            while True:
                item = await queue.get()
                try:
                    if item is stop:
                        return
                    idx, event = item  # type: ignore[misc]
                    results[idx] = engine.evaluate(event)
                finally:
                    queue.task_done()
                # Yield so other shard workers can make progress even when
                # their queues are already populated.
                await asyncio.sleep(0)

        workers = [asyncio.create_task(_worker(i)) for i in range(self.num_shards)]
        try:
            for idx, event in enumerate(events):
                await queues[self._shard_for(event.call_id)].put((idx, event))
            for queue in queues:
                await queue.put(stop)
            await asyncio.gather(*workers)
        except BaseException:
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            raise

        # Every input slot is populated unless a worker failed (which raises).
        return [result for result in results if result is not None]
