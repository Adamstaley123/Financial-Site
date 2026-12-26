"""Polite HTTP: a rate limit, retries and an honest User-Agent."""
from __future__ import annotations

import gzip
import json
import os
import re
import time
import urllib.error
import urllib.request

GENERIC_AGENT = "finance-site data pipeline"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    pass


class Client:
    def __init__(self, user_agent: str = GENERIC_AGENT, per_second: float = 2.0, attempts: int = 4,
                 sleep=time.sleep, clock=time.monotonic, opener=urllib.request.urlopen):
        self._agent = user_agent
        self._interval = 1.0 / per_second
        self._attempts = attempts
        self._sleep, self._clock, self._open = sleep, clock, opener
        self._last = None

    def _wait(self) -> None:
        if self._last is not None:
            remaining = self._interval - (self._clock() - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._clock()

    def get(self, url: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
        request = urllib.request.Request(url, data=data, headers={
            "User-Agent": self._agent, "Accept-Encoding": "gzip", **(headers or {})})
        problem = "no attempts made"
        for attempt in range(self._attempts):
            self._wait()
            try:
                with self._open(request, timeout=60) as response:
                    body = response.read()
                    if response.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    return body
            except urllib.error.HTTPError as error:
                problem = f"HTTP {error.code}"
                if error.code not in RETRY_STATUS:
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError, EOFError) as error:
                problem = str(getattr(error, "reason", error))
            if attempt + 1 < self._attempts:
                self._sleep(2 ** (attempt + 1))
        raise FetchError(f"{url.split('?')[0]}: {problem}")

    def get_json(self, url: str, payload: dict | None = None):
        if payload is None:
            return json.loads(self.get(url))
        return json.loads(self.get(url, json.dumps(payload).encode(), {"Content-Type": "application/json"}))


def sec_client() -> Client:
    """SEC allows 10 requests a second in total; we use 5."""
    email = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise FetchError("Set SEC_CONTACT_EMAIL to a contact address. SEC requires one in the User-Agent.")
    return Client(user_agent=f"finance-site {email}", per_second=5)
