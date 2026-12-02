"""tools/dev.py's framebuffer decoding: a frame sent twice with a CRC per row is rebuilt
from the intact rows of both copies (USB loses bytes on long recordings)."""

import binascii
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dev  # noqa: E402

W, H = 4, 3
ROWS = [bytes(y * 10 + x for x in range(2 * W)) for y in range(H)]


def block(damage=()):
    out = ["SHOT {} {} 2".format(W, H)]
    for y, r in enumerate(ROWS):
        hx = binascii.hexlify(r).decode()
        out.append("{} {:08x}".format(hx[:-3] if y in damage else hx, binascii.crc32(r)))
    return out + ["END"]


def test_rows_come_from_the_copy_where_they_arrived(tmp_path):
    img = dev.decode_shot("\n".join(["SCENE x"] + block({1}) + block({2})), tmp_path / "a.png")
    v = (ROWS[1][2] << 8) | ROWS[1][3]  # pixel (1, 1), RGB565 big-endian
    assert img.getpixel((1, 1)) == ((v >> 11) * 255 // 31, ((v >> 5) & 63) * 255 // 63,
                                    (v & 31) * 255 // 31)


def test_a_row_damaged_in_both_copies_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="damaged in both"):
        dev.decode_shot("\n".join(block({1}) + block({1})), tmp_path / "a.png")


def test_plain_dumps_still_decode(tmp_path):
    text = "\n".join(["SHOT {} {} 2".format(W, H)] + [binascii.hexlify(r).decode() for r in ROWS]
                     + ["END"])
    assert dev.decode_shot(text, tmp_path / "a.png").size == (W, H)
