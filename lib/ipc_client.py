"""Standalone stdlib helper for copying into a workflow's public client_dir."""
import json
import os
from pathlib import Path
import secrets
import time


def request(payload, work=Path("."), timeout=10):
    """Run from work/ or pass the directory containing the public executable."""
    data = json.dumps(payload, allow_nan=False).encode()
    if len(data) > 65536:
        raise ValueError("Request exceeds 64 KiB")
    req_id = secrets.token_hex(16)
    path = work / ".api-out" / (req_id + ".json")
    tmp = path.with_suffix(".tmp")
    with tmp.open("xb") as f:
        f.write(data)
    tmp.replace(path)
    fd = os.open(work / ".api-request", os.O_WRONLY | os.O_NONBLOCK)
    try:
        os.write(fd, (req_id + "\n").encode("ascii"))
    finally:
        os.close(fd)
    reply = work / "../bin/replies" / path.name
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return json.loads(reply.read_bytes())
        except FileNotFoundError:
            time.sleep(.01)
    raise TimeoutError("No API reply for " + req_id)
