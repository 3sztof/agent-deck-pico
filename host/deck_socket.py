"""A deck over a local socket instead of USB: the app's virtual deck window (add-virtual-deck).

The bridge listens on virtual-deck.sock next to the approval socket (deck.sock), in the same
private directory, so only this user can open it. A connected deck speaks exactly the USB
protocol (device/link.py: one JSON object per line), so Service.serve() runs it unchanged:
DeckConn has the serial port's write(), and a reader thread feeds the same inbox as
serial_reader(). Standard library only.
"""

import json
import os
import socket
import threading

import approvals

MAX_LINE = 65536


def socket_path(env=None):
    return os.path.join(os.path.dirname(approvals.socket_path(env)), "virtual-deck.sock")


class DeckConn:
    """One connected virtual deck: write() like the serial port, close() to drop it."""

    def __init__(self, conn):
        self.conn = conn
        self.lock = threading.Lock()

    def write(self, data):
        with self.lock:
            try:
                self.conn.sendall(data)
            except OSError as e:
                raise OSError("virtual deck gone: {}".format(e)) from e

    def close(self):
        try:
            self.conn.close()
        except OSError:
            pass


def reader(conn, inbox, stop):
    """Lines from the deck into inbox as ("msg", dict) / ("log", text); ("err", why) at the
    end, which makes serve() return."""
    buf = b""
    conn.settimeout(0.5)
    while not stop.is_set():
        try:
            chunk = conn.recv(4096)
        except socket.timeout:
            continue
        except OSError as e:
            inbox.put(("err", str(e)))
            return
        if not chunk:
            inbox.put(("err", "virtual deck closed"))
            return
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.strip()
            if line.startswith(b"{"):
                try:
                    inbox.put(("msg", json.loads(line)))
                except ValueError:
                    pass
            elif line:
                inbox.put(("log", line.decode(errors="replace")))
        if len(buf) > MAX_LINE:
            buf = b""


def listen(path=None):
    """The listening socket (0600, in the private run directory), or raise OSError."""
    path = path or socket_path()
    approvals._private_dir(os.path.dirname(path))
    if approvals._alive(path):
        raise OSError("another bridge already serves {}".format(path))
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX)
    s.bind(path)
    os.chmod(path, 0o600)
    s.listen(4)
    s.settimeout(0.5)
    return s


def connect(path=None, timeout=2):
    """The window's side: a connected socket, or None when no bridge is listening."""
    path = path or socket_path()
    if not approvals.private_dir_ok(os.path.dirname(path)):
        return None
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(path)
    except OSError:
        s.close()
        return None
    s.settimeout(None)
    return s
