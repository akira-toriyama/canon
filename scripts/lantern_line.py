# dongle.py's palette, effect, intro and tempo commands: one line on the
# Imprint Dongle's port at 115200 and the dongle's reply line to it
# (zmk-vfx-lantern's port, its src/port.c).

import argparse
import datetime
import os
import re
import sys
import termios
import time

from failure import Failure
from serial_port import clean, drain, open_port, read_some, split_lines, write_all
from usb_devices import find, label, port_holders, the_device

PALETTE_WORD = "palette"
PALETTE_SLOTS = 6
EFFECT_WORD = "effect"
# The effects a half can draw, by the names the Imprint Dongle's port takes:
# zmk-vfx-lantern's table LANTERN_EFFECT_LIST (src/effect.h), in its order. A new
# effect lands here with the conf line that builds it (CLAUDE.md, "不変条件").
EFFECTS = ("thin-ring", "disc", "stain", "cross-ring", "beams", "water", "dart", "heatmap",
           "pinwheel", "bars", "layer-keys")
# The effects `effect --daily` cycles through, one a day in this order: every
# effect but two, which are picked by hand only. The layer keys light nothing
# for a key press and so would leave one day in the round without a press
# effect (t-gwsw's layering: one press effect a day, the layer keys on top of
# it). On the pressed half the thin ring lights the keys the crossing ring
# lights, and the stain draws the same ring, so its day would look like theirs
# (t-q3e3). A new press effect joins the round by joining EFFECTS.
DAILY_EFFECTS = tuple(e for e in EFFECTS if e not in ("thin-ring", "layer-keys"))
INTRO_WORD = "intro"
# The intros a half can play as the boot light, by the names the Imprint
# Dongle's port takes: zmk-vfx-lantern's table LANTERN_INTRO_LIST (src/intro.h), in
# its order; one a pick. A new intro lands here with the conf line that builds
# it (CLAUDE.md, "不変条件").
INTROS = ("bands", "star-waves")
TEMPO_WORD = "tempo"
# The tempo's two states, by the names the Imprint Dongle's port takes:
# zmk-vfx-lantern's LANTERN_TEMPO_LIST (src/tempo.h); one a pick.
TEMPOS = ("on", "off")
# The --wait of palette, effect, intro and tempo polls for the dongle at
# flash-dongle.sh --wait's rate.
WAIT_POLL_S = 0.5
# Before their line: more spaces than zmk-vfx-lantern's port.c holds in a line
# (its LINE_LIMIT, 199 with eleven effect names) and a newline, so that whatever
# a lost connection left in the dongle's buffer (a set typed in a terminal and
# never sent) overflows with them and is dropped at the newline without a
# reply (its feed()); a bare newline would complete the leftover, run it and
# answer it, the answer passing for ours. zmk-vfx-lantern's tools/lantern_port.py
# sends the same prelude.
PRELUDE = b" " * 1024 + b"\n"


def colour(text):
    """A colour argument: RRGGBB, six hex digits, after an optional # or 0x."""
    t = text
    for prefix in ("0x", "0X", "#"):
        if t.startswith(prefix):
            t = t[len(prefix):]
            break
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", t):
        raise argparse.ArgumentTypeError("a colour is RRGGBB, six hex digits, not %r" % text)
    return t.upper()


def reply_pattern(word):
    """The reply to the word at the start of a line: the firmware writes it a
    newline first and last (zmk-vfx-lantern's port.c, reply()), so a logging
    image's log thread, interrupted mid-line, finishes its line after the
    reply, and a log module's name that ends in the word ("lantern_palette:")
    never starts a line."""
    return re.compile(r"^" + re.escape(word) + r"(?: |$)")


def read_reply(fd, port, seconds, word):
    """The dongle's first reply line to the word from the port, cleaned, or
    None at the deadline. A logging image's log lines pass by."""
    pattern = reply_pattern(word)
    buf = b""
    deadline = time.monotonic() + seconds
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        buf += read_some(fd, port, min(left, 0.5))
        lines, buf = split_lines(buf)
        for raw in lines:
            m = pattern.search(clean(raw))
            if m is not None:
                return m.string[m.start():]


def wait_for_device(device, seconds):
    """Poll for the device with a port, up to seconds (a KVM switch hides the
    dongles for a while), and return the time waited. The caller's lookup
    decides afterwards, so a device still absent gets its usual message."""
    start = time.monotonic()
    deadline = start + seconds
    while True:
        try:
            present = any(d.ports for d in find({device}))
        except Failure:
            present = False
        now = time.monotonic()
        if present or now >= deadline:
            return now - start
        time.sleep(min(WAIT_POLL_S, deadline - now))


def not_ready(word):
    """The dongle's reply to the word while its settings have not loaded yet
    (zmk-vfx-lantern's port.c): one that just booted, its USB up before them."""
    return word + " error: not ready"


def exchange(dev, word, line, seconds):
    """Write the line on the dongle's port, the PRELUDE before it, and return
    its reply line to the word, or None at the deadline."""
    port = dev.ports[0]
    holders = port_holders(dev)
    if holders:
        raise Failure("%s is held by %s: it would take the dongle's reply; stop it first"
                      % (port, ", ".join(holders)))
    try:
        fd = open_port(port)
    except (OSError, termios.error) as e:  # termios.error is no OSError
        raise Failure("cannot open %s: %s" % (port, e.args[-1]))
    try:
        drain(fd, port)
        write_all(fd, port, PRELUDE + (line + "\n").encode("ascii"), seconds)
        return read_reply(fd, port, seconds, word)
    finally:
        os.close(fd)


def ask_dongle(word, arguments, args):
    """Send the word with its arguments (none: the ask, "word?") to the
    Imprint Dongle, after --wait, and print its reply line; the exit status
    of palette, effect, intro and tempo: 0 for a set's ok or an ask's answer, 1 for
    an error or no reply."""
    line = word + ("?" if not arguments else " " + " ".join(arguments))
    deadline = time.monotonic() + args.wait
    if args.wait:
        waited = wait_for_device("imprint_dongle", args.wait)
        print("dongle.py: waited %.1f s for the %s" % (waited, label("imprint_dongle")), file=sys.stderr)
    while True:
        reply = exchange(the_device("imprint_dongle"), word, line, args.seconds)
        if reply is None or not reply.startswith(not_ready(word)) or time.monotonic() >= deadline:
            break
        # A KVM switch that cut the dongle's power rebooted it, and its USB
        # came up before its settings: --wait's budget covers that too.
        print("dongle.py: %s; asking again" % reply, file=sys.stderr)
        time.sleep(WAIT_POLL_S)
    if reply is None:
        raise Failure("no reply from the Imprint Dongle within %g s: an image without zmk-vfx-lantern's "
                      "CONFIG_LANTERN_PORT ignores the line" % args.seconds)
    print(reply)
    if reply.startswith(word + " error"):
        return 1
    if arguments and not reply.startswith(word + " ok "):
        return 1
    return 0


def cmd_palette(args):
    if len(args.colours) > PALETTE_SLOTS:
        raise Failure("at most %d colours, slots 0 to %d" % (PALETTE_SLOTS, PALETTE_SLOTS - 1), 2)
    return ask_dongle(PALETTE_WORD, args.colours, args)


def effect_arguments(tokens):
    """The effect line's arguments from the command line: the names, each one
    of EFFECTS, in the order given, then the colour, at most one (RRGGBB as
    palette's, # or 0x allowed in front), or Failure (exit 2). The port takes
    the colour anywhere after the word; this sends it last. A colour alone
    names no effect, and the dongle would refuse it too."""
    names, colours = [], []
    for t in tokens:
        if t in EFFECTS:
            names.append(t)
            continue
        try:
            colours.append(colour(t))
        except argparse.ArgumentTypeError:
            raise Failure("%r is neither an effect (%s) nor a colour (RRGGBB)" % (t, ", ".join(EFFECTS)), 2)
    if len(colours) > 1:
        raise Failure("one colour at most, not %d: every picked effect draws in it" % len(colours), 2)
    if colours and not names:
        raise Failure("a colour alone names no effect: one or more of %s before it" % ", ".join(EFFECTS), 2)
    return names + colours


def daily_effect(day):
    """The effect of the day: DAILY_EFFECTS at the day's proleptic Gregorian
    ordinal (date.toordinal(), 1 for 0001-01-01) modulo their count, so every
    machine that asks on the same local date names the same effect, with no
    state file, and the round moves on by one each day."""
    return DAILY_EFFECTS[day.toordinal() % len(DAILY_EFFECTS)]


def cmd_effect(args):
    if args.daily:
        if args.effects:
            raise Failure("--daily takes no name and no colour: the day's effect, in the palette's colours", 2)
        day = datetime.date.today()
        name = daily_effect(day)
        print("dongle.py: the effect of %s is %s (day %d, %d of the %d in the round)"
              % (day.isoformat(), name, day.toordinal(), day.toordinal() % len(DAILY_EFFECTS) + 1,
                 len(DAILY_EFFECTS)), file=sys.stderr)
        return ask_dongle(EFFECT_WORD, [name], args)
    return ask_dongle(EFFECT_WORD, effect_arguments(args.effects), args)


def cmd_pick(args):
    """intro and tempo: one name, or none to ask."""
    return ask_dongle(args.word, [args.name] if args.name else [], args)
