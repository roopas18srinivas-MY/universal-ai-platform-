"""Bounded in-process rate limiting for failed login attempts."""

import hashlib
import math
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable


class LoginAttemptLimiter:
    def __init__(
        self,
        account_limit: int = 5,
        ip_limit: int = 30,
        window_seconds: int = 900,
        max_keys: int = 10000,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.account_limit = account_limit
        self.ip_limit = ip_limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._attempts: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _keys(
        ip_address: str | None,
        user_id: int | None,
        identifier: str,
    ) -> tuple[str, str]:
        ip_key = "ip:" + (ip_address or "unknown")
        if user_id is not None:
            identity_key = "user:" + str(user_id)
        else:
            digest = hashlib.sha256(identifier.strip().casefold().encode("utf-8")).hexdigest()
            identity_key = "identifier:" + digest
        return ip_key, identity_key

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._attempts.get(key)
        if attempts is None:
            return deque()

        cutoff = now - self.window_seconds
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if not attempts:
            del self._attempts[key]
            return deque()
        self._attempts.move_to_end(key)
        return attempts

    def retry_after(
        self,
        ip_address: str | None,
        user_id: int | None,
        identifier: str,
    ) -> int:
        keys = self._keys(ip_address, user_id, identifier)
        now = self._clock()
        retry_delays = []
        with self._lock:
            for key, limit in zip(keys, (self.ip_limit, self.account_limit)):
                attempts = self._prune(key, now)
                if len(attempts) >= limit:
                    retry_delays.append(
                        max(1, math.ceil(attempts[0] + self.window_seconds - now))
                    )
        return max(retry_delays, default=0)

    def record_failure(
        self,
        ip_address: str | None,
        user_id: int | None,
        identifier: str,
    ) -> None:
        keys = self._keys(ip_address, user_id, identifier)
        now = self._clock()
        with self._lock:
            for key in keys:
                attempts = self._prune(key, now)
                if key not in self._attempts:
                    attempts = deque()
                    self._attempts[key] = attempts
                attempts.append(now)
                self._attempts.move_to_end(key)
            while len(self._attempts) > self.max_keys:
                self._attempts.popitem(last=False)

    def clear_account(self, user_id: int) -> None:
        with self._lock:
            self._attempts.pop("user:" + str(user_id), None)


login_attempt_limiter = LoginAttemptLimiter()
