"""Host process locks and bounded process-group cleanup."""
import fcntl
import os
from pathlib import Path
import signal
import time

RUN_DIR = Path(__file__).resolve().parent / 'run'


def acquire_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise RuntimeError(f'すでに起動しています: {path}') from None
    return handle


def stop_group(process, timeout=4):
    """Children must be created with start_new_session=True."""
    if process is None:
        return
    def send(sig):
        try:
            os.killpg(process.pid, sig)
            return True
        except ProcessLookupError:
            return False
    send(signal.SIGTERM)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        process.poll()
        if not send(0):
            break
        time.sleep(.05)
    else:
        send(signal.SIGKILL)
    process.wait(timeout=2)
