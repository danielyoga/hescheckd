"""Polite retry for the plain-HTTP adapters.

Retries only transient failures (network errors, 429, 5xx) with exponential backoff
and a small jitter. It never retries a 403/401/captcha-like block: a block is a
signal to stop, not to hammer (docs/PRD.md section 9)."""
from __future__ import annotations
import asyncio, random
import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


async def get_with_retry(url: str, *, headers=None, timeout: float = 20, attempts: int = 3,
                         base_delay: float = 1.0, transport=None,
                         sleep=asyncio.sleep) -> httpx.Response:
    """Return the final response, or raise the last network error."""
    last_exc: Exception | None = None
    r: httpx.Response | None = None
    for n in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True,
                                         headers=headers, transport=transport) as c:
                r = await c.get(url)
            if r.status_code not in RETRY_STATUS:
                return r
            last_exc = None
        except httpx.HTTPError as e:
            last_exc, r = e, None
        if n < attempts - 1:
            await sleep(base_delay * (2 ** n) + random.uniform(0, 0.25))
    if r is not None:
        return r
    assert last_exc is not None
    raise last_exc
