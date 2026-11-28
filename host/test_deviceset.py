import deviceset


def tree(tmp_path):
    lib = tmp_path / "lib"
    dev = tmp_path / "device"
    (lib / "fonts").mkdir(parents=True)
    dev.mkdir()
    (lib / "hardware.py").write_text("H = 1\n")
    (lib / "fonts" / "a.af").write_bytes(b"\x00\x01")
    (dev / "main.py").write_text("print('deck')\n")
    (dev / "config.py").write_text("THEME = 'hoodie'\n")
    (dev / "__pycache__").mkdir()
    (dev / "__pycache__" / "x.pyc").write_bytes(b"junk")
    return lib, dev


def test_files_merge_lib_and_device_and_skip_caches(tmp_path):
    lib, dev = tree(tmp_path)
    names = sorted(rel for rel, _ in deviceset.files(lib, dev))
    assert names == ["config.py", "fonts/a.af", "hardware.py", "main.py"]


def test_version_ignores_config_but_tracks_code(tmp_path):
    lib, dev = tree(tmp_path)
    v1 = deviceset.version(lib, dev)
    (dev / "config.py").write_text("THEME = 'crt'\n")
    assert deviceset.version(lib, dev) == v1, "a settings change is not a code update"
    (dev / "main.py").write_text("print('deck 2')\n")
    assert deviceset.version(lib, dev) != v1
    assert len(v1) == 12


def test_stage_writes_files_and_version_module(tmp_path):
    lib, dev = tree(tmp_path)
    out = tmp_path / "stage"
    v = deviceset.stage(lib, dev, out)
    assert (out / "fonts" / "a.af").read_bytes() == b"\x00\x01"
    assert (out / "deck_version.py").read_text() == 'VERSION = "{}"\n'.format(v)
    assert not (out / "__pycache__").exists()


def test_clash_between_lib_and_device_is_refused(tmp_path):
    lib, dev = tree(tmp_path)
    (dev / "hardware.py").write_text("H = 2\n")
    try:
        deviceset.files(lib, dev)
    except ValueError as e:
        assert "hardware.py" in str(e)
    else:
        raise AssertionError("expected a clash error")
