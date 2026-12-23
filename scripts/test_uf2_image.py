"""Tests of uf2_image.py on UF2 images written here."""
import argparse
import contextlib
import hashlib
import io
import os
import struct
import tempfile
import unittest

import uf2_image
from failure import Failure
from usb_devices import US

STAMP = b"ZMK Project (canon %s 0123456789ab-logging)"


def block(number, count, addr, payload):
    head = struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, addr, len(payload), number, count, 0xADA52840)
    return head + payload.ljust(476, b"\0") + struct.pack("<I", 0x0AB16F30)


def uf2(*payloads):
    return b"".join(block(i, len(payloads), 0x27000 + 256 * i, p) for i, p in enumerate(payloads))


class PayloadTest(unittest.TestCase):
    def test_the_blocks_are_joined_in_address_order(self):
        data = block(0, 2, 0x27100, b"Dongle") + block(1, 2, 0x27000, b"Imprint ")
        self.assertEqual(uf2_image.uf2_payload(data), b"Imprint Dongle")

    def test_a_cut_short_image_is_refused(self):
        whole = uf2(b"a", b"b", b"c")
        for cut in (whole[:1024], whole[512:], whole[:512] * 3):
            with self.assertRaisesRegex(Failure, "incomplete UF2") as caught:
                uf2_image.uf2_payload(cut)
            self.assertEqual(caught.exception.status, 2)

    def test_what_is_no_uf2_has_no_payload(self):
        for data in (b"", b"x" * 511, b"x" * 512, uf2(b"a", b"b")[:700]):
            self.assertIsNone(uf2_image.uf2_payload(data))


class ImageTest(unittest.TestCase):
    def image(self, *payloads):
        data = uf2(*payloads)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.uf2")
            with open(path, "wb") as f:
                f.write(data)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(uf2_image.cmd_image(argparse.Namespace(uf2=path)), 0)
        *fields, stamped = out.getvalue().rstrip("\n").split(US)
        self.assertEqual(fields[2], hashlib.sha256(data).hexdigest())
        return fields[0], fields[1], stamped

    def test_the_stamp_names_the_target_across_two_blocks(self):
        stamped = STAMP % b"imprint_right"
        self.assertEqual(self.image(b"cdc_acm_uart\0" + stamped[:20], stamped[20:]),
                         ("imprint_right", "", stamped.decode()))

    def test_a_dongle_from_before_the_stamp_is_told_by_its_product_string(self):
        self.assertEqual(self.image(b"Prospector Dongle\0"), ("prospector", "Prospector Dongle", ""))

    def test_an_image_that_must_not_be_flashed_is_refused(self):
        for payload, why in ((STAMP % b"imprint_left", "lacks the CDC ACM port"),
                             (STAMP % b"imprint_dongle" + b"\0Prospector Dongle", "holds the USB product string"),
                             (STAMP % b"nosuch", "no build target"),
                             (b"Imprint Dongle\0Prospector Dongle", "more than one"),
                             (b"another board", "no firmware stamp")):
            with self.subTest(why), self.assertRaisesRegex(Failure, why):
                self.image(payload)


if __name__ == "__main__":
    unittest.main()
