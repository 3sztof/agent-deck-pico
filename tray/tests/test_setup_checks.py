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
    assert not r.ok and "Install" in r.fix
    r = sc.board({"board": "waiting", "hello": None}, "abc")
    assert not r.ok and "USB" in r.fix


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
