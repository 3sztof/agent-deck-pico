import hashlib
import pathlib

import pytest

from agent_deck_tray import firmware


def test_download_checks_the_checksum(tmp_path, monkeypatch):
    good = b"uf2 bytes"
    monkeypatch.setattr(firmware, "SHA256", hashlib.sha256(good).hexdigest())
    dest = tmp_path / "fw.uf2"
    assert firmware.download(dest, fetch=lambda url, p: p.write_bytes(good)) == dest
    assert dest.read_bytes() == good
    assert firmware.download(dest, fetch=lambda url, p: pytest.fail("fetched again")) == dest
    dest.unlink()
    with pytest.raises(firmware.FlashError):
        firmware.download(dest, fetch=lambda url, p: p.write_bytes(b"evil"))
    assert not dest.exists() and not dest.with_suffix(".part").exists()


def test_flash_waits_for_the_drive_and_copies(tmp_path):
    uf2 = tmp_path / "fw.uf2"
    uf2.write_bytes(b"x" * 10)
    drive = tmp_path / "RP2350"
    calls = []

    def sleep(_):
        calls.append(1)
        drive.mkdir(exist_ok=True)
        (drive / "INFO_UF2.TXT").write_text("UF2 Bootloader")
    got = firmware.flash(uf2, candidates=[tmp_path / "nope", drive], sleep=sleep)
    assert got == drive and (drive / "fw.uf2").read_bytes() == b"x" * 10 and calls


def test_flash_gives_up_without_a_drive(tmp_path):
    with pytest.raises(firmware.FlashError, match="BOOTSEL"):
        firmware.flash(tmp_path / "fw.uf2", wait_s=0, candidates=[tmp_path / "RP2350"],
                       sleep=lambda s: None)


def test_mount_points_cover_macos_and_linux():
    pts = [p.as_posix() for p in firmware.mount_points("ann")]
    assert pts == ["/Volumes/RP2350", "/run/media/ann/RP2350", "/media/ann/RP2350"]


def test_makefile_pins_the_same_firmware():
    mk = pathlib.Path(__file__).resolve().parents[2] / "Makefile"
    if not mk.exists():  # tests run from an unpacked sdist
        pytest.skip("no Makefile")
    text = mk.read_text()
    assert "FW_VERSION  ?= " + firmware.VERSION in text
    assert firmware.SHA256 in text
