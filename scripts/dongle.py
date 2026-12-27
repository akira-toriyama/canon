#!/usr/bin/env python3
# canon's devices on USB (the two dongles and the two halves of the Cyboard
# Imprint) from the command line. This file holds the arguments and names the
# function behind each command; the commands are in the files beside it:
#   usb_devices.py     which USB device is which build target: list, port, and
#                      flash-dongle.sh's plumbing find, at, owner
#   uf2_image.py       image: which build target a UF2 image is for
#   serial_log.py      log: the devices' serial logs, followed across reboots
#   screen_dump.py     shot: a PNG of the Prospector Dongle's screen
#   lantern_line.py    palette, effect, intro, tempo: a line on the Imprint
#                      Dongle's port and its reply (zmk-vfx-lantern's port)
#   firmware_check.py  check: whether the firmware on USB is the one
#                      origin/main would build (the firmware stamp, stamp.py)
# and under them serial_port.py (a port's rate, reads and writes),
# out_path.py (where --out may point) and failure.py.
#
# The one place that identifies canon's devices on USB: flash-dongle.sh leaves
# the names and the ioreg and df lookups to the plumbing subcommands and parses
# their US-separated fields, so those fields are a contract with it. `check`'s
# lines and --json are a contract with the daily check in dotfiles (canon
# CLAUDE.md, "不変条件"). dotfiles' canon-dongle wrapper runs this file from an
# archive of origin/main's scripts/: every module it imports lives in this
# directory.
#
# Stdlib only, and it runs on the Command Line Tools' /usr/bin/python3 (3.9):
# no match statements, no X | Y type unions. The tests, test_*.py here, need no
# device: python3 -m unittest discover -s scripts

import argparse
import math
import re
import sys

from failure import Failure
from firmware_check import cmd_check
from lantern_line import (DAILY_EFFECTS, EFFECTS, INTRO_WORD, INTROS, TEMPO_WORD, TEMPOS, WAIT_POLL_S, cmd_effect,
                          cmd_palette, cmd_pick, colour)
from screen_dump import cmd_shot
from serial_log import cmd_log
from uf2_image import cmd_image
from usb_devices import DEVICES, cmd_at, cmd_find, cmd_list, cmd_owner, cmd_port


def seconds(text):
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError("a positive number of seconds, not %r" % text)
    return value


def wait_seconds(text):
    """--wait: seconds from 0 (0 = no wait)."""
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value >= 0):
        raise argparse.ArgumentTypeError("a number of seconds from 0, not %r" % text)
    return value


def regex(text):
    try:
        return re.compile(text)
    except re.error as e:
        raise argparse.ArgumentTypeError("not a regular expression: %s" % e)


def dongle_options(s):
    """--seconds and --wait, the same for every word on the Imprint Dongle's
    port (ask_dongle)."""
    s.add_argument("--seconds", type=seconds, default=3.0, metavar="N",
                   help="give up on writing the line, and then on the reply, after N seconds each "
                        "(default 3)")
    s.add_argument("--wait", type=wait_seconds, default=0.0, metavar="N",
                   help="first poll up to N seconds, every %g s, for the Imprint Dongle with its port, and "
                        "within the same N ask again while it answers 'not ready' (a KVM switch hides it "
                        "for a while, and may have rebooted it: its USB comes up before its settings; "
                        "default 0, no wait)" % WAIT_POLL_S)


def parser():
    names = ", ".join(DEVICES)
    p = argparse.ArgumentParser(
        prog="dongle.py",
        description="Find canon's devices on USB (the Imprint Dongle and the Prospector Dongle by their firmware "
                    "stamp or USB product string, the halves of the Cyboard Imprint by their stamp), read their "
                    "serial logs, take a PNG of the Prospector Dongle's screen, set or ask the key LEDs' palette "
                    "and pick their effect, their intro and their tempo through the Imprint Dongle, and check the firmware stamp of every ZMK "
                    "device on USB against origin/main. Devices: %s." % names,
        epilog="Exit status: 0 ok, 1 device or runtime failure (check: something to report), 2 usage, "
               "3 check could not compute the digests.",
    )
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    s = sub.add_parser("list", help="each device's port, USB location, serial and the processes holding "
                                    "its port; UF2 bootloader volumes; running flash scripts")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("port", help="print the device's /dev/cu.* port (exit 1 if it is absent)")
    s.add_argument("device", choices=DEVICES)
    s.set_defaults(func=cmd_port)

    s = sub.add_parser(
        "log", help="read the devices' serial logs for a fixed time",
        description="Read the devices' serial logs (a --logging image) at 115200 8N1, never another rate: "
                    "1200 baud reboots a device into its bootloader, and 2400 makes the Prospector Dongle "
                    "send its screen (shot). Each line is "
                    "'MM-DD HH:MM:SS.mmm DEVICE | text' for the device's output and "
                    "'MM-DD HH:MM:SS.mmm DEVICE # event' for the port opening, going away and coming "
                    "back: when a port goes away the reader polls for the device every 0.2 s and "
                    "reopens it, so a reader started before a flash catches the new image's boot log. "
                    "Prints its pid on stderr at the start; ends at the deadline with exit 0, or 1 when "
                    "a device never appeared.",
    )
    s.add_argument("devices", nargs="+", choices=DEVICES, metavar="DEVICE", help=names)
    s.add_argument("--seconds", type=seconds, required=True, metavar="N", help="stop after N seconds")
    s.add_argument("--grep", type=regex, metavar="RE", help="print only the device lines RE matches (re.search; (?i) for any case)")
    s.add_argument("--out", metavar="FILE", help="also append the printed lines to FILE (mode 0600), which must lie outside any git work tree")
    s.add_argument("--raw", action="store_true", help="keep the lines that carry keycodes, key positions or modifiers (dropped by default)")
    s.set_defaults(func=cmd_log)

    s = sub.add_parser(
        "shot", help="write a PNG of the Prospector Dongle's screen and print its path",
        description="Set the Prospector Dongle's port to 2400 baud, on which its firmware (zmk-vfx-beacon "
                    "CONFIG_BEACON_SCREEN_DUMP) renders the screen once more and sends it; check the bands "
                    "against their CRC-32 and write an RGB PNG (mode 0600 when created). The port goes back "
                    "to 115200 afterwards and never to 1200, which reboots the dongle into its bootloader. "
                    "Refuses while another process holds the port: two readers would split the dump. "
                    "Prints the PNG's path on stdout and a summary on stderr.",
    )
    s.add_argument("--out", metavar="FILE", help="the PNG to write, outside any git work tree "
                                                 "(default: prospector-<date>-<time>-<microseconds>.png in the temporary directory)")
    s.add_argument("--seconds", type=seconds, default=10.0, metavar="N", help="give up after N seconds (default 10)")
    s.set_defaults(func=cmd_shot)

    s = sub.add_parser(
        "palette", help="set or ask the key LEDs' palette through the Imprint Dongle",
        description="Write 'palette RRGGBB ...' (with no colour: 'palette?') on the Imprint Dongle's port at 115200 "
                    "and print the dongle's reply line. With colours the dongle stores them in slots 0.. (the rest "
                    "cleared to 000000), sends them to both halves over the split (zmk-vfx-lantern's palette behavior; "
                    "a half that is away gets them when it is back) and answers 'palette ok' with the six slots; "
                    "each half keeps the six across boots and draws its effects from them (which colour each "
                    "effect takes: docs/glossary.md, palette; a black slot shows slot 0). With no colour "
                    "the reply is 'palette' with the dongle's six slots, or 'palette none' (also from a device "
                    "flashed across the change from four slots to six, until the next set). Refuses while another "
                    "process holds the port (it would take the reply). Never sets 1200 baud.",
        epilog="Exit status: 0 'palette ok' (set) or the slots (ask), 1 'palette error', no reply, or no "
               "Imprint Dongle on USB (a KVM switch hides it: --wait N polls for it first, otherwise no retry), "
               "2 usage.",
    )
    s.add_argument("colours", type=colour, nargs="*", metavar="RRGGBB",
                   help="slots 0.. in order, one to six, six hex digits each (# or 0x allowed in front)")
    dongle_options(s)
    s.set_defaults(func=cmd_palette)

    s = sub.add_parser(
        "effect", help="pick or ask the key LEDs' effect through the Imprint Dongle",
        description="Write 'effect NAME ... [RRGGBB]' (with no name: 'effect?') on the Imprint Dongle's port at "
                    "115200 and print the dongle's reply line. With names the dongle stores the pick, sends it to "
                    "both halves over the split (zmk-vfx-lantern's effect behavior; a half that is away gets it when it "
                    "is back) and answers 'effect ok' with the names, and the colour when one was given; each half "
                    "keeps the pick across boots and draws the picked effects its image builds (the product images "
                    "build all eleven; two or more names draw together), the crossing ring until the first pick. A "
                    "colour after the names, one at most, draws every picked effect in that one colour (the stain "
                    "dyes in it) in place of the palette's colours; a pick without one returns to the palette's. "
                    "With no name the reply is 'effect' with the dongle's pick, and its colour when one is set, or "
                    "'effect none' before any. --daily picks the effect of the day instead, without a colour: "
                    "every press effect but the thin ring (%s), in that order, one a day round and round (the "
                    "day's ordinal modulo their count), the same on any machine on the same date; the LaunchAgent "
                    "in dotfiles sends it every morning after the day's palette, so the halves draw a new effect "
                    "each day in the day's sprite's colours (a stored pick of the layer keys is replaced: add them "
                    "by hand, 'effect NAME layer-keys'). Refuses while another process holds the port (it would take the "
                    "reply). Never sets 1200 baud. Names: %s." % (", ".join(DAILY_EFFECTS), ", ".join(EFFECTS)),
        epilog="Exit status: 0 'effect ok' (pick) or the names (ask), 1 'effect error', no reply, or no "
               "Imprint Dongle on USB (--wait N polls for it first, as palette's), 2 usage (a name not in the "
               "list, two colours, a colour alone, or --daily with a name or a colour).",
    )
    s.add_argument("effects", nargs="*", metavar="NAME|RRGGBB",
                   help="the effects to draw, one or more of: %s; then, at most once, the colour every one of "
                        "them draws in, six hex digits (# or 0x allowed in front); no colour = the palette's "
                        "colours" % ", ".join(EFFECTS))
    s.add_argument("--daily", action="store_true",
                   help="pick the effect of the day (the press effects but the thin ring in turn, one a day, no "
                        "colour) in place of names; stderr names it and its place in the round")
    dongle_options(s)
    s.set_defaults(func=cmd_effect)

    s = sub.add_parser(
        "intro", help="pick or ask the intro the key LEDs play as the boot light, through the Imprint Dongle",
        description="Write 'intro NAME' (with no name: 'intro?') on the Imprint Dongle's port at 115200 and print "
                    "the dongle's reply line. With a name the dongle stores the pick, sends it to both halves over "
                    "the split (zmk-vfx-lantern's intro behavior; a half that is away gets it when it is back) and "
                    "answers 'intro ok' with the name; each half keeps the pick across boots and plays the picked "
                    "intro its image builds at every boot light (at boot, and when a cable is plugged in; the "
                    "product images build both), the star waves until the first pick. With no name the reply is "
                    "'intro' with the dongle's pick, or 'intro none' before any. Refuses while another process "
                    "holds the port (it would take the reply). Never sets 1200 baud. Names: %s." % ", ".join(INTROS),
        epilog="Exit status: 0 'intro ok' (pick) or the name (ask), 1 'intro error', no reply, or no "
               "Imprint Dongle on USB (--wait N polls for it first, as palette's), 2 usage.",
    )
    s.add_argument("name", nargs="?", choices=INTROS, metavar="NAME",
                   help="the intro to play, one of: %s" % ", ".join(INTROS))
    dongle_options(s)
    s.set_defaults(func=cmd_pick, word=INTRO_WORD)

    s = sub.add_parser(
        "tempo", help="pick or ask whether the effects run faster the faster you type (the tempo), through the Imprint Dongle",
        description="Write 'tempo on' or 'tempo off' (with no state: 'tempo?') on the Imprint Dongle's port at 115200 "
                    "and print the dongle's reply line. With a state the dongle stores the pick, sends it to both "
                    "halves over the split (zmk-vfx-lantern's tempo behavior; a half that is away gets it when it is "
                    "back) and answers 'tempo ok' with the state; each half keeps the pick across boots and, on, "
                    "runs the rings, the disc, the stain, the beams, the dart and the pinwheel up to twice as fast "
                    "at eight presses a second over the last two seconds, both halves' presses counted; the water, "
                    "the heatmap, the bars and the layer keys keep their own time. Until the "
                    "first pick the tempo runs. With no state the reply is 'tempo' with the dongle's pick, or "
                    "'tempo none' before any. Refuses while another process holds the port (it would take the "
                    "reply). Never sets 1200 baud.",
        epilog="Exit status: 0 'tempo ok' (pick) or the state (ask), 1 'tempo error', no reply, or no "
               "Imprint Dongle on USB (--wait N polls for it first, as palette's), 2 usage.",
    )
    s.add_argument("name", nargs="?", choices=TEMPOS, metavar="STATE",
                   help="on or off")
    dongle_options(s)
    s.set_defaults(func=cmd_pick, word=TEMPO_WORD)

    s = sub.add_parser(
        "check", help="compare the firmware stamp of every ZMK device on USB with the digest origin/main would build",
        description="Read the USB manufacturer string of every ZMK device on USB (the firmware stamp, scripts/stamp.py) "
                    "and compare its digest with the one computed from --ref's commit of this repository for that "
                    "build target. One line per device and per absent target: TARGET STATUS and then stamp=, main=, "
                    "inputs= (variant builds), serial=, product=, since= (the commits that changed the target's inputs "
                    "after the stamped ones) and a note. STATUS: current, behind, off-main (no commit of the last --depth "
                    "built it), debug (a -logging, -kconfig, _RESET or tagged build, or one with a --module tree, "
                    "-beacon or -lantern; -sprite counts as plain), unstamped (manufacturer \"ZMK Project\"), absent. "
                    "Opens no device and no port, and fetches nothing of this repository; an own module's pin missing "
                    "from its workspace clone is fetched.",
        epilog="Exit status: 0 every device current or every target absent, 1 something else to report, 2 usage, "
               "3 the digests could not be computed (git, the workspace clone, the network).",
    )
    s.add_argument("--ref", default="origin/main", help="the commit the devices are compared with (default origin/main)")
    s.add_argument("--repo", metavar="DIR", help="the canon checkout to read (default: this script's)")
    s.add_argument("--depth", type=int, default=100, metavar="N", help="commits of --ref's history to try for a behind device (default 100)")
    s.add_argument("--topdir", metavar="DIR", help="the west topdir whose clones resolve the own modules' pins to tree ids (default: $ZMK_WS/cfgrepo)")
    s.add_argument("--json", action="store_true", help="print {ref, commit, targets: [the same fields]} instead of lines")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("image", help="plumbing: DEVICE US PRODUCT US SHA256 US STAMP of the build target the UF2 "
                                     "payload names, by its firmware stamp or, built before the stamp, by a dongle's "
                                     "USB product string (STAMP then empty; exit 1 for no name, a name this dongle.py "
                                     "does not know, two that disagree, a stamp it cannot parse or a half's image "
                                     "without the CDC ACM port, 2 for a file it cannot read, no UF2 or an incomplete "
                                     "one)")
    s.add_argument("uf2")
    s.set_defaults(func=cmd_image)

    s = sub.add_parser("find", help="plumbing: SERIAL US SESSION US LOCATION US PORTS US MANUFACTURER, one line per USB "
                                    "device that is the target (none: no output)")
    s.add_argument("device", choices=DEVICES)
    s.set_defaults(func=cmd_find)

    s = sub.add_parser("at", help="plumbing: PRODUCT US SERIAL US SESSION US MANUFACTURER of the USB device at "
                                  "LOCATION, whatever it is (a bootloader too; none: no output)")
    s.add_argument("location")
    s.set_defaults(func=cmd_at)

    s = sub.add_parser("owner", help="plumbing: DISK US PRODUCT US SERIAL US SESSION US LOCATION of the USB "
                                     "device behind the disk mounted at MOUNTPOINT (empty when none)")
    s.add_argument("mountpoint")
    s.set_defaults(func=cmd_owner)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except Failure as e:
        print("dongle.py: %s" % e, file=sys.stderr)
        return e.status
    except KeyboardInterrupt:  # log handles SIGINT itself; shot's finally has reset the port
        print("dongle.py: interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
