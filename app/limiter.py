"""Shared API rate limiter.

SlowAPI's default in-memory storage is intentionally suitable only for a
single-process deployment. Production multi-worker or multi-instance deployments
must use a shared Redis-backed limiter or enforce equivalent limits at the
trusted API gateway.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, headers_enabled=True)
