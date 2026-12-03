import sys

import pytest

import screenlock

# conftest pins screenlock.locked to False for the other tests; test the real one.
LOCKED = screenlock.locked


def test_linux_reads_logind_locked_hint(monkeypatch):
    seen = []

    def fake(*args):
        seen.append(args)
        return {"show-session": "yes"}.get(args[0])

    monkeypatch.setattr(screenlock, "_loginctl", fake)
    assert screenlock.linux_locked({"XDG_SESSION_ID": "7"}) is True
    assert seen == [("show-session", "7", "-p", "LockedHint", "--value")]


def test_linux_falls_back_to_the_users_display_session(monkeypatch):
    answers = {"show-user": "c2", "show-session": "no"}
    seen = []
    monkeypatch.setattr(screenlock, "_loginctl",
                        lambda *a: seen.append(a) or answers.get(a[0]))
    assert screenlock.linux_locked({}) is False
    assert seen[-1][1] == "c2"


def test_linux_without_logind_is_unknown(monkeypatch):
    monkeypatch.setattr(screenlock, "_loginctl", lambda *a: None)
    assert screenlock.linux_locked({}) is None


def test_other_platforms_are_unknown():
    assert screenlock.read("win32") is None


def test_cached_for_a_second(monkeypatch):
    reads = []
    monkeypatch.setattr(screenlock, "read", lambda: reads.append(1) or True)
    monkeypatch.setattr(screenlock, "_cache", (0.0, None))
    assert LOCKED(100.0) is True
    assert LOCKED(100.5) is True
    assert len(reads) == 1
    LOCKED(101.2)
    assert len(reads) == 2


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS session dictionary")
def test_mac_reads_a_session_state():
    assert screenlock.mac_locked() in (True, False, None)
