"""Tests never read or write the developer's own settings (~/.config/agent-deck), and don't
pick up the multiplexer they happen to run in."""

import os
import tempfile

import pytest

os.environ["AGENT_DECK_CONFIG_DIR"] = tempfile.mkdtemp(prefix="agent-deck-test-config-")

MULTIPLEXER_VARS = ("HC_TERMINAL_SOCKET", "HC_TERMINAL_ID", "HC_SESSION", "CMUX_TUI_SOCKET",
                    "CMUX_TUI_TERMINAL_ID", "CMUX_TUI_SESSION", "HERDR_ENV", "HERDR_PANE_ID",
                    "HERDR_SOCKET_PATH", "HERDR_SESSION")


@pytest.fixture(autouse=True)
def outside_any_multiplexer(monkeypatch):
    for name in MULTIPLEXER_VARS:
        monkeypatch.delenv(name, raising=False)
