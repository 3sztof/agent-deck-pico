"""Tests never read the developer's real cmux socket password (Keychain, environment) or
their own settings (~/.config/agent-deck)."""

import os
import tempfile

os.environ["AGENT_DECK_CONFIG_DIR"] = tempfile.mkdtemp(prefix="agent-deck-test-config-")

import pytest  # noqa: E402

import bridge  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_password(monkeypatch):
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD", raising=False)
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD_FILE", raising=False)
    monkeypatch.setattr(bridge, "keychain_password", lambda: "")
