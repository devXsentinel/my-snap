"""Thread-safe in-process search job queue with retry and dead-letter tracking."""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass
from typing import Optional


@dataclass(slots=True)
class SearchQueueMessage:
    job_id: str
    session_id: str
    event_id: str
    selfie_object_key: str
    similarity_threshold: float
    selected_face_index: Optional[int] = None
    attempt: int = 1


class LocalSearchQueue:
    """Thread-safe in-process queue with retry and dead-letter list."""

    def __init__(self) -> None:
        self._q: queue.Queue[SearchQueueMessage] = queue.Queue()
        self._dlq: list[SearchQueueMessage] = []
        self._in_flight: dict[str, SearchQueueMessage] = {}
        self._lock = threading.Lock()
        self._seq = 0

    def enqueue(self, msg: SearchQueueMessage) -> None:
        self._q.put(msg)

    def receive(self, timeout_seconds: int = 1) -> Optional[tuple[SearchQueueMessage, str]]:
        try:
            msg = self._q.get(timeout=timeout_seconds)
        except queue.Empty:
            return None
        with self._lock:
            self._seq += 1
            handle = f"local_{self._seq}"
            self._in_flight[handle] = msg
        return msg, handle

    def ack(self, receipt_handle: str) -> None:
        with self._lock:
            self._in_flight.pop(receipt_handle, None)

    def fail_or_retry(
        self, msg: SearchQueueMessage, receipt_handle: str, max_attempts: int = 3
    ) -> bool:
        with self._lock:
            self._in_flight.pop(receipt_handle, None)
        if msg.attempt < max_attempts:
            msg.attempt += 1
            self._q.put(msg)
            return True
        with self._lock:
            self._dlq.append(msg)
        return False

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "queued": self._q.qsize(),
                "in_flight": len(self._in_flight),
                "dlq": len(self._dlq),
            }
