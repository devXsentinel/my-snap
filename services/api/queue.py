"""Asynchronous search job queue abstraction (Amazon SQS + Local queue with DLQ)."""

from __future__ import annotations

import json
import queue
import threading
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Optional

import boto3


@dataclass(slots=True)
class SearchQueueMessage:
    job_id: str
    session_id: str
    event_id: str
    selfie_object_key: str
    similarity_threshold: float
    selected_face_index: Optional[int] = None
    attempt: int = 1


class SearchQueue(ABC):
    """Queue interface decoupled from SQS vs local dev execution."""

    @abstractmethod
    def enqueue(self, msg: SearchQueueMessage) -> None: ...

    @abstractmethod
    def receive(self, timeout_seconds: int = 1) -> Optional[tuple[SearchQueueMessage, str]]: ...

    @abstractmethod
    def ack(self, receipt_handle: str) -> None: ...

    @abstractmethod
    def fail_or_retry(self, msg: SearchQueueMessage, receipt_handle: str, max_attempts: int = 3) -> bool: ...

    @abstractmethod
    def stats(self) -> dict[str, int]: ...


class LocalSearchQueue(SearchQueue):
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


class SQSSearchQueue(SearchQueue):
    """Amazon SQS queue producer/consumer (DLQ handled via SQS redrive policy)."""

    def __init__(self, *, queue_url: str, region_name: str) -> None:
        self.queue_url = queue_url
        self._sqs = boto3.client("sqs", region_name=region_name)

    def enqueue(self, msg: SearchQueueMessage) -> None:
        self._sqs.send_message(
            QueueUrl=self.queue_url,
            MessageBody=json.dumps(asdict(msg)),
        )

    def receive(self, timeout_seconds: int = 5) -> Optional[tuple[SearchQueueMessage, str]]:
        resp = self._sqs.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=min(20, max(0, timeout_seconds)),
            AttributeNames=["ApproximateReceiveCount"],
        )
        msgs = resp.get("Messages", [])
        if not msgs:
            return None
        raw = msgs[0]
        body = json.loads(raw["Body"])
        attempt = int(raw.get("Attributes", {}).get("ApproximateReceiveCount", 1))
        body["attempt"] = attempt
        return SearchQueueMessage(**body), raw["ReceiptHandle"]

    def ack(self, receipt_handle: str) -> None:
        self._sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)

    def fail_or_retry(
        self, msg: SearchQueueMessage, receipt_handle: str, max_attempts: int = 3
    ) -> bool:
        backoff = min(60, 2 ** msg.attempt)
        self._sqs.change_message_visibility(
            QueueUrl=self.queue_url,
            ReceiptHandle=receipt_handle,
            VisibilityTimeout=backoff,
        )
        return msg.attempt < max_attempts

    def stats(self) -> dict[str, int]:
        resp = self._sqs.get_queue_attributes(
            QueueUrl=self.queue_url,
            AttributeNames=[
                "ApproximateNumberOfMessages",
                "ApproximateNumberOfMessagesNotVisible",
            ],
        )
        attrs = resp.get("Attributes", {})
        return {
            "queued": int(attrs.get("ApproximateNumberOfMessages", 0)),
            "in_flight": int(attrs.get("ApproximateNumberOfMessagesNotVisible", 0)),
            "dlq": 0,
        }
