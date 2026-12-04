from agent_deck_tray import setup_checks as sc


def runner(outputs):
    def run(args, timeout=10):
        for key, value in outputs.items():
            if key in " ".join(args):
                return value
        return 1, ""
    return run


def test_cmux_app_check():
    assert sc.cmux_installed(exists=lambda p: True).ok
    r = sc.cmux_installed(exists=lambda p: False)
    assert not r.ok and "cmux.com" in r.fix


def test_socket_mode_check_reads_socket_status():
    ok = sc.socket_mode(run=runner({"socket-status": (0, '{"effective_mode" : "password"}')}))
    assert ok.ok
    r = sc.socket_mode(run=runner({"socket-status": (0, '{"effective_mode" : "cmuxOnly"}')}))
    assert not r.ok and "Settings" in r.fix and "cmuxOnly" in r.detail
    assert not sc.socket_mode(run=runner({})).ok


def test_password_check_never_shows_the_password():
    r = sc.password_works(password=lambda: "", login=lambda pw: (True, ""))
    assert not r.ok and "Keychain" in r.detail
    r = sc.password_works(password=lambda: "s3cret", login=lambda pw: (False, "Invalid password"))
    assert not r.ok and "s3cret" not in r.detail + r.fix
    assert sc.password_works(password=lambda: "s3cret", login=lambda pw: (True, "")).ok


def test_board_check_compares_versions():
    st = {"board": "connected", "hello": {"v": "abc"}}
    assert sc.board(st, "abc").ok
    r = sc.board({"board": "connected", "hello": {"v": "old"}}, "abc")
    assert not r.ok and "Install" in r.fix and r.action == "install_board"
    r = sc.board({"board": "waiting", "hello": None}, "abc")
    assert r.ok and "optional" in r.title and "USB" in r.detail, "the board is optional"


def test_tui_check():
    assert sc.tui_running("/s.sock", connect=lambda p: {"machine": "m"}).ok
    def down(p):
        raise ConnectionRefusedError("refused")
    r = sc.tui_running("/s.sock", connect=down)
    assert not r.ok and "/s.sock" in r.detail and "cmux" in r.fix


def test_serial_access_check():
    assert sc.serial_access(ports=["/dev/ttyACM0"], access=lambda p, m: True).ok
    r = sc.serial_access(ports=["/dev/ttyACM0"], access=lambda p, m: False)
    assert not r.ok and "uucp" in r.fix
    assert not sc.serial_access(ports=[]).ok


def test_herdr_check():
    assert sc.herdr_running("/h.sock", connect=lambda p: {"type": "pong"}).ok
    def down(p):
        raise FileNotFoundError("missing")
    r = sc.herdr_running("/h.sock", connect=down)
    assert not r.ok and "/h.sock" in r.detail and "herdr" in r.fix


def test_pico_ports_only_raspberry_pi_vendor(tmp_path):
    for name, vid in (("ttyACM0", "2e8a"), ("ttyACM1", "1963")):
        dev = tmp_path / ("usb-" + name)
        (dev / "tty").mkdir(parents=True)
        (dev / "idVendor").write_text(vid + "\n")
        (tmp_path / name).mkdir()
        (tmp_path / name / "device").symlink_to(dev / "tty")
    assert sc.pico_ports(str(tmp_path)) == ["/dev/ttyACM0"]


def test_board_without_a_deck_offers_install():
    import time

    st = {"board": "connected", "hello": None, "connected_at": time.time() - 30}
    r = sc.board(st, "abc")
    assert not r.ok and r.action == "install_board"
    r = sc.board(dict(st, connected_at=time.time()), "abc")
    assert not r.ok and not r.action, "give the deck a few seconds to say hi"
    assert sc.board({"board": "waiting"}, "abc").action == "flash"


def test_agent_integration_checks():
    assert sc.claude_hook(installed=True).ok
    r = sc.claude_hook(installed=False, on_path=True)
    assert not r.ok and r.action == "install_claude"
    assert sc.claude_hook(installed=False, on_path=False).ok
    r = sc.opencode_plugin(installed=False, on_path=True, elsewhere=[])
    assert not r.ok and r.action == "install_opencode"
    assert sc.opencode_plugin(installed=False, on_path=True, elsewhere=["/x/opencode.json"]).ok
    r = sc.opencode_plugin(installed=True, on_path=True, elsewhere=["/x/opencode.json"])
    assert not r.ok and "twice" in r.detail
    r = sc.cmux_hooks(found=[("codex", False), ("opencode", True)])
    assert not r.ok and "codex" in r.detail and r.action == "cmux_hooks"
    assert sc.cmux_hooks(found=[("opencode", True)]).ok


def test_guide_requests_round_trip(tmp_path, monkeypatch):
    import pytest

    from agent_deck_tray import paths

    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path)
    assert paths.take_request() is None
    paths.send_request("flash")
    assert paths.take_request() == "flash" and paths.take_request() is None
    with pytest.raises(ValueError):
        paths.send_request("rm")


def test_guide_buttons_and_notes(monkeypatch):
    from agent_deck_tray import guide, integrations, paths

    sent = []
    monkeypatch.setattr(paths, "send_request", sent.append)
    assert "BOOTSEL" in guide.act("flash") and "about a minute" in guide.act("install_board")
    assert sent == ["flash", "install_board"]
    monkeypatch.setattr(integrations, "install_opencode", lambda: "/x/plugins/agent-deck")
    assert guide.act("install_opencode") == ("Installed the plugin in /x/plugins/agent-deck. "
                                             "Restart OpenCode.")

    def broken():
        raise OSError("read-only")
    monkeypatch.setattr(integrations, "install_claude", broken)
    assert guide.act("install_claude") == "That didn't work: read-only"
    assert guide.act("nothing") == ""
    bad = sc.Check(False, "t", "d", "fix it", "install_claude")
    good = sc.Check(True, "t", "d", "fix it", "remove_claude")
    assert guide.button(bad) == "Connect Claude Code" and guide.detail(bad) == "d\nfix it"
    assert guide.button(good) == "Disconnect" and guide.detail(good) == "d"
    assert guide.button(sc.Check(True, "t", "d", "", "install_claude")) is None


def test_guide_needs_gtk_on_linux_not_tk(monkeypatch):
    import pytest

    gi = pytest.importorskip("gi")  # PyGObject: Linux only
    try:
        gi.require_version("Gtk", "3.0")
    except ValueError:
        pytest.skip("GTK 3 typelibs not installed (gir1.2-gtk-3.0)")

    from agent_deck_tray import guide

    monkeypatch.setattr(guide, "MAC", False)
    assert guide.available() is True

    def missing(name, version):
        raise ValueError("Namespace Gtk not available")
    monkeypatch.setattr(gi, "require_version", missing)
    assert guide.available() is False
