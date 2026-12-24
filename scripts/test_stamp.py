"""Tests of stamp.py's fetch of a pin that a workspace clone lacks: it runs
under build-zmk.sh's lock, one at a time."""
import contextlib
import fcntl
import io
import os
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

import stamp


class PinFetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = os.path.realpath(tmp.name)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for who in ("AUTHOR", "COMMITTER"):
            self.env.update({"GIT_%s_NAME" % who: "t", "GIT_%s_EMAIL" % who: "t@example.invalid"})
        # The module's repository, and its clone from before the pinned commit.
        self.origin = os.path.join(self.ws, "origin")
        self.topdir = os.path.join(self.ws, "cfgrepo")
        self.clone = os.path.join(self.topdir, "modules", "m")
        self.git("init", "-q", self.origin)
        self.git("-C", self.origin, "commit", "-q", "--allow-empty", "-m", "first")
        self.git("clone", "-q", self.origin, self.clone)
        with open(os.path.join(self.origin, "a"), "w", encoding="utf-8") as f:
            f.write("a\n")
        self.git("-C", self.origin, "add", "a")
        self.git("-C", self.origin, "commit", "-q", "-m", "second")
        self.pin = stamp.Pin("m", "modules/m", self.git("-C", self.origin, "rev-parse", "HEAD"), self.origin)
        self.tree = self.git("-C", self.origin, "rev-parse", "HEAD^{tree}")

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    @contextlib.contextmanager
    def resolving(self):
        """PinTrees.tree in a thread, started while another holds the lock;
        yields (the holder's lock, the result) once it waits."""
        waits, result, err = threading.Event(), [], io.StringIO()

        def sleep(_):
            waits.set()
            stop.wait(0.01)

        stop = threading.Event()
        with open(os.path.join(self.ws, ".lock"), "a") as lock, mock.patch.object(stamp.time, "sleep", sleep), \
                contextlib.redirect_stderr(err):
            fcntl.flock(lock, fcntl.LOCK_EX)
            thread = threading.Thread(target=lambda: result.append(stamp.PinTrees(self.topdir).tree(self.pin)), daemon=True)
            thread.start()
            self.assertTrue(waits.wait(10), "the fetch did not wait for the lock")
            self.assertEqual(result, [])
            yield lock
            thread.join(10)
        self.assertEqual(result, [self.tree])
        self.assertEqual(err.getvalue().count("waiting to fetch m"), 1)

    def test_fetches_once_the_lock_is_free(self):
        with self.resolving() as lock:
            fcntl.flock(lock, fcntl.LOCK_UN)

    def test_takes_the_commit_the_holder_fetched(self):
        with self.resolving():
            self.git("-C", self.clone, "fetch", "-q", self.origin, self.pin.revision)

    def test_a_pin_the_clone_has_needs_no_lock(self):
        self.git("-C", self.clone, "fetch", "-q", self.origin, self.pin.revision)
        self.assertEqual(stamp.PinTrees(self.topdir).tree(self.pin), self.tree)
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".lock")))

    def test_the_build_container_takes_no_lock(self):
        self.assertEqual(stamp.PinTrees(self.topdir, locked=True).tree(self.pin), self.tree)
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".lock")))


if __name__ == "__main__":
    unittest.main()
