"""Tests of serial_port.py with a pseudo-terminal in the port's place."""
import os
import termios
import tty
import unittest
from unittest import mock

import serial_port
from failure import Failure


class RateTest(unittest.TestCase):
    def test_115200_at_first_and_never_1200(self):
        try:
            master, slave = os.openpty()
        except PermissionError as e:  # Claude Code's Bash sandbox
            self.skipTest("no pseudo-terminal: %s" % e)
        # A pseudo-terminal has no DTR or RTS to raise.
        with mock.patch.object(serial_port.fcntl, "ioctl") as ioctl:
            fd = serial_port.open_port(os.ttyname(slave))
        try:
            self.assertEqual(ioctl.call_args[0][1], termios.TIOCMBIS)
            self.assertEqual(termios.tcgetattr(fd)[4:6], [termios.B115200] * 2)
            serial_port.set_speed(fd, termios.B2400)
            self.assertEqual(termios.tcgetattr(fd)[4:6], [termios.B2400] * 2)
            with self.assertRaisesRegex(Failure, "refusing to set 1200 baud"):
                serial_port.set_speed(fd, termios.B1200)
            self.assertEqual(termios.tcgetattr(fd)[4:6], [termios.B2400] * 2)
        finally:
            for end in (fd, slave, master):
                os.close(end)


class ReadTest(unittest.TestCase):
    def test_reads_a_short_answer_after_a_program_that_left_vmin_255(self):
        try:
            master, slave = os.openpty()
        except PermissionError as e:  # Claude Code's Bash sandbox
            self.skipTest("no pseudo-terminal: %s" % e)
        tty.setraw(slave)
        attrs = termios.tcgetattr(slave)
        attrs[6][termios.VMIN] = 255
        termios.tcsetattr(slave, termios.TCSANOW, attrs)
        path = os.ttyname(slave)
        # A pseudo-terminal has no DTR or RTS to raise.
        with mock.patch.object(serial_port.fcntl, "ioctl"):
            fd = serial_port.open_port(path)
        try:
            os.write(master, b"ok\n")
            self.assertEqual(serial_port.read_some(fd, path, 2), b"ok\n")
        finally:
            for end in (fd, slave, master):
                os.close(end)


if __name__ == "__main__":
    unittest.main()
