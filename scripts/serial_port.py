# A canon device's serial port: opened, its rate set, its bytes read and
# written, its lines split and cleaned.
#
# The rate of a port is a command to the firmware, whichever program sets it,
# acted on when the rate changes: 1200 reboots any of the four into its UF2
# bootloader (zmk-vfx-beacon's CONFIG_BEACON_BOOTLOADER_ON_1200_BAUD), and 2400
# makes the Prospector Dongle send its screen (CONFIG_BEACON_SCREEN_DUMP).
# open_port sets 115200 8N1, and set_speed refuses 1200. Neither sets TIOCEXCL:
# flash-dongle.sh's stty must still open a port that a reader holds, and a log
# reader then follows the dongle through the bootloader into the new image's
# boot log.

import fcntl
import os
import re
import select
import struct
import termios
import time

from failure import Failure

# Older output ends once the port stays quiet this long (log lines come far
# apart), and the wait for it ends in any case after DRAIN_LIMIT_S.
DRAIN_QUIET_S = 0.2
DRAIN_LIMIT_S = 3.0

# ANSI escape sequences (CSI, and two-byte Fe) and the ASCII controls but tab
# and newline.
ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|[@-Z\\-_])|[\x00-\x08\x0b-\x1f\x7f]")


def open_port(path):
    """The port opened raw 8N1 at 115200 with DTR and RTS up (ZMK's USB
    logging stays silent until the host raises DTR). No HUPCL: closing leaves
    DTR up."""
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = attrs[5] = termios.B115200
        # select() waits for VMIN bytes, and the port may still have an earlier program's count.
        attrs[6][termios.VMIN], attrs[6][termios.VTIME] = 1, 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        fcntl.ioctl(fd, termios.TIOCMBIS, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
    except BaseException:
        os.close(fd)
        raise
    return fd


def set_speed(fd, speed):
    if speed == termios.B1200:
        raise Failure("refusing to set 1200 baud: it reboots the dongle into its UF2 bootloader")
    attrs = termios.tcgetattr(fd)
    attrs[4] = attrs[5] = speed
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def read_some(fd, port, timeout):
    """The bytes that arrive within timeout seconds (b"" for none)."""
    ready, _, _ = select.select([fd], [], [], max(timeout, 0.0))
    if not ready:
        return b""
    try:
        chunk = os.read(fd, 65536)
    except (BlockingIOError, InterruptedError):
        return b""
    except OSError as e:
        raise Failure("lost %s: %s" % (port, e.strerror or e))
    if not chunk:
        raise Failure("lost %s: end of file" % port)
    return chunk


def drain(fd, port):
    """Reads away the port's older output (log lines, the tail of an abandoned
    dump), so that a start tag in it cannot pass for the new dump's."""
    drained = 0
    limit = time.monotonic() + DRAIN_LIMIT_S
    while True:
        wait = min(DRAIN_QUIET_S, limit - time.monotonic())
        if wait <= 0:
            return drained
        chunk = read_some(fd, port, wait)
        if not chunk:
            return drained
        drained += len(chunk)


def write_all(fd, port, data, seconds):
    """Writes the whole of data on the port, waiting up to seconds for room:
    the port is open O_NONBLOCK, so a write may take part of it, or none while
    the USB stack's buffer is full. A device gone meanwhile is lost, as for a
    read (read_some)."""
    deadline = time.monotonic() + seconds
    while data:
        try:
            data = data[os.write(fd, data):]
        except (BlockingIOError, InterruptedError):
            pass
        except OSError as e:
            raise Failure("lost %s: %s" % (port, e.strerror or e))
        if data:
            left = deadline - time.monotonic()
            if left <= 0:
                raise Failure("%s took no more of the line within %g s" % (port, seconds))
            select.select([], [fd], [], min(left, 0.5))


def clean(raw):
    return ESCAPES.sub("", raw.decode("utf-8", "replace")).rstrip()


def split_lines(buf):
    """The complete lines in buf and the unterminated rest."""
    *lines, rest = buf.split(b"\n")
    return lines, rest
