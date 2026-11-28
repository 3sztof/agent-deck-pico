import plistlib

from agent_deck_tray import autostart


def test_launch_agent_runs_the_tray_in_the_gui_session():
    p = plistlib.loads(autostart.launch_agent_plist(["/x/agent-deck-tray"]))
    assert p["Label"] == autostart.LABEL and p["RunAtLoad"]
    assert p["ProgramArguments"] == ["/x/agent-deck-tray"]
    assert p["LimitLoadToSessionType"] == "Aqua"
    assert "/opt/homebrew/bin" in p["EnvironmentVariables"]["PATH"]


def test_app_bundle_is_a_menu_bar_app_that_starts_the_tray(tmp_path):
    app = autostart.write_app("0.1.0", tmp_path / "Agent Deck.app", ["/x/agent deck", "start"])
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["LSUIElement"] and info["CFBundleShortVersionString"] == "0.1.0"
    launcher = (app / "Contents" / "MacOS" / "agent-deck").read_text()
    assert launcher.endswith("exec '/x/agent deck' start\n")
