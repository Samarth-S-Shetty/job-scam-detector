"""Limits on how many checks each visitor, and the whole site, can run per day.

Counts live in memory, so they reset when the server restarts and are not shared
between server processes.
"""

import ipaddress
import os
import time
from collections import deque
from collections.abc import Callable
from threading import Lock

from fastapi import Request

from . import config
from .errors import RateLimitedError

DAY = 24 * 60 * 60


class RateLimiter:
    """Counts checks over the past 24 hours."""

    def __init__(self, per_visitor: int, per_site: int, clock: Callable[[], float] = time.time):
        self.per_visitor = per_visitor
        self.per_site = per_site
        self._clock = clock
        self._lock = Lock()
        # Oldest first. Never longer than per_site, so memory stays bounded.
        self._checks: deque[tuple[float, str]] = deque()

    def take(self, visitor: str) -> None:
        """Count one check, or raise RateLimitedError. Refused checks don't count."""
        with self._lock:
            now = self._clock()
            while self._checks and self._checks[0][0] <= now - DAY:
                self._checks.popleft()

            mine = [when for when, who in self._checks if who == visitor]
            if len(mine) >= self.per_visitor:
                wait = mine[0] + DAY - now
                raise RateLimitedError(
                    f"You've used all your checks for today. Try again in {_describe(wait)}.",
                    retry_after=wait,
                )
            if len(self._checks) >= self.per_site:
                wait = self._checks[0][0] + DAY - now
                raise RateLimitedError(
                    f"ScamCheck has reached its limit for today. Try again in {_describe(wait)}.",
                    retry_after=wait,
                )
            self._checks.append((now, visitor))


def _describe(seconds: float) -> str:
    minutes = max(1, -(-int(seconds) // 60))
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes > 1 else ''}"
    hours = -(-minutes // 60)
    return f"{hours} hour{'s' if hours > 1 else ''}"


def visitor_id(request: Request) -> str:
    """The visitor's IP address, or their network for IPv6."""
    address = request.client.host if request.client else "unknown"
    # Render puts Cloudflare in front, which sets this header itself. Elsewhere a
    # visitor could send any value, so ignore it. Render always sets RENDER.
    if os.getenv("RENDER"):
        address = request.headers.get("cf-connecting-ip", address)
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6:
        # One home connection gets a whole /64, so count it as one visitor.
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return address


LIMITER = RateLimiter(config.CHECKS_PER_VISITOR, config.CHECKS_PER_SITE)


def limit(request: Request) -> None:
    LIMITER.take(visitor_id(request))
