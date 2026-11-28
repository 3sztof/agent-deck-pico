import pytest

from agent_deck_tray import board


class Recorder:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, args, timeout=120):
        self.calls.append(list(args))
        if self.fail_on and self.fail_on in args:
            return 1, "boom"
        return 0, ""


def test_install_parks_the_app_copies_everything_and_resets(tmp_path):
    (tmp_path / "main.py").write_text("x")
    (tmp_path / "fonts").mkdir()
    (tmp_path / "fonts" / "a.af").write_bytes(b"1")
    run = Recorder()
    steps = []
    board.install(tmp_path, "/dev/cu.usbmodem1", run=run, progress=steps.append)
    flat = [" ".join(c) for c in run.calls]
    assert flat[0].startswith("connect /dev/cu.usbmodem1 resume exec")
    assert "main_off.py" in flat[0], "park main.py first: copying over a running deck hangs it"
    copy = next(c for c in run.calls if "cp" in c)
    assert copy[copy.index("cp") + 1] == "-r" and ":" in copy and "+" in copy
    assert "reset" in run.calls[-1] or "reset" in copy
    assert steps[-1] == "done"


def test_install_failure_raises_with_the_step(tmp_path):
    (tmp_path / "main.py").write_text("x")
    with pytest.raises(board.InstallError) as e:
        board.install(tmp_path, "/dev/x", run=Recorder(fail_on="cp"))
    assert "copy" in str(e.value)


def test_install_needs_a_port():
    with pytest.raises(board.InstallError):
        board.install("/nonexistent", None, run=Recorder())


def test_every_step_resumes_never_soft_resets(tmp_path):
    # A soft reset after PicoGraphics hangs the board: mpremote must always get `resume`.
    (tmp_path / "main.py").write_text("x")
    run = Recorder()
    board.install(tmp_path, "/dev/x", run=run)
    for call in run.calls:
        assert call[:3] == ["connect", "/dev/x", "resume"], call
