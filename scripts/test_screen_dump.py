"""Tests of screen_dump.py on dumps written here as zmk-vfx-beacon's
src/screen_dump.c sends them."""
import argparse
import contextlib
import io
import os
import socket
import stat
import struct
import tempfile
import termios
import unittest
import zlib
from unittest import mock

import screen_dump
from failure import Failure
from usb_devices import UsbDevice

RED, GREEN, BLUE, WHITE = 0xF800, 0x07E0, 0x001F, 0xFFFF
BANDS = ((0, 0, 1, 0, (RED, GREEN)), (0, 1, 1, 1, (BLUE, WHITE)))  # a 2x2 screen


def dump(bands=BANDS, crc=None, count=None, version=1):
    out, sent = struct.pack("<4sBBHH", b"\xa5SCR", version, 1, 2, 2), 0
    for x1, y1, x2, y2, pixels in bands:
        data = struct.pack(">%dH" % len(pixels), *pixels)
        sent = zlib.crc32(data, sent)
        out += struct.pack("<4s4H", b"\xa5BND", x1, y1, x2, y2) + data
    return out + struct.pack("<4sHI", b"\xa5END", len(bands) if count is None else count, sent if crc is None else crc)


def rows(png):
    """The rows of an RGB PNG without filters, each a list of its bytes."""
    at, idat = 8, b""
    while at < len(png):
        (size,), kind = struct.unpack_from(">I", png, at), png[at + 4:at + 8]
        data = png[at + 8:at + 8 + size]
        if kind == b"IHDR":
            width, height = struct.unpack_from(">II", data)
        elif kind == b"IDAT":
            idat += data
        at += size + 12
    raw, line = zlib.decompress(idat), 1 + 3 * width
    return [list(raw[line * y + 1:line * (y + 1)]) for y in range(height)]


PICTURE = [[255, 0, 0, 0, 255, 0], [0, 0, 255, 255, 255, 255]]


class DumpTest(unittest.TestCase):
    def fed(self, data, step=1):
        d = screen_dump.Dump()
        for i in range(0, len(data), step):
            d.feed(data[i:i + step])
        return d

    def test_a_whole_dump_after_older_output(self):
        for step in (1, 7, 1000):
            with self.subTest(step=step):
                d = self.fed(b"a log line\r\n" + dump(), step)
                self.assertTrue(d.done)
                self.assertEqual((d.width, d.height, d.bands, d.skipped), (2, 2, 2, 12))
                self.assertEqual(rows(screen_dump.png(d)), PICTURE)

    def test_a_cut_short_dump_never_ends(self):
        whole = dump()
        for size in (0, 3, 9, 12, 25, len(whole) - 1):
            with self.subTest(size=size):
                self.assertFalse(self.fed(whole[:size]).done)

    def test_a_cut_short_dump_fails_at_the_deadline(self):
        for data, why in ((b"", "no screen dump"), (dump()[:30], "stopped after 1 bands")):
            read, write = os.pipe()
            try:
                os.write(write, data)
                with self.subTest(why), self.assertRaisesRegex(Failure, why):
                    screen_dump.read_dump(read, "port", 0.1)
            finally:
                os.close(read)
                os.close(write)

    def test_a_damaged_dump_is_refused(self):
        for data, why in ((dump(crc=1), "CRC-32 00000001 from the dongle"),
                          (dump(count=3), "counts 3 bands, 2 arrived"),
                          (dump(BANDS[:1]), "left 2 of the 4 pixels uncovered"),
                          (dump(BANDS + BANDS[:1]), "overlaps"),
                          (dump(((0, 0, 2, 0, (RED,) * 3),)), "outside the 2x2 screen"),
                          (dump(version=2), "a version 2 screen dump"),
                          (dump()[:10] + b"lost", "is no record tag"),
                          (b"\xa5ERR\x03", "did not refresh")):
            with self.subTest(why), self.assertRaisesRegex(Failure, why):
                self.fed(data)


class ShotTest(unittest.TestCase):
    def test_the_rate_asks_and_goes_back(self):
        dongle, host = socket.socketpair()
        host.setblocking(False)
        device = UsbDevice("prospector", "Prospector Dongle", "S1", 1, "0x02114000", ("/dev/cu.test",), (), "")
        rates = []

        def set_speed(_fd, speed):
            rates.append(speed)
            if speed == termios.B2400:
                dongle.sendall(dump())

        out = io.StringIO()
        with dongle, tempfile.TemporaryDirectory() as d, \
                mock.patch.object(screen_dump, "the_device", return_value=device), \
                mock.patch.object(screen_dump, "port_holders", return_value=[]), \
                mock.patch.object(screen_dump, "open_port", return_value=host.detach()), \
                mock.patch.object(screen_dump, "set_speed", set_speed), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            path = os.path.join(d, "shot.png")
            self.assertEqual(screen_dump.cmd_shot(argparse.Namespace(out=path, seconds=5.0)), 0)
            with open(path, "rb") as f:
                self.assertEqual(rows(f.read()), PICTURE)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(out.getvalue(), path + "\n")
        self.assertEqual(rates, [termios.B2400, termios.B115200])


if __name__ == "__main__":
    unittest.main()
