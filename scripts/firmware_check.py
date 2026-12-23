# dongle.py's check command: the firmware stamp of every ZMK device on USB
# (scripts/stamp.py) against the digest --ref's commit gives its build target.
# The lines and the --json fields are a contract with the daily check in
# dotfiles (canon CLAUDE.md, Invariants).

import json
import os
from collections import namedtuple

import stamp
from failure import Failure
from usb_devices import DEVICES, DONGLES, US, zmk_devices

# Unstamped product string -> target, for check's report of a device built
# before the stamp; "" is reported without a target (the right half, or another
# ZMK board). The ist dongles of zmk-hid-host are ZMK too, and not canon's.
UNSTAMPED_TARGETS = dict((DEVICES[name], name) for name in DONGLES + ("imprint_left",))
UNSTAMPED_PRODUCTS = set(UNSTAMPED_TARGETS) | {""}

Commit = namedtuple("Commit", "sha short subject")
COMMIT_FORMAT = "--format=%H%x1f%h%x1f%s"  # a Commit's fields, US between them


class History:
    """ref's commit in repo and the older ones behind it, with the digest each
    gives a build target. A digest is computed when a device needs it: the own
    modules' clones it takes may be missing while no device is plugged in.
    Raises Failure with status 3 for what git or a clone does not give."""

    def __init__(self, repo, ref, depth, trees):
        self.repo = repo
        self.ref = ref
        self.depth = depth
        self.trees = trees
        self.digests = {}
        self.commits = []
        try:
            out = stamp.git(repo, "log", "-1", COMMIT_FORMAT, ref + "^{commit}")
            self.head = Commit(*out.decode().strip().split(US, 2))
            src = stamp.CommitSource(repo, self.head.sha)
            self.targets = stamp.pairs(src)
            src.close()
        except stamp.Failure as e:
            raise Failure("%s (is %s fetched?)" % (e, ref), 3)
        self.boards = dict((shield, board) for board, shield in self.targets)

    def digest(self, commit, shield):
        key = (commit.sha, shield)
        if key not in self.digests:
            try:
                src = stamp.CommitSource(self.repo, commit.sha)
                try:
                    self.digests[key] = stamp.digest(src, self.boards[shield], shield, self.trees)
                finally:
                    src.close()
            except stamp.Failure as e:
                raise Failure(str(e), 3)
        return self.digests[key]

    def chain(self):
        """head, then the older commits on ref's first-parent line that
        touched any input, newest first."""
        if not self.commits:
            try:
                out = stamp.git(self.repo, "log", "--first-parent", COMMIT_FORMAT, "-n", str(self.depth),
                                self.head.sha, "--", "config", "patches", *stamp.COMMON).decode()
            except stamp.Failure as e:
                raise Failure(str(e), 3)
            self.commits = [self.head] + [Commit(*line.split(US, 2)) for line in out.split("\n")
                                          if line and not line.startswith(self.head.sha)]
        return self.commits

    def since(self, shield, hexdigest):
        """The commits that changed the target's inputs after the ones
        hexdigest stands for, newest first; None when no commit of the chain
        gives hexdigest."""
        newer, newer_digest, since = self.head, self.digest(self.head, shield), []
        for commit in self.chain()[1:]:
            older_digest = self.digest(commit, shield)
            if older_digest != newer_digest:
                since.append(newer)
            if older_digest == hexdigest:
                return since
            newer, newer_digest = commit, older_digest
        return None


def blank_row(**known):
    """A row of the report: every --json field, None (since: none) but for the
    known ones."""
    row = {"target": None, "status": None, "stamp": None, "digest": None, "variant": None, "main": None,
           "inputs": None, "since": [], "serial": None, "product": None, "location": None, "note": None}
    row.update(known)
    return row


def device_row(dev, history):
    """The row of a ZMK device, None for one that is not canon's."""
    row = blank_row(serial=dev.serial or None, product=dev.product or None, location=dev.location)
    parsed = stamp.parse_stamp(dev.manufacturer)
    if parsed is None:
        if dev.product not in UNSTAMPED_PRODUCTS:
            return None
        if dev.manufacturer != stamp.UNSTAMPED:
            note = "manufacturer \"%s\" is no stamp" % dev.manufacturer
        elif dev.product:
            note = "built before the stamp"
        else:
            note = "no product string: the right half built before the stamp, or another ZMK board"
        row.update(target=UNSTAMPED_TARGETS.get(dev.product), status="unstamped", note=note)
        return row
    shield, hexdigest, variant = parsed
    row.update(target=shield, stamp=hexdigest + variant, digest=hexdigest, variant=variant or None)
    if shield not in history.boards:
        row.update(status="off-main", note="not a build target of %s" % history.ref)
        return row
    row["main"] = history.digest(history.head, shield)
    if hexdigest == row["main"]:
        row["inputs"] = "current"
    else:
        since = history.since(shield, hexdigest)
        if since is not None:
            row.update(inputs="behind", since=[commit._asdict() for commit in since])
        else:
            row.update(inputs="off-main", note="no commit of the last %d on %s that touched the inputs built it"
                                               % (history.depth, history.ref))
    row["status"] = "debug" if variant else row["inputs"]
    return row


def report(devices, history):
    """A row per device of canon's and per absent build target, in
    build.yaml's order."""
    rows = [row for row in (device_row(dev, history) for dev in devices) if row is not None]
    seen = set(row["target"] for row in rows)
    rows += [blank_row(target=shield, status="absent") for _board, shield in history.targets if shield not in seen]
    order = dict((shield, i) for i, (_board, shield) in enumerate(history.targets))
    rows.sort(key=lambda row: (order.get(row["target"], len(order)), row["serial"] or ""))
    return rows


def row_line(row):
    fields = [row["target"] or "-", row["status"]]
    if row["stamp"]:
        fields.append("stamp=%s" % row["stamp"])
    if row["main"]:
        fields.append("main=%s" % row["main"])
    if row["variant"]:
        fields.append("inputs=%s" % row["inputs"])
    if row["serial"] or row["product"]:
        fields.append("serial=%s" % (row["serial"] or "-"))
        fields.append('product="%s"' % (row["product"] or ""))
    if row["since"]:
        fields.append("since=%s" % ",".join(c["short"] for c in row["since"]))
    if row["note"]:
        fields.append(row["note"])
    return "  ".join(fields)


def cmd_check(args):
    repo = os.path.realpath(args.repo) if args.repo else stamp.TOP
    history = History(repo, args.ref, args.depth, stamp.PinTrees(args.topdir or stamp.workspace_topdir()))
    rows = report(zmk_devices(), history)
    if args.json:
        print(json.dumps({"ref": args.ref, "commit": history.head.sha, "targets": rows}, indent=2, sort_keys=True))
    else:
        for row in rows:
            print(row_line(row))
    return 0 if all(row["status"] in ("current", "absent") for row in rows) else 1
