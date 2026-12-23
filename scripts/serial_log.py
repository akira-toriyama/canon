# dongle.py's log command: the devices' serial logs read for a fixed time,
# across reboots, without the lines that carry keystrokes.

import datetime
import os
import re
import select
import signal
import sys
import termios
import time

from failure import Failure
from out_path import refuse_inside_repository
from serial_port import clean, open_port, split_lines
from usb_devices import find, label

POLL_S = 0.2
MAX_LINE = 65536

# Lines that carry a keycode, a HID usage, a key position, modifier state or a
# key's press and release. From the LOG_DBG calls of ZMK main 5b51501f app/src
# (hid_listener, hid, keymap, behaviors, combo, split central, wpm) and canon's
# vkey patch. Debug lines lead with their function's name
# (CONFIG_LOG_FUNC_NAME_PREFIX_DBG, on by default), so hold-tap lines such as
# "decide_hold_tap: 23 decided tap" match by it; the message words cover a
# build without that prefix. Two more sources carry keystrokes without those
# words: behavior_queue.c's "Invoking <behavior>: <param1> <param2>", logged
# for every macro step (canon's capitals and en_* digits and symbols are
# macros), and the split central's LOG_HEXDUMP_DBG of position_state
# (split/bluetooth/central.c), whose data rows are the bitmap of pressed key
# positions. A bare "invoking" would also drop central.c's "... before
# invoking peripheral behavior" error. Kept on purpose: zmk-vfx-beacon's keystroke
# counts, its broadcaster's minute line ("N modifiers confirmed": a count, no
# key) and the split discovery line "Found position state characteristic".
KEY_EVENT = re.compile(
    r"keycode|usage|position|modifier|implicit.?mods|explicit.?mods"
    r"|hold.?tap|retro.?tap|tap.?dance|sticky.?key|caps.?word|combo|macro"
    r"|mouse|button|pressed|released|decision moment|bubbl|capturing"
    r"|behavior.?queue|invoking \S+: 0x",
    re.I,
)
KEY_EVENT_KEPT = re.compile(r"characteristic|modifiers confirmed", re.I)
# A LOG_HEXDUMP_* data row (zephyr log_output.c hexdump_line_print): an
# indented "xx xx ... |ascii" with no words for KEY_EVENT to match.
HEXDUMP_ROW = re.compile(r"^\s+(?:[0-9a-f]{2} +){1,16}.*\|")


def is_key_event(line):
    if HEXDUMP_ROW.match(line):
        return True
    return bool(KEY_EVENT.search(line)) and not KEY_EVENT_KEPT.search(line)


class Reader:
    def __init__(self, device):
        self.device = device
        self.fd = None
        self.port = None
        self.buf = b""
        self.state = None  # last host event said about a closed port, to say each once
        self.opens = self.lines = self.printed = self.dropped = 0


class LogSession:
    def __init__(self, devices, seconds, grep, raw, out):
        self.readers = [Reader(d) for d in devices]
        self.seconds = seconds
        self.grep = grep
        self.raw = raw
        self.out = out
        self.signals = []
        self.next_poll = 0.0
        self.stdout_gone = False

    def emit(self, reader, mark, text):
        stamp = datetime.datetime.now().strftime("%m-%d %H:%M:%S.%f")[:-3]
        line = "%s %s %s %s" % (stamp, reader.device, mark, text)
        if not self.stdout_gone:
            try:
                print(line, flush=True)
            except BrokenPipeError:
                # The reader of stdout left (| head): stop, and keep the
                # interpreter's final flush from failing on the pipe.
                self.stdout_gone = True
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        if self.out is not None:
            self.out.write(line + "\n")
            self.out.flush()

    def event(self, reader, text):
        self.emit(reader, "#", text)

    def line(self, reader, raw):
        text = clean(raw)
        if not text:
            return
        reader.lines += 1
        if not self.raw and is_key_event(text):
            reader.dropped += 1
            return
        if self.grep is not None and not self.grep.search(text):
            return
        reader.printed += 1
        self.emit(reader, "|", text)

    def say_state(self, reader, state, prefix=""):
        if state != reader.state:
            reader.state = state
            self.event(reader, prefix + state)

    @staticmethod
    def waiting(reader):
        return "waiting for the %s with a port, polling every %.1f s" % (label(reader.device), POLL_S)

    def reopen(self, closed):
        by_target = {}
        try:
            devices = find({r.device for r in closed})
        except Failure as e:
            for r in closed:
                self.say_state(r, str(e))
            return
        for dev in devices:
            by_target.setdefault(dev.target, []).append(dev)
        for r in closed:
            with_port = [d for d in by_target.get(r.device, []) if d.ports]
            if len(with_port) != 1:
                if len(with_port) > 1:
                    self.say_state(r, "%d USB devices are the %s; leave exactly one plugged in" % (len(with_port), label(r.device)))
                else:
                    self.say_state(r, self.waiting(r))
                continue
            dev = with_port[0]
            try:
                r.fd = open_port(dev.ports[0])
            except (OSError, termios.error) as e:  # termios.error is no OSError
                # A port that is still attaching can open and then fail termios.
                self.say_state(r, "cannot open %s yet: %s" % (dev.ports[0], e.args[-1]))
                continue
            r.port, r.state, r.buf = dev.ports[0], None, b""
            r.opens += 1
            self.event(r, "open %s serial=%s location=%s" % (r.port, dev.serial or "-", dev.location))

    def lose(self, reader, why):
        if reader.buf:
            self.line(reader, reader.buf)
            reader.buf = b""
        try:
            os.close(reader.fd)
        except OSError:
            pass
        reader.fd = None
        self.say_state(reader, self.waiting(reader), "lost %s (%s); " % (reader.port, why))

    def pump(self, reader):
        try:
            chunk = os.read(reader.fd, 4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as e:
            self.lose(reader, e.strerror or str(e))
            return
        if not chunk:
            self.lose(reader, "end of file")
            return
        lines, reader.buf = split_lines(reader.buf + chunk)
        for raw in lines:
            self.line(reader, raw)
        if len(reader.buf) > MAX_LINE:
            self.line(reader, reader.buf)
            reader.buf = b""

    def run(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda signum, _frame: self.signals.append(signum))
        deadline = time.monotonic() + self.seconds
        until = datetime.datetime.now() + datetime.timedelta(seconds=self.seconds)
        print("dongle.py log: pid %d, %s for %g s (until %s); stop early with: kill %d"
              % (os.getpid(), " ".join(r.device for r in self.readers), self.seconds,
                 until.strftime("%H:%M:%S"), os.getpid()), file=sys.stderr, flush=True)
        try:
            while not self.signals and not self.stdout_gone:
                now = time.monotonic()
                if now >= deadline:
                    break
                closed = [r for r in self.readers if r.fd is None]
                if closed and now >= self.next_poll:
                    self.next_poll = now + POLL_S
                    self.reopen(closed)
                open_fds = {r.fd: r for r in self.readers if r.fd is not None}
                timeout = min(deadline - time.monotonic(), 0.5)
                if len(open_fds) < len(self.readers):
                    timeout = min(timeout, self.next_poll - time.monotonic())
                timeout = max(timeout, 0.0)
                if not open_fds:
                    time.sleep(timeout)
                    continue
                try:
                    ready, _, _ = select.select(list(open_fds), [], [], timeout)
                except OSError:
                    ready = list(open_fds)  # a port that vanished under select: its read fails
                for fd in ready:
                    self.pump(open_fds[fd])
        finally:
            for r in self.readers:
                if r.buf:
                    self.line(r, r.buf)
                if r.fd is not None:
                    try:
                        os.close(r.fd)
                    except OSError:
                        pass
        for r in self.readers:
            kept = " (--raw keeps them)" if r.dropped and not self.raw else ""
            print("dongle.py log: %s: opened %d times, %d lines, %d printed, %d key-event lines dropped%s"
                  % (r.device, r.opens, r.lines, r.printed, r.dropped, kept), file=sys.stderr)
        if self.signals:
            return 128 + self.signals[0]
        missing = [r.device for r in self.readers if not r.opens]
        if missing:
            print("dongle.py log: never opened: %s" % " ".join(missing), file=sys.stderr)
            return 1
        return 0


def cmd_log(args):
    out = None
    if args.out is not None:
        refuse_inside_repository(args.out, "raw logs never go into a repository")
        try:
            out = os.fdopen(os.open(args.out, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8")
        except OSError as e:
            raise Failure("cannot open --out %s: %s" % (args.out, e.strerror or e))
    try:
        return LogSession(list(dict.fromkeys(args.devices)), args.seconds, args.grep, args.raw, out).run()
    finally:
        if out is not None:
            out.close()
