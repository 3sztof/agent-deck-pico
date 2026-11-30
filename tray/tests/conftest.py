"""Tests never read or write the developer's own settings (~/.config/agent-deck)."""

import os
import tempfile

os.environ["AGENT_DECK_CONFIG_DIR"] = tempfile.mkdtemp(prefix="agent-deck-test-config-")
