"""Tests of lantern_line.py: a pipe or a socket in the port's place, and a
thread answering for the Imprint Dongle."""
import argparse
import contextlib
import datetime
import io
import os
import socket
import threading
import unittest
from unittest import mock

import lantern_line
from failure import Failure
from usb_devices import UsbDevice

SIX = "112233 445566 778899 AABBCC DDEEFF 000000"
DONGLE = UsbDevice("imprint_dongle", "Imprint Dongle", "S1", 1, "0x02112000", ("/dev/cu.test",), (), "")
NOT_READY = "palette error: not ready: the settings have not loaded yet"


class ReplyTest(unittest.TestCase):
    def reply(self, data, word="palette"):
        read, write = os.pipe()
        try:
            os.write(write, data)
            return lantern_line.read_reply(read, "port", 0.1, word)
        finally:
            os.close(read)
            os.close(write)

    def test_a_logging_image_s_lines_pass_by(self):
        noise = ("[00:00:01.000,000] <inf> lantern_palette: 6 colour(s) from CDC_ACM_0\r\n"
                 "uart:~$ palette %s\r\n"
                 "lantern_palette: slots 0-1 stored\r\n"
                 "palettes\r\n"
                 "[00:00:01.002,000] <inf> lantern_pa" % SIX)
        self.assertEqual(self.reply(("%s\npalette ok %s\nlette: stored\r\n" % (noise, SIX)).encode()),
                         "palette ok " + SIX)

    def test_escapes_are_stripped(self):
        self.assertEqual(self.reply(b"\n\x1b[0mtempo on\r\n", "tempo"), "tempo on")

    def test_no_reply_at_the_deadline(self):
        for data in (b"", b"a log line\n", b"\neffect none\n", b"\npalette ok 112233"):
            with self.subTest(data):
                self.assertIsNone(self.reply(data))


class AskTest(unittest.TestCase):
    def ask(self, replies, arguments, wait):
        """ask_dongle's exit status, stdout and stderr, and the lines it sent."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(lantern_line, "the_device"), \
                mock.patch.object(lantern_line, "wait_for_device", return_value=0.0), \
                mock.patch.object(lantern_line, "WAIT_POLL_S", 0.0), \
                mock.patch.object(lantern_line, "exchange", side_effect=replies) as exchange, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = lantern_line.ask_dongle("palette", arguments, argparse.Namespace(seconds=1.0, wait=wait))
        return status, out.getvalue(), err.getvalue(), [call[0][2] for call in exchange.call_args_list]

    def test_a_set_and_an_ask(self):
        self.assertEqual(self.ask(["palette ok " + SIX], ["112233"], 0.0),
                         (0, "palette ok %s\n" % SIX, "", ["palette 112233"]))
        self.assertEqual(self.ask(["palette none"], [], 0.0), (0, "palette none\n", "", ["palette?"]))

    def test_a_dongle_that_is_not_ready_is_asked_again_within_wait(self):
        status, out, err, lines = self.ask([NOT_READY, NOT_READY, "palette ok " + SIX], ["112233"], 60.0)
        self.assertEqual((status, out, lines), (0, "palette ok %s\n" % SIX, ["palette 112233"] * 3))
        self.assertEqual(err.count(NOT_READY + "; asking again"), 2)

    def test_without_wait_not_ready_is_the_answer(self):
        self.assertEqual(self.ask([NOT_READY], ["112233"], 0.0), (1, NOT_READY + "\n", "", ["palette 112233"]))

    def test_an_answer_that_is_no_ok_fails_a_set(self):
        self.assertEqual(self.ask(["palette " + SIX], ["112233"], 0.0)[0], 1)

    def test_no_reply(self):
        with self.assertRaisesRegex(Failure, "no reply from the Imprint Dongle"):
            self.ask([None], [], 0.0)


class ExchangeTest(unittest.TestCase):
    def test_the_line_goes_out_after_the_prelude_and_older_output_is_read_away(self):
        dongle, host = socket.socketpair()
        dongle.settimeout(5.0)
        host.setblocking(False)
        got = []

        def answer():
            data = b""
            while data.count(b"\n") < 2:
                data += dongle.recv(4096)
            got.append(data)
            dongle.sendall(b"\npalette ok " + SIX.encode() + b"\n")

        thread = threading.Thread(target=answer)
        with dongle:
            dongle.sendall(b"\npalette none\n")  # an unread reply to an earlier ask
            thread.start()
            with mock.patch.object(lantern_line, "port_holders", return_value=[]), \
                    mock.patch.object(lantern_line, "open_port", return_value=host.detach()):
                reply = lantern_line.exchange(DONGLE, "palette", "palette 112233", 5.0)
            thread.join(10.0)
        self.assertEqual(reply, "palette ok " + SIX)
        self.assertEqual(got, [b" " * 1024 + b"\npalette 112233\n"])

    def test_a_held_port_is_left_alone(self):
        with mock.patch.object(lantern_line, "port_holders", return_value=["cat[1]"]), \
                mock.patch.object(lantern_line, "open_port") as open_port, \
                self.assertRaisesRegex(Failure, r"held by cat\[1\]"):
            lantern_line.exchange(DONGLE, "palette", "palette?", 1.0)
        open_port.assert_not_called()


class EffectTest(unittest.TestCase):
    def test_the_names_and_then_the_colour(self):
        self.assertEqual(lantern_line.effect_arguments(["#aabbcc", "disc", "water"]), ["disc", "water", "AABBCC"])
        self.assertEqual(lantern_line.effect_arguments([]), [])

    def test_the_round_moves_on_by_one_effect_a_day(self):
        first = datetime.date(2026, 12, 23)
        days = [lantern_line.daily_effect(first + datetime.timedelta(days=i)) for i in range(18)]
        self.assertEqual(days[:9], ["cross-ring", "beams", "water", "dart", "heatmap", "pinwheel", "bars", "disc",
                                    "stain"])
        self.assertEqual(days[9:], days[:9])

    def test_an_effect_outside_the_round_is_picked_by_hand(self):
        for name in ("thin-ring", "layer-keys"):
            with self.subTest(name):
                self.assertNotIn(name, lantern_line.DAILY_EFFECTS)
                self.assertEqual(lantern_line.effect_arguments([name]), [name])

    def test_daily_sends_the_day_s_effect_without_a_colour(self):
        with mock.patch.object(lantern_line, "ask_dongle", return_value=0) as ask, \
                mock.patch.object(lantern_line.datetime, "date", wraps=datetime.date) as date, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            date.today.return_value = datetime.date(2026, 12, 23)
            args = argparse.Namespace(daily=True, effects=[])
            self.assertEqual(lantern_line.cmd_effect(args), 0)
        ask.assert_called_once_with("effect", ["cross-ring"], args)
        self.assertIn("the effect of 2026-12-23 is cross-ring (day 739973, 3 of the 9 in the round)", err.getvalue())


if __name__ == "__main__":
    unittest.main()
