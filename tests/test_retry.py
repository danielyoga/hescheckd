import asyncio, httpx
from hescheckd.retry import get_with_retry


def run(coro):
    return asyncio.run(coro)


async def nosleep(_):
    return None


def make(statuses):
    calls = []
    def handler(req):
        calls.append(1)
        s = statuses[min(len(calls) - 1, len(statuses) - 1)]
        if s == "boom":
            raise httpx.ConnectError("boom")
        return httpx.Response(s, text="x")
    return httpx.MockTransport(handler), calls


def test_retries_429_then_succeeds():
    t, calls = make([429, 503, 200])
    r = run(get_with_retry("https://x/", transport=t, sleep=nosleep))
    assert r.status_code == 200 and len(calls) == 3


def test_does_not_retry_a_block():
    t, calls = make([403, 200])
    r = run(get_with_retry("https://x/", transport=t, sleep=nosleep))
    assert r.status_code == 403 and len(calls) == 1


def test_gives_up_and_returns_last_response():
    t, calls = make([429])
    r = run(get_with_retry("https://x/", transport=t, sleep=nosleep, attempts=3))
    assert r.status_code == 429 and len(calls) == 3


def test_network_error_raises_after_attempts():
    t, calls = make(["boom"])
    try:
        run(get_with_retry("https://x/", transport=t, sleep=nosleep, attempts=2))
        assert False
    except httpx.ConnectError:
        assert len(calls) == 2
