import plistlib

from agent_deck_tray import autostart


def test_launch_agent_runs_the_tray_in_the_gui_session():
    p = plistlib.loads(autostart.launch_agent_plist(["/x/agent-deck-tray"]))
    assert p["Label"] == autostart.LABEL and p["RunAtLoad"]
    assert p["ProgramArguments"] == ["/x/agent-deck-tray"]
    assert p["LimitLoadToSessionType"] == "Aqua"
    assert "/opt/homebrew/bin" in p["EnvironmentVariables"]["PATH"]


def test_app_bundle_is_a_menu_bar_app_that_starts_the_tray(tmp_path, monkeypatch):
    monkeypatch.setattr(autostart, "MAC", True)
    app = autostart.write_app("0.1.0", tmp_path / "Agent Deck.app", ["/x/agent deck", "start"])
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["LSUIElement"] and info["CFBundleShortVersionString"] == "0.1.0"
    launcher = (app / "Contents" / "MacOS" / "agent-deck").read_text()
    assert launcher.endswith("exec '/x/agent deck' start\n")


def test_linux_autostart_and_launcher_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(autostart, "MAC", False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(autostart, "tray_command", lambda: ["/x/agent deck-tray"])
    p = autostart.enable_login()
    assert p == tmp_path / "config" / "autostart" / (autostart.LABEL + ".desktop")
    text = p.read_text()
    assert 'Exec="/x/agent deck-tray"\n' in text and "Type=Application" in text
    assert autostart.login_enabled()
    app = autostart.write_app("0.1.0", cmd=["/x/agent-deck", "start"])
    assert "Exec=/x/agent-deck start\n" in app.read_text()
    assert autostart.remove_app() and not app.exists()
    assert autostart.disable_login() and not autostart.login_enabled()


def test_desktop_exec_escapes_specials():
    line = [x for x in autostart.desktop_entry(['/a/$b"c', "50%"]).splitlines()
            if x.startswith("Exec=")][0]
    assert line == 'Exec="/a/\\$b\\"c" 50%%'
