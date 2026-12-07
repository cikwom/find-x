"""Shared API rate limiter.

Local development defaults to in-process memory. Docker Compose supplies a
Redis URL so limits are shared across API workers and container replicas.
Production deployments should use a private, authenticated Redis service or
equivalent trusted API gateway controls.
"""

import os

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://"),
    headers_enabled=True,
)
