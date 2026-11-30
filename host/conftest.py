"""Tests never read the developer's real cmux socket password (Keychain, environment) or
their own settings (~/.config/agent-deck)."""

import os
import tempfile

os.environ["AGENT_DECK_CONFIG_DIR"] = tempfile.mkdtemp(prefix="agent-deck-test-config-")

import pytest  # noqa: E402

import bridge  # noqa: E402

# Set when the tests run inside a multiplexer (this one's terminal): they'd pick its backend.
MULTIPLEXER_VARS = ("HC_TERMINAL_SOCKET", "HC_TERMINAL_ID", "HC_SESSION", "CMUX_TUI_SOCKET",
                    "CMUX_TUI_TERMINAL_ID", "CMUX_TUI_SESSION", "HERDR_ENV", "HERDR_PANE_ID",
                    "HERDR_SOCKET_PATH", "HERDR_SESSION")


@pytest.fixture(autouse=True)
def no_real_password(monkeypatch):
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD", raising=False)
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD_FILE", raising=False)
    for name in MULTIPLEXER_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(bridge, "keychain_password", lambda: "")
