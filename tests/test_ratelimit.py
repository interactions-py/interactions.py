import asyncio
import json
import time
from typing import Any
from unittest.mock import MagicMock

import pytest
from multidict import CIMultiDict, CIMultiDictProxy

from interactions.api.http.http_client import BucketLock, HTTPClient
from interactions.api.http.route import Route

__all__ = ()


def make_header(limit: int = 5) -> CIMultiDictProxy:
    return CIMultiDictProxy(
        CIMultiDict(
            {
                "x-ratelimit-bucket": "bucket",
                "x-ratelimit-limit": str(limit),
                "x-ratelimit-remaining": str(limit - 1),
                "x-ratelimit-reset-after": "1.0",
            }
        )
    )


@pytest.mark.asyncio
async def test_bucket_lock_does_not_strand_queued_requests() -> None:
    """A request queued on a full bucket must run once a slot is released, even though responses were ingested."""
    limit = 5
    lock = BucketLock(make_header(limit))

    async def request(index: int) -> None:
        # same shape as HTTPClient.request: hold the bucket, make the call, ingest the response headers
        async with lock:
            await asyncio.sleep(0.01 + index * 0.005)
            lock.ingest_ratelimit_header(make_header(limit))

    tasks = [asyncio.create_task(request(i)) for i in range(limit * 3)]
    _, pending = await asyncio.wait(tasks, timeout=5)

    for task in pending:
        task.cancel()
    assert not pending, f"{len(pending)} of {len(tasks)} requests never acquired the bucket"


@pytest.mark.asyncio
async def test_bucket_lock_resizes_when_limit_changes() -> None:
    lock = BucketLock(make_header(5))

    lock.ingest_ratelimit_header(make_header(3))

    assert lock.limit == 3
    assert lock._semaphore is not None
    assert lock._semaphore._value == 3


@pytest.mark.asyncio
async def test_bucket_lock_for_duration_extends_when_already_locked() -> None:
    """Locking an already-locked bucket must extend the unlock deadline instead of raising RuntimeError."""
    lock = BucketLock(make_header(5))

    start = time.monotonic()
    await lock.lock_for_duration(0.05, block=False)
    assert lock.locked

    await lock.lock_for_duration(0.15, block=True)
    elapsed = time.monotonic() - start

    assert elapsed >= 0.13
    assert not lock.locked


@pytest.mark.asyncio
async def test_bucket_lock_for_duration_concurrent_waiters_and_acquire() -> None:
    """Concurrent blocking lock_for_duration calls and queued acquire() calls must wait for the full lock window."""
    lock = BucketLock(make_header(5))
    acquired_at: float | None = None

    async def waiter() -> None:
        nonlocal acquired_at
        await asyncio.sleep(0.01)
        async with lock:
            acquired_at = time.monotonic()

    start = time.monotonic()
    t1 = asyncio.create_task(lock.lock_for_duration(0.05, block=True))
    t2 = asyncio.create_task(lock.lock_for_duration(0.12, block=True))
    t3 = asyncio.create_task(waiter())

    await asyncio.gather(t1, t2, t3)

    assert acquired_at is not None
    assert acquired_at - start >= 0.10
    assert not lock.locked


@pytest.mark.asyncio
async def test_bucket_lock_for_duration_cancelling_waiter_still_unlocks() -> None:
    """Cancelling a blocked caller must not prevent the bucket from unlocking once its duration expires."""
    lock = BucketLock(make_header(5))

    task = asyncio.create_task(lock.lock_for_duration(0.08, block=True))
    await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.sleep(0.09)
    assert not lock.locked


@pytest.mark.asyncio
async def test_http_client_concurrent_429_does_not_raise_bucket_already_locked() -> None:
    """Concurrent in-flight requests hitting 429 on the same bucket must retry cleanly without RuntimeError."""
    client = HTTPClient()
    route = Route("GET", "/users/{user_id}", user_id=123)

    # Pre-seed the bucket with limit=5 so multiple requests run concurrently (like autocomplete fetch_user calls)
    bucket = BucketLock()
    client.ingest_ratelimit(route, make_header(5), bucket)

    in_flight_barrier = asyncio.Event()
    entered = 0

    class FakeResponse:
        def __init__(self, status: int, body: dict, headers: CIMultiDictProxy) -> None:
            self.status = status
            self._body = body
            self.headers = headers
            self.content_type = "application/json"

        async def text(self, encoding: str = "utf-8") -> str:
            return json.dumps(self._body)

        async def __aenter__(self) -> "FakeResponse":
            return self

        async def __aexit__(self, *args) -> None:
            return None

    def fake_request(method: str, url: str, **kwargs) -> Any:
        nonlocal entered
        entered += 1
        call_num = entered

        class _Ctx:
            async def __aenter__(self) -> FakeResponse:
                if call_num <= 2:
                    # Wait until both concurrent requests are in flight before responding with 429
                    if call_num == 2:
                        in_flight_barrier.set()
                    else:
                        await asyncio.wait_for(in_flight_barrier.wait(), timeout=2)
                    headers = CIMultiDictProxy(
                        CIMultiDict(
                            {
                                "content-type": "application/json",
                                "x-ratelimit-bucket": "bucket",
                                "x-ratelimit-limit": "5",
                                "x-ratelimit-remaining": "0",
                                "x-ratelimit-reset-after": "0.05",
                            }
                        )
                    )
                    return FakeResponse(429, {"message": "You are being rate limited.", "retry_after": 0.05}, headers)
                headers = CIMultiDictProxy(
                    CIMultiDict(
                        {
                            "content-type": "application/json",
                            "x-ratelimit-bucket": "bucket",
                            "x-ratelimit-limit": "5",
                            "x-ratelimit-remaining": "4",
                            "x-ratelimit-reset-after": "1.0",
                        }
                    )
                )
                return FakeResponse(200, {"id": "123", "call": call_num}, headers)

            async def __aexit__(self, *args) -> None:
                return None

        return _Ctx()

    fake_session = MagicMock()
    fake_session.closed = False
    fake_session.request = fake_request
    client._HTTPClient__session = fake_session

    r1, r2 = await asyncio.gather(client.request(route), client.request(route))
    assert r1["id"] == "123"
    assert r2["id"] == "123"
