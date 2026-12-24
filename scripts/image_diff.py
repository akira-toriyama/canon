#!/usr/bin/env python3
# Compare one target's firmware image with the image that the base branch
# builds, for the summary of a pull request's build job
# (.github/workflows/zmk-build.yml).
#
#   image_diff.py <shield> <base name> <base build dir> <build dir>
#
# A build dir is what `zmk-west.sh build` leaves in build/<shield>, build.log
# included. Prints Markdown: that the two images are byte-identical, that they
# are apart from the firmware stamp, or the change in FLASH and RAM.
#
# The stamp (scripts/stamp.py) digests the build's inputs, so a change that
# compiles to the same code can still move it. The base's stamp is replaced by
# the pull request's before the second comparison. That is done in zmk.bin:
# a UF2 file cuts the image into 256-byte blocks, and a block boundary can
# fall inside the stamp.
#
# Exit 0 when compared, whatever the result; 1 when a file is missing or
# build.log has no memory table.

import os
import re
import sys

STAMP = re.compile(r'^CONFIG_USB_DEVICE_MANUFACTURER="(.*)"$', re.M)
# The table of ld --print-memory-usage. ld prints a multiple of 1024 in the
# larger unit.
REGION = re.compile(r"^\s*(FLASH|RAM):\s+(\d+) (B|KB|MB)\s", re.M)
UNITS = {"B": 1, "KB": 1024, "MB": 1024 * 1024}


def read(directory, *path):
    with open(os.path.join(directory, *path), "rb") as f:
        return f.read()


def text(directory, *path):
    return read(directory, *path).decode("utf-8", "replace")


def stamp(directory):
    found = STAMP.search(text(directory, "zephyr", ".config"))
    return found.group(1) if found else ""


def same_but_stamp(base, head):
    old, new = stamp(base).encode(), stamp(head).encode()
    if old == new or len(old) != len(new):
        return False
    return read(base, "zephyr", "zmk.bin").replace(old, new) == read(head, "zephyr", "zmk.bin")


def usage(directory):
    used = {name: int(n) * UNITS[unit] for name, n, unit in REGION.findall(text(directory, "build.log"))}
    if set(used) != {"FLASH", "RAM"}:
        raise ValueError("no FLASH and RAM in the memory table of %s/build.log" % directory)
    return used


def report(shield, name, base, head):
    if read(base, "zephyr", "zmk.uf2") == read(head, "zephyr", "zmk.uf2"):
        return "**%s**: byte-identical to the image of %s" % (shield, name)
    if same_but_stamp(base, head):
        return "**%s**: identical to the image of %s, apart from the firmware stamp (`%s`, was `%s`)" % (
            shield, name, stamp(head), stamp(base))
    before, after = usage(base), usage(head)
    rows = ["**%s**: differs from the image of %s" % (shield, name), "",
            "| | %s | this pull request | change |" % name, "|---|--:|--:|--:|"]
    for region in ("FLASH", "RAM"):
        rows.append("| %s | %s B | %s B | %s B |" % (
            region, format(before[region], ","), format(after[region], ","),
            format(after[region] - before[region], "+,") if after[region] != before[region] else "0"))
    return "\n".join(rows)


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: image_diff.py <shield> <base name> <base build dir> <build dir>")
    try:
        print(report(*sys.argv[1:]) + "\n")
    except (OSError, ValueError) as e:
        sys.exit("image_diff.py: %s" % e)


if __name__ == "__main__":
    main()
