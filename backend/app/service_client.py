"""Calls between mock services go over HTTP, the way cloud services call each other.
No third-party HTTP library is needed."""
import json
import urllib.request

from .config import SELF_URL


def call(path: str, body: dict, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(
        SELF_URL + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Caller": "internal"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))
