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
    app = autostart.write_app("0.1.0", tmp_path / "Agent Deck.app", ["/x/agent deck", "start"],
                              register=False)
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
    icon = autostart.icon_png()
    assert icon.is_file() and "Icon={}\n".format(icon) in app.read_text()
    assert autostart.remove_app() and not app.exists()
    assert autostart.disable_login() and not autostart.login_enabled()


def test_desktop_exec_escapes_specials():
    line = [x for x in autostart.desktop_entry(['/a/$b"c', "50%"]).splitlines()
            if x.startswith("Exec=")][0]
    assert line == 'Exec="/a/\\$b\\"c" 50%%'


def test_icons_have_the_sizes_macos_wants(tmp_path):
    from PIL import Image

    from agent_deck_tray import icons

    assert icons.tray_template().size == (2 * icons.MENU_PT, 2 * icons.MENU_PT)
    t = icons.tray_template()
    r, g, b, a = t.split()
    assert r.getextrema() == g.getextrema() == b.getextrema() == (0, 0), "a template is black"
    assert a.getextrema()[1] == 255
    assert icons.tray_dot("idle") is None and icons.tray_dot("ask").getpixel(
        (icons.MENU_PT, round(2 * icons.MENU_PT * icons.DOT_Y)))[:3] == (255, 184, 0)
    a = icons.app_icon(1024)
    assert a.getpixel((40, 40))[3] == 0, "macOS grid: transparent margin around the body"
    assert a.getpixel((512, 512))[3] == 255
    icons.write_icns(tmp_path / "a.icns")
    assert Image.open(tmp_path / "a.icns").size == (1024, 1024)
