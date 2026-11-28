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
