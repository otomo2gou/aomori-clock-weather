"""Shared I/O for the RealityClock data tools (Python 3.9+)."""
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen


def read_url(url, limit=4_000_000):
    request = Request(url, headers={"User-Agent": "RealityClock-data/1"})
    with urlopen(request, timeout=45) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Response exceeds the expected size")
    return payload


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, obj):
    atomic_write(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
