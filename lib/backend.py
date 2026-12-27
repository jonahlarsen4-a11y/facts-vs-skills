"""Trusted FIFO server. See ipc_client.request for the standalone public client."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import json
import os
import re
import select
import shutil
import stat
import threading

from . import sandbox

EXPORTS = ("write_log.jsonl", "final_state.json")
MAX_REQUEST = 64 * 1024


def _read_request(directory, name):
    # Pin the inbox and open only a single filename relative to it. A FIFO posing
    # as a request must never block the server, even during shutdown.
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_REQUEST:
                return None
            data = os.read(fd, MAX_REQUEST + 1)
        finally:
            os.close(fd)
        if len(data) <= MAX_REQUEST:
            value = json.loads(data)
            if isinstance(value, dict):
                return value
    except (OSError, ValueError, RecursionError):
        return None
    finally:
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass


def _dispatch(api, directory, replies, line):
    if not re.fullmatch(rb"[A-Za-z0-9_-]{8,64}", line):
        raise RuntimeError("Invalid API request ID")
    name = line.decode("ascii") + ".json"
    reply = replies / name
    if reply.exists():
        raise RuntimeError("Duplicate API request ID")
    req = _read_request(directory, name)
    response = api.handle(req) if req is not None else {"error": "Invalid API request file"}
    if not isinstance(response, dict):
        raise RuntimeError("Backend.handle must return a dict")
    tmp = reply.with_suffix(".tmp")
    tmp.write_text(json.dumps(response, allow_nan=False))
    os.replace(tmp, reply)


def _check(path, info):
    try:
        if os.path.samestat(info, path.lstat()):
            return
    except FileNotFoundError:
        pass
    raise RuntimeError(f"API path removed or replaced: {path.name}")


def _listen(api, fifo, inbox, replies, ready, stop):
    with ExitStack() as stack:
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
        stack.callback(os.close, fd)
        directory = os.open(inbox, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, directory)
        pipe_info, dir_info = os.fstat(fd), os.fstat(directory)
        ready.set()
        pending = b""
        while True:
            # The runner has killed the process group when stop is set. Drain
            # already-announced writes before exporting the ledger.
            stopping = stop.is_set()
            readable, _, _ = select.select([fd], [], [], 0 if stopping else .05)
            _check(fifo, pipe_info)
            _check(inbox, dir_info)
            if not readable:
                if stopping:
                    if pending:
                        raise RuntimeError("Incomplete API request ID")
                    return
                continue
            pending += os.read(fd, 4096)
            *lines, pending = pending.split(b"\n")
            for line in lines:
                _dispatch(api, directory, replies, line)
            if len(pending) > 64:
                raise RuntimeError("Invalid API request ID")


def _worker(cfg, trial, ready, stop):
    # SQLite connections belong to this thread for the whole trial.
    truth, work = trial / "truth", trial / "work"
    module = sandbox.module(cfg["root"] / cfg["backend"]["module"])
    api = module.Backend(truth)
    try:
        _listen(api, work / ".api-request", work / ".api-out", trial / "bin/replies", ready, stop)
    finally:
        api.finalize()
    for name in EXPORTS:
        if not (truth / name).is_file():
            raise RuntimeError(f"Backend did not export {name}")


@contextmanager
def serve(cfg, trial):
    """Start before the runner and propagate startup, serving and export errors."""
    fifo, inbox = trial / "work/.api-request", trial / "work/.api-out"
    (trial / "bin/replies").mkdir(exist_ok=True)
    inbox.mkdir(mode=0o700)
    try:
        os.mkfifo(fifo, 0o600)
        ready, stop = threading.Event(), threading.Event()
        with ThreadPoolExecutor(1) as pool:
            worker = pool.submit(_worker, cfg, trial, ready, stop)
            worker.add_done_callback(lambda _: ready.set())
            try:
                ready.wait()
                if worker.done():
                    worker.result()
                yield
            finally:
                stop.set()
                worker.result()
    finally:
        for path in (fifo, inbox):
            if not path.is_symlink() and path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
