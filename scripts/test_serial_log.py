"""Tests of serial_log.py, a socket in the port's place."""
import contextlib
import io
import socket
import unittest
from unittest import mock

import serial_log
from usb_devices import UsbDevice

# As ZMK, Zephyr and canon's modules log them.
KEYSTROKES = (
    "[00:01:02.003,000] <dbg> zmk: hid_listener_keycode_pressed: usage_page 0x07 keycode 0x04 implicit_mods 0x00",
    "[00:01:02.003,000] <dbg> zmk: zmk_physical_layouts_kscan_process_msgq: Row: 0, col: 3, position: 3, pressed: true",
    "[00:01:02.003,000] <dbg> zmk: decide_hold_tap: 23 decided tap (balanced decision moment other-key-down)",
    "[00:01:02.003,000] <dbg> zmk: behavior_queue_process_next: Invoking key_press: 0x70004 0x00",
    "[00:01:02.003,000] <dbg> zmk: Invoking bt: 0x3 0x00",
    "                                   00 08 00 00 00 00 00 00  00 00 00 00 00 00 00 00 |........ ........",
)
OTHER_LINES = (
    "[00:01:02.003,000] <inf> zmk: Welcome to ZMK!",
    "[00:01:02.003,000] <dbg> zmk: split_central_chrc_discovery_func: Found position state characteristic",
    "[00:01:02.003,000] <inf> beacon: 60 payloads, battery 87/91, 3 modifiers confirmed",
    "[00:01:02.003,000] <err> zmk: Failed to allocate memory before invoking peripheral behavior",
    "[00:01:02.003,000] <inf> lantern_palette: slots 0-1 112233 445566 stored",
)


class KeyEventTest(unittest.TestCase):
    def test_lines_that_carry_keystrokes(self):
        for line in KEYSTROKES:
            with self.subTest(line):
                self.assertTrue(serial_log.is_key_event(line))

    def test_lines_that_do_not(self):
        for line in OTHER_LINES:
            with self.subTest(line):
                self.assertFalse(serial_log.is_key_event(line))


class LogTest(unittest.TestCase):
    def log(self, raw):
        dongle, host = socket.socketpair()
        host.setblocking(False)
        device = UsbDevice("prospector", "Prospector Dongle", "S1", 1, "0x02114000", ("/dev/cu.test",), (), "")
        out, err = io.StringIO(), io.StringIO()
        with dongle:
            dongle.sendall(("\x1b[0m%s\r\n%s\r\n" % (KEYSTROKES[0], OTHER_LINES[0])).encode())
            with mock.patch.object(serial_log, "find", return_value=[device]), \
                    mock.patch.object(serial_log, "open_port", return_value=host.detach()), \
                    mock.patch.object(serial_log.signal, "signal"), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status = serial_log.LogSession(["prospector"], 0.4, None, raw, None).run()
        # Without the time in front.
        return status, [line.split(" ", 2)[2] for line in out.getvalue().splitlines()], err.getvalue()

    def test_a_keystroke_is_dropped_and_counted(self):
        status, lines, err = self.log(raw=False)
        self.assertEqual(status, 0)
        self.assertEqual(lines, ["prospector # open /dev/cu.test serial=S1 location=0x02114000",
                                 "prospector | " + OTHER_LINES[0]])
        self.assertIn("opened 1 times, 2 lines, 1 printed, 1 key-event lines dropped (--raw keeps them)", err)

    def test_raw_keeps_it(self):
        self.assertEqual(self.log(raw=True)[1][1:],
                         ["prospector | " + KEYSTROKES[0], "prospector | " + OTHER_LINES[0]])


if __name__ == "__main__":
    unittest.main()
