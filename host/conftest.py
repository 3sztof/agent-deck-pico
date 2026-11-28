"""Tests never read the developer's real cmux socket password (Keychain, environment)."""

import pytest

import bridge


@pytest.fixture(autouse=True)
def no_real_password(monkeypatch):
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD", raising=False)
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD_FILE", raising=False)
    monkeypatch.setattr(bridge, "keychain_password", lambda: "")
