"""Tests of serial_port.py with a pseudo-terminal in the port's place."""
import os
import termios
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


if __name__ == "__main__":
    unittest.main()
