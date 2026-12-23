# Where a file with a device's output may go (--out): never into a git work
# tree. A raw log carries keystrokes, and a sprite build's screen its GIF.

import os
import subprocess

import stamp
from failure import Failure


def work_tree(path):
    """The top of the git work tree path lies in, else None. git answers from
    the nearest existing directory above path (--out names a file not yet
    there), without the GIT_* variables that would point it elsewhere."""
    d = os.path.dirname(os.path.realpath(path))
    while not os.path.isdir(d):
        d = os.path.dirname(d)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        top = subprocess.run(["git", "-C", d, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, env=env).stdout.strip()
    except OSError:
        return None
    return top or None


def is_inside(path, root):
    """Whether path (symlinks resolved) lies in root. samefile, not a string
    prefix: firmlinks and case-insensitive volumes spell one directory in
    several ways."""
    d = os.path.dirname(os.path.realpath(path))
    while True:
        try:
            if os.path.samefile(d, root):
                return True
        except OSError:
            pass
        parent = os.path.dirname(d)
        if parent == d:
            return False
        d = parent


def refuse_inside_repository(path, why):
    """Any git work tree, not only this checkout: canon's other worktrees and
    the zmk-vfx-beacon checkouts are public repositories too. This checkout is
    refused without git's help as well."""
    top = work_tree(path) or (stamp.TOP if is_inside(path, stamp.TOP) else None)
    if top is not None:
        raise Failure("refusing --out %s: inside the git work tree %s (%s)" % (path, top, why), 2)
