"""Sliding-window rate limiting and trusted-proxy client IP extraction."""

from __future__ import annotations

import ipaddress
import math
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from time import monotonic

from starlette.requests import Request

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
DEFAULT_LOCAL_PROXIES = ("127.0.0.1/32", "::1/128")
DEFAULT_DOCKER_PROXIES = (
    "127.0.0.1/32",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
)


def parse_trusted_proxies(
    raw: str | Sequence[str] | None, *, behind_proxy: bool = False
) -> tuple[IPNetwork, ...]:
    """Parse CIDR networks allowed to supply X-Forwarded-For / X-Forwarded-Proto."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        defaults = DEFAULT_DOCKER_PROXIES if behind_proxy else DEFAULT_LOCAL_PROXIES
        return tuple(ipaddress.ip_network(item, strict=False) for item in defaults)
    entries = raw.split(",") if isinstance(raw, str) else list(raw)
    networks: list[IPNetwork] = []
    for item in entries:
        cleaned = item.strip()
        if not cleaned:
            continue
        networks.append(ipaddress.ip_network(cleaned, strict=False))
    return tuple(networks)


def is_trusted_proxy(host: str | None, trusted_proxies: Sequence[IPNetwork]) -> bool:
    if not host:
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(addr in network for network in trusted_proxies)


def extract_client_ip(request: Request, trusted_proxies: Sequence[IPNetwork]) -> str:
    """Resolve client IP from the rightmost untrusted hop behind trusted proxies."""
    direct_host = request.client.host if request.client is not None else ""
    if is_trusted_proxy(direct_host, trusted_proxies):
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = [part.strip() for part in forwarded.split(",") if part.strip()]
            if hops:
                for hop in reversed(hops):
                    if not is_trusted_proxy(hop, trusted_proxies):
                        return hop
                return hops[0]
    return direct_host or "unknown"


def is_https_request(
    request: Request,
    trusted_proxies: Sequence[IPNetwork],
    *,
    public_url: str = "",
) -> bool:
    """Determine whether cookies should be marked Secure."""
    if public_url.lower().startswith("https://"):
        return True
    if request.url.scheme == "https":
        return True
    direct_host = request.client.host if request.client is not None else ""
    if is_trusted_proxy(direct_host, trusted_proxies):
        proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
        return proto == "https"
    return False


class SlidingWindowRateLimiter:
    """Lightweight in-memory sliding-window rate limiter for auth endpoints."""

    def __init__(
        self,
        *,
        max_attempts: int,
        window_seconds: float,
        clock: Callable[[], float] = monotonic,
        max_keys: int = 4096,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._clock = clock
        self.max_keys = max(1, max_keys)
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds) without recording an attempt."""
        now = self._clock()
        bucket = self._buckets.get(key)
        if bucket is None:
            return True, 0
        self._trim(bucket, now)
        if not bucket:
            self._buckets.pop(key, None)
            return True, 0
        if len(bucket) < self.max_attempts:
            return True, 0
        retry_after = max(1, math.ceil((bucket[0] + self.window_seconds) - now))
        return False, retry_after

    def hit(self, key: str) -> tuple[bool, int]:
        """Record one attempt and return (allowed, retry_after_seconds)."""
        now = self._clock()
        bucket = self._buckets.get(key)
        if bucket is not None:
            self._trim(bucket, now)
            if not bucket:
                self._buckets.pop(key, None)
                bucket = None
        if bucket is None:
            if len(self._buckets) >= self.max_keys:
                self._evict(now)
            bucket = deque()
            self._buckets[key] = bucket
        if len(bucket) >= self.max_attempts:
            retry_after = max(1, math.ceil((bucket[0] + self.window_seconds) - now))
            return False, retry_after
        bucket.append(now)
        return True, 0

    def reset(self, key: str) -> None:
        self._buckets.pop(key, None)

    def _evict(self, now: float) -> None:
        expired_keys: list[str] = []
        for existing_key, existing_bucket in self._buckets.items():
            self._trim(existing_bucket, now)
            if not existing_bucket:
                expired_keys.append(existing_key)
        for existing_key in expired_keys:
            self._buckets.pop(existing_key, None)
        while len(self._buckets) >= self.max_keys:
            oldest_key = min(
                self._buckets,
                key=lambda k: self._buckets[k][-1] if self._buckets[k] else float("-inf"),
            )
            self._buckets.pop(oldest_key, None)

    def _trim(self, bucket: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
