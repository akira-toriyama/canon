# dongle.py's shot command: the Prospector Dongle's screen dump, asked for by
# the port's rate, checked and written as a PNG.

import datetime
import os
import struct
import sys
import tempfile
import termios
import time
import zlib

from failure import Failure
from out_path import refuse_inside_repository
from serial_port import drain, open_port, read_some, set_speed
from usb_devices import port_holders, the_device

# The screen dump's records (zmk-vfx-beacon src/screen_dump.c, whose header is the
# contract: change both together and bump DUMP_VERSION). Integers are
# little-endian.
#   start  tag version:u8 format:u8 width:u16 height:u16
#   band   tag x1:u16 y1:u16 x2:u16 y2:u16, then the band's RGB565 pixels
#   end    tag bands:u16 crc32:u32 (zlib's crc32 of every band's pixels)
#   error  tag reason:u8, in place of the rest
DUMP_BAUD = termios.B2400  # BEACON_SCREEN_DUMP_BAUD
DUMP_VERSION = 1
TAG_START, TAG_BAND, TAG_END, TAG_ERROR = b"\xa5SCR", b"\xa5BND", b"\xa5END", b"\xa5ERR"
DUMP_FORMATS = {1: ">", 2: "<"}  # RGB565 high byte first / low byte first
DUMP_ERRORS = {
    1: "the firmware has no display",
    2: "the display's color format is not RGB565",
    3: "the display did not refresh within 2 s",
    4: "LVGL's draw buffer did not match the band it flushed",
}
FIVE_BITS = bytes((v << 3) | (v >> 2) for v in range(32))
SIX_BITS = bytes((v << 2) | (v >> 4) for v in range(64))


class Dump:
    """A screen dump, parsed from the port's bytes as they arrive."""

    def __init__(self):
        self.buf = bytearray()
        self.skipped = 0  # bytes ahead of the start record: older output
        self.width = self.height = self.order = None
        self.pixels = self.covered = None
        self.bands = 0
        self.crc = 0
        self.done = False

    def feed(self, data):
        self.buf += data
        while not self.done and self.step():
            pass

    def step(self):
        """Takes one record off buf; False when it needs more bytes first or
        has taken the end record."""
        if self.width is None:
            return self.start()
        tag = bytes(self.buf[:4])
        if len(tag) < 4:
            return False
        if tag == TAG_BAND:
            return self.band()
        if tag == TAG_END:
            return self.end()
        if tag == TAG_ERROR:
            return self.error()
        raise Failure("the dump broke off after %d bands: %r is no record tag (bytes lost, or other output "
                      "mixed in)" % (self.bands, tag))

    def start(self):
        hits = [i for i in (self.buf.find(TAG_START), self.buf.find(TAG_ERROR)) if i >= 0]
        if not hits:
            drop = max(0, len(self.buf) - (len(TAG_START) - 1))  # keep a tag cut by the read
            self.skipped += drop
            del self.buf[:drop]
            return False
        self.skipped += min(hits)
        del self.buf[:min(hits)]
        if self.buf.startswith(TAG_ERROR):
            return self.error()
        if len(self.buf) < 10:
            return False
        version, fmt, width, height = struct.unpack_from("<BBHH", self.buf, 4)
        if version != DUMP_VERSION:
            raise Failure("a version %d screen dump, and dongle.py reads version %d: canon and its zmk-vfx-beacon "
                          "pin disagree with the image" % (version, DUMP_VERSION))
        if fmt not in DUMP_FORMATS or width == 0 or height == 0:
            raise Failure("a malformed start record: format %d, %dx%d" % (fmt, width, height))
        del self.buf[:10]
        self.width, self.height, self.order = width, height, DUMP_FORMATS[fmt]
        self.pixels = bytearray(width * height * 2)
        self.covered = bytearray(width * height)
        return True

    def band(self):
        if len(self.buf) < 12:
            return False
        x1, y1, x2, y2 = struct.unpack_from("<4H", self.buf, 4)
        if not (x1 <= x2 < self.width and y1 <= y2 < self.height):
            raise Failure("band %d, (%d,%d)-(%d,%d), lies outside the %dx%d screen"
                          % (self.bands + 1, x1, y1, x2, y2, self.width, self.height))
        w, h = x2 - x1 + 1, y2 - y1 + 1
        end = 12 + w * h * 2
        if len(self.buf) < end:
            return False
        data = bytes(self.buf[12:end])
        del self.buf[:end]
        self.crc = zlib.crc32(data, self.crc)
        for row in range(h):
            at = (y1 + row) * self.width + x1
            if any(self.covered[at:at + w]):
                raise Failure("band %d overlaps an earlier one in row %d" % (self.bands + 1, y1 + row))
            self.covered[at:at + w] = b"\x01" * w
            self.pixels[2 * at:2 * (at + w)] = data[2 * w * row:2 * w * (row + 1)]
        self.bands += 1
        return True

    def end(self):
        if len(self.buf) < 10:
            return False
        bands, crc = struct.unpack_from("<HI", self.buf, 4)
        del self.buf[:10]
        if bands != self.bands:
            raise Failure("the end record counts %d bands, %d arrived" % (bands, self.bands))
        if crc != self.crc:
            raise Failure("CRC-32 %08x from the dongle, %08x over the bands read: bytes were lost or altered"
                          % (crc, self.crc))
        missing = self.covered.count(0)
        if missing:
            raise Failure("the bands left %d of the %d pixels uncovered" % (missing, self.width * self.height))
        self.done = True
        return False

    def error(self):
        if len(self.buf) < 5:
            return False
        reason = self.buf[4]
        raise Failure("the Prospector Dongle gave up the dump: %s (reason %d)"
                      % (DUMP_ERRORS.get(reason, "a reason this dongle.py does not know"), reason))


def png(dump):
    """The dump as an 8-bit RGB PNG, RGB565 widened by bit replication."""
    values = struct.unpack("%s%dH" % (dump.order, dump.width * dump.height), dump.pixels)
    raw = bytearray()
    row = bytearray(1 + 3 * dump.width)  # filter byte 0: none
    for y in range(dump.height):
        for x, v in enumerate(values[y * dump.width:(y + 1) * dump.width]):
            at = 1 + 3 * x
            row[at] = FIVE_BITS[v >> 11]
            row[at + 1] = SIX_BITS[(v >> 5) & 0x3F]
            row[at + 2] = FIVE_BITS[v & 0x1F]
        raw += row

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", dump.width, dump.height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def read_dump(fd, port, seconds):
    dump = Dump()
    deadline = time.monotonic() + seconds
    while not dump.done:
        left = deadline - time.monotonic()
        if left <= 0:
            if dump.width is None:
                raise Failure("no screen dump from the Prospector Dongle within %g s: an image without "
                              "zmk-vfx-beacon's CONFIG_BEACON_SCREEN_DUMP ignores 2400 baud" % seconds)
            raise Failure("the dump stopped after %d bands (%g s)" % (dump.bands, seconds))
        dump.feed(read_some(fd, port, min(left, 0.5)))
    return dump


def cmd_shot(args):
    path = args.out or os.path.join(
        tempfile.gettempdir(), datetime.datetime.now().strftime("prospector-%Y%m%d-%H%M%S-%f.png"))
    refuse_inside_repository(path, "the screen of a sprite build shows its personal GIF")
    dev = the_device("prospector")
    port = dev.ports[0]
    holders = port_holders(dev)
    if holders:
        raise Failure("%s is held by %s: two readers would split the dump between them; stop the other first"
                      % (port, ", ".join(holders)))
    started = time.monotonic()
    try:
        fd = open_port(port)
    except (OSError, termios.error) as e:  # termios.error is no OSError
        raise Failure("cannot open %s: %s" % (port, e.args[-1]))
    try:
        skipped = drain(fd, port)
        set_speed(fd, DUMP_BAUD)
        dump = read_dump(fd, port, args.seconds)
    except termios.error as e:
        raise Failure("cannot set %s to 2400 baud: %s" % (port, e.args[-1]))
    finally:
        try:
            set_speed(fd, termios.B115200)
        except (OSError, termios.error):
            pass  # the port is gone: the dongle left USB
        os.close(fd)
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(png(dump))
    except OSError as e:
        raise Failure("cannot write %s: %s" % (path, e.strerror or e))
    print("dongle.py shot: %dx%d in %d bands, CRC-32 ok, %.1f s; skipped %d bytes of older output"
          % (dump.width, dump.height, dump.bands, time.monotonic() - started, skipped + dump.skipped),
          file=sys.stderr)
    print(os.path.abspath(path))
    return 0
