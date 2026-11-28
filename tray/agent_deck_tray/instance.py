"""One running copy: an flock on a file, released by the OS if the process dies."""

import fcntl
import os

from agent_deck_tray import paths


class Lock:
    def __init__(self, path=None):
        self.path = path or paths.lock_file()
        self.fh = None

    def acquire(self):
        fh = open(self.path, "a+")  # noqa: SIM115 - holding the open file is the lock
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self.fh = fh
        return True

    def release(self):
        if self.fh:
            self.fh.close()
            self.fh = None


def running_pid(path=None):
    """PID of the running copy, or None."""
    probe = Lock(path)
    if probe.acquire():
        probe.release()
        return None
    try:
        return int((path or paths.lock_file()).read_text().strip() or 0) or None
    except (OSError, ValueError):
        return None
