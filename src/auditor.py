import asyncio
import hashlib
from typing import List
from src.models import AuditVerdict, UtteranceEvent
from src.policy_engine import DeterministicPolicyEngine


class ShardedAsyncAuditor:
    """
    Distributes 100k+ daily call streams across N deterministic shards using consistent
    hashing on call_id so per-call state remains lock-free and strictly ordered.
    """

    def __init__(self, num_shards: int = 8) -> None:
        self.num_shards = num_shards
        self.engines = [DeterministicPolicyEngine() for _ in range(num_shards)]

    def _shard_for(self, call_id: str) -> int:
        digest = hashlib.blake2b(call_id.encode("utf-8"), digest_size=4).digest()
        return int.from_bytes(digest, "big") % self.num_shards

    async def process_batch(self, events: List[UtteranceEvent]) -> List[AuditVerdict]:
        queues: List[asyncio.Queue] = [asyncio.Queue() for _ in range(self.num_shards)]
        results: List[AuditVerdict] = [None] * len(events)  # type: ignore

        for idx, event in enumerate(events):
            shard = self._shard_for(event.call_id)
            await queues[shard].put((idx, event))

        async def _worker(shard_id: int) -> None:
            engine = self.engines[shard_id]
            q = queues[shard_id]
            while not q.empty():
                idx, ev = q.get_nowait()
                results[idx] = engine.evaluate(ev)
                q.task_done()

        await asyncio.gather(*(_worker(s) for s in range(self.num_shards)))
        return results
