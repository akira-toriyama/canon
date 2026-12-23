"""Tests of firmware_check.py against a canon-like git repository written
here, through dongle.py's main()."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
import warnings
from unittest import mock

import dongle
import firmware_check
import stamp
from usb_devices import UsbDevice

BOARDS = {"imprint_left": "assimilator-bt", "imprint_right": "assimilator-bt",
          "imprint_dongle": "xiao_ble/nrf52840/zmk", "prospector": "xiao_ble/nrf52840/zmk"}
FIELDS = {"target", "status", "stamp", "digest", "variant", "main", "inputs", "since", "serial", "product",
          "location", "note"}
# The commits, oldest first: the subject and the files it writes. The last one
# touches no input, and "left" only the left half's.
COMMITS = (
    ("first", {"build.yaml": "include:\n" + "".join("  - board: %s\n    shield: %s\n" % (board, shield)
                                                    for shield, board in BOARDS.items()),
               "config/west.yml": "manifest:\n", "config/imprint.conf": "CONFIG_A=1\n",
               "config/prospector.conf": "CONFIG_B=1\n"}),
    ("imprint", {"config/imprint.conf": "CONFIG_A=2\n"}),
    ("left", {"config/imprint_left.conf": "CONFIG_C=1\n"}),
    ("readme", {"README.md": "x\n"}),
)


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.repo = os.path.realpath(tmp.name)
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for who in ("AUTHOR", "COMMITTER"):
            env.update({"GIT_%s_NAME" % who: "t", "GIT_%s_EMAIL" % who: "t@example.invalid"})

        def git(*args):
            return subprocess.run(["git", "-C", cls.repo, *args], env=env, check=True, capture_output=True,
                                  text=True).stdout.strip()

        git("init", "-q")
        cls.sha = {}
        for subject, files in COMMITS:
            for path, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(cls.repo, path)), exist_ok=True)
                with open(os.path.join(cls.repo, path), "w", encoding="utf-8") as f:
                    f.write(text)
            git("add", "-A")
            git("commit", "-q", "-m", subject)
            cls.sha[subject] = git("rev-parse", "HEAD")
        cls.git = staticmethod(git)

    def setUp(self):
        # stamp.CommitSource leaves one end of its pipe to the garbage collector.
        caught = warnings.catch_warnings()
        caught.__enter__()
        self.addCleanup(caught.__exit__, None, None, None)
        warnings.simplefilter("ignore", ResourceWarning)

    def digest(self, commit, shield):
        src = stamp.CommitSource(self.repo, self.sha[commit])
        try:
            return stamp.digest(src, BOARDS[shield], shield, stamp.PinTrees("/nonexistent"))
        finally:
            src.close()

    def stamped(self, commit, shield, variant=""):
        return self.device(shield, stamp.stamp_string(shield, self.digest(commit, shield), variant))

    @staticmethod
    def device(product, manufacturer):
        return UsbDevice(None, product, "S1", 1, "0x02112000", (), (), manufacturer)

    def check(self, *devices, args=()):
        out = io.StringIO()
        with mock.patch.object(firmware_check, "zmk_devices", return_value=list(devices)), \
                contextlib.redirect_stdout(out):
            status = dongle.main(["check", "--repo", self.repo, "--ref", "HEAD", "--topdir", "/nonexistent", *args])
        return status, out.getvalue()

    def row(self, *devices, args=()):
        """The status, and the first device's row: the targets that are not
        plugged in are absent."""
        status, out = self.check(*devices, args=["--json", *args])
        report = json.loads(out)
        self.assertEqual((report["ref"], report["commit"]), ("HEAD", self.sha["readme"]))
        for row in report["targets"]:
            self.assertEqual(set(row), FIELDS)
        rows = [row for row in report["targets"] if row["status"] != "absent"]
        self.assertEqual(len(rows), 1)
        return status, rows[0]

    def test_current(self):
        digest = self.digest("readme", "prospector")
        self.assertEqual(self.check(self.stamped("first", "prospector")), (0, (
            "imprint_left  absent\nimprint_right  absent\nimprint_dongle  absent\n"
            'prospector  current  stamp=%s  main=%s  serial=S1  product="prospector"\n' % (digest, digest))))

    def test_behind_lists_the_commits_that_changed_the_target_s_inputs(self):
        for shield, subjects in (("imprint_left", ["left", "imprint"]), ("imprint_dongle", ["imprint"])):
            with self.subTest(shield):
                status, row = self.row(self.stamped("first", shield))
                self.assertEqual((status, row["target"], row["status"], row["inputs"]), (1, shield, "behind", "behind"))
                self.assertEqual([(c["subject"], c["sha"]) for c in row["since"]], [(s, self.sha[s]) for s in subjects])
                self.assertTrue(all(c["sha"].startswith(c["short"]) for c in row["since"]))

    def test_behind_in_a_line(self):
        status, out = self.check(self.stamped("first", "imprint_dongle"))
        self.assertEqual(status, 1)
        self.assertIn('imprint_dongle  behind  stamp=%s  main=%s  serial=S1  product="imprint_dongle"  since=%s\n'
                      % (self.digest("first", "imprint_dongle"), self.digest("readme", "imprint_dongle"),
                         self.git("rev-parse", "--short", self.sha["imprint"])), out)

    def test_off_main(self):
        status, row = self.row(self.device("", "ZMK Project (canon imprint_right 000000000000)"))
        self.assertEqual((status, row["status"], row["inputs"], row["since"]), (1, "off-main", "off-main", []))
        self.assertIn("no commit of the last 100 on HEAD", row["note"])
        # One past --depth reads the same.
        self.assertEqual(self.row(self.stamped("first", "imprint_dongle"), args=["--depth", "1"])[1]["status"], "off-main")

    def test_a_stamp_of_no_build_target_is_off_main(self):
        status, row = self.row(self.device("x", "ZMK Project (canon gone 000000000000)"))
        self.assertEqual((status, row["target"], row["status"], row["main"], row["note"]),
                         (1, "gone", "off-main", None, "not a build target of HEAD"))

    def test_debug_says_whether_its_inputs_are_current(self):
        for commit, inputs in (("readme", "current"), ("first", "behind")):
            with self.subTest(inputs):
                status, row = self.row(self.stamped(commit, "imprint_left", "-logging"))
                self.assertEqual((status, row["status"], row["inputs"], row["variant"], row["stamp"]),
                                 (1, "debug", inputs, "-logging", self.digest(commit, "imprint_left") + "-logging"))
                self.assertIn("  inputs=%s  " % inputs, self.check(self.stamped(commit, "imprint_left", "-logging"))[1])

    def test_unstamped(self):
        for product, manufacturer, target, note in (
                ("Prospector Dongle", "ZMK Project", "prospector", "built before the stamp"),
                ("", "ZMK Project", None, "no product string"),
                ("Imprint", "ZMK Project (x)", "imprint_left", 'manufacturer "ZMK Project (x)" is no stamp')):
            with self.subTest(product=product):
                status, row = self.row(self.device(product, manufacturer))
                self.assertEqual((status, row["status"], row["target"]), (1, "unstamped", target))
                self.assertTrue(row["note"].startswith(note), row["note"])

    def test_every_target_absent_is_fine_and_another_zmk_board_no_row(self):
        absent = "".join("%s  absent\n" % shield for shield in BOARDS)
        self.assertEqual(self.check(), (0, absent))
        self.assertEqual(self.check(self.device("ist dongle", "ZMK Project")), (0, absent))

    def test_no_digests_is_status_3(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(dongle.main(["check", "--repo", self.repo, "--ref", "nosuch"]), 3)
        self.assertIn("(is nosuch fetched?)", err.getvalue())
        with mock.patch.object(stamp, "digest", side_effect=stamp.Failure("no clone")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.check(self.device("", "ZMK Project (canon prospector 000000000000)")), (3, ""))
        self.assertIn("no clone", err.getvalue())


if __name__ == "__main__":
    unittest.main()
