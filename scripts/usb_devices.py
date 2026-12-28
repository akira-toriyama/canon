# Which USB device is which of canon's build targets (the two dongles and the
# two halves of the Cyboard Imprint), its ports, who holds them, and the disk a
# UF2 bootloader shows; and the commands of dongle.py that print those: list,
# port and, for flash-dongle.sh, find, at and owner.
#
# Identity is the firmware stamp (the USB manufacturer string names the build
# target) or, for a dongle built before the stamp, its USB product string
# (DEVICES). Never VID/PID: every ZMK device (the ist dongle of another
# repository too) carries ZMK's default 0x1D50/0x615E. Never a
# /dev/cu.usbmodem* name: it is derived from the USB location
# (0x02112000 -> usbmodem211201).

import glob
import os
import plistlib
import subprocess
import sys
from collections import namedtuple

import stamp
from failure import Failure

# Build target (build.yaml shield) -> USB product string. Contracts:
#   prospector      CONFIG_USB_DEVICE_PRODUCT in zmk-vfx-beacon's
#                   boards/shields/prospector/prospector.conf
#   imprint_dongle  ZMK_KEYBOARD_NAME in zmk-keyboards'
#                   boards/shields/imprint_dongle/Kconfig.defconfig, which
#                   chord's VKeyHIDSource matches too (canon CLAUDE.md)
#   imprint_left    ZMK_KEYBOARD_NAME of Cyboard's imprint shield, set under
#                   SHIELD_IMPRINT_LEFT only
#   imprint_right   none: its .config has CONFIG_USB_DEVICE_PRODUCT="" (2026-10-13)
# A dongle is told by its product string as well as by its stamp (an image
# built before the stamp has no other name); a half by its stamp alone: ""
# names nothing, and "Imprint" is a prefix of "Imprint Dongle" in a payload.
DEVICES = {
    "prospector": "Prospector Dongle",
    "imprint_dongle": "Imprint Dongle",
    "imprint_left": "Imprint",
    "imprint_right": "",
}
DONGLES = ("prospector", "imprint_dongle")
HALVES = ("imprint_left", "imprint_right")

VOLUME = "/Volumes/XIAO-SENSE"
FLASHERS = r"flash-(watch|reset|impl)\.sh"  # flash-dongle.sh's guard pattern
US = "\x1f"  # plumbing field separator: a tab would collapse empty fields under IFS

UsbDevice = namedtuple("UsbDevice", "target product serial session location ports dialins manufacturer")


def ioreg(*args):
    try:
        raw = subprocess.run(["ioreg", "-a", *args], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise Failure("ioreg failed: %s" % e)
    roots = plistlib.loads(raw) if raw.strip() else []
    return roots if isinstance(roots, list) else [roots]


def children(node):
    kids = node.get("IORegistryEntryChildren", [])
    return [kids] if isinstance(kids, dict) else kids  # -t: an ancestor's child on the path is a dict


def walk(node, usb=None):
    """Each node at or below node, with the nearest IOUSBHostDevice at or above it."""
    if node.get("IOObjectClass") == "IOUSBHostDevice":
        usb = node
    yield node, usb
    for kid in children(node):
        yield from walk(kid, usb)


def target_of(node):
    """The build target an IOUSBHostDevice node is: its stamp's shield when
    that is a target, else the dongle whose product string it carries, else
    None."""
    parsed = stamp.parse_stamp(str(node.get("kUSBVendorString", "")))
    if parsed is not None and parsed[0] in DEVICES:
        return parsed[0]
    product = node.get("kUSBProductString")
    return next((name for name in DONGLES if DEVICES[name] == product), None)


def label(device):
    """How messages name a target: a dongle by its product string, a half by
    the target (the right half has no product string)."""
    return '"%s"' % DEVICES[device] if device in DONGLES else "%s half" % device[len("imprint_"):]


def usb_device(node, ports=(), dialins=()):
    return UsbDevice(
        target=target_of(node),
        product=str(node.get("kUSBProductString", "")),
        serial=str(node.get("kUSBSerialNumberString", "")),
        session=node.get("sessionID"),
        location="0x%08x" % node.get("locationID", 0),
        ports=tuple(sorted(ports)),
        dialins=tuple(sorted(dialins)),
        manufacturer=str(node.get("kUSBVendorString", "")),  # never "USB Vendor Name": macOS may turn its "-" into "_"
    )


def find(targets):
    """The USB devices that are one of the build targets, with their ports.

    The strings read are the descriptor strings (kUSBProductString,
    kUSBVendorString; "USB Product Name" and "USB Vendor Name" can be macOS's
    sanitised copies, with "-" as "_"). The IOUSB plane has no class subtrees,
    so it stays fast behind USB disks. Serial clients come with their
    ancestors (-t), so the nearest IOUSBHostDevice above a port is the device
    it belongs to.
    """
    hits = {}
    for root in ioreg("-p", "IOUSB", "-l"):
        for node, usb in walk(root):
            if node is usb and target_of(node) in targets:
                hits.setdefault(node.get("sessionID"), node)
    if not hits:
        return []
    callouts, dialins = {}, {}
    for root in ioreg("-r", "-t", "-c", "IOSerialBSDClient", "-l"):
        for node, usb in walk(root):
            if "IOCalloutDevice" in node and usb is not None:
                session = usb.get("sessionID")
                callouts.setdefault(session, set()).add(node["IOCalloutDevice"])
                if "IODialinDevice" in node:
                    dialins.setdefault(session, set()).add(node["IODialinDevice"])
    return [
        usb_device(node, callouts.get(session, ()), dialins.get(session, ()))
        for session, node in hits.items()
    ]


def zmk_devices():
    """Every USB device whose manufacturer string is ZMK's default or a stamp."""
    found = []
    for root in ioreg("-p", "IOUSB", "-l"):
        for node, usb in walk(root):
            if node is usb and str(node.get("kUSBVendorString", "")).startswith(stamp.UNSTAMPED):
                found.append(usb_device(node))
    return found


def mounted_disk(mountpoint):
    """The BSD name (diskN or diskNsM) mounted exactly at mountpoint, else None.

    df names the enclosing file system for a path that is not a mount point.
    Not diskutil: right after a mount it can answer "Could not find disk".
    """
    try:
        lines = subprocess.run(["df", "-P", mountpoint], capture_output=True, text=True).stdout.splitlines()
    except OSError:
        return None
    fields = lines[1].split(None, 5) if len(lines) > 1 else []
    if len(fields) == 6 and fields[5] == mountpoint and fields[0].startswith("/dev/"):
        return fields[0][len("/dev/"):]
    return None


def disk_owner(bsd_name):
    """The USB device that is the nearest ancestor of that IOMedia, else None."""
    for root in ioreg("-r", "-t", "-c", "IOMedia", "-l"):
        for node, usb in walk(root):
            if node.get("BSD Name") == bsd_name and usb is not None:
                return usb_device(usb)
    return None


def port_holders(device):
    """'cmd[pid]' of each process holding one of the device's port nodes."""
    paths = [p for p in device.ports + device.dialins if os.path.exists(p)]
    if not paths:
        return []
    try:
        out = subprocess.run(["lsof", "-w", "-Fpc", "--", *paths], capture_output=True, text=True).stdout
    except OSError:
        return ["(lsof unavailable)"]
    holders, pid = [], None
    for line in out.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("c") and pid is not None:
            holders.append("%s[%s]" % (line[1:], pid))
    return list(dict.fromkeys(holders))


def the_device(device):
    """The one USB device that is the target; it must have a port."""
    hits = find({device})
    if not hits:
        raise Failure("no %s on USB" % label(device))
    if len(hits) > 1:
        raise Failure("%d USB devices are the %s; leave exactly one plugged in" % (len(hits), label(device)))
    dev = hits[0]
    if not dev.ports:
        raise Failure("the %s (serial %s) has no /dev/cu.* port" % (label(device), dev.serial or "-"))
    if len(dev.ports) > 1:
        print("dongle.py: more than one port: %s" % " ".join(dev.ports), file=sys.stderr)
    return dev


def cmd_list(_args):
    devices = find(set(DEVICES))
    width = max(len(name) for name in DEVICES)
    product_width = max(len(product) for product in DEVICES.values()) + 2
    for name, product in DEVICES.items():
        head = "%-*s  %-*s" % (width, name, product_width, '"%s"' % product)
        hits = [d for d in devices if d.target == name]
        if not hits:
            print("%s  absent" % head)
        for d in hits:
            ids = "location=%s serial=%s" % (d.location, d.serial or "-")
            if not d.ports:
                print("%s  on USB, no /dev/cu.* port  %s" % (head, ids))
                continue
            holders = port_holders(d)
            held = "held by " + ", ".join(holders) if holders else "port free"
            print("%s  %s  %s  %s" % (head, " ".join(d.ports), ids, held))
    volumes = sorted(v for v in glob.glob("/Volumes/*") if os.path.isfile(os.path.join(v, "INFO_UF2.TXT")))
    if VOLUME not in volumes:
        print("%s  %s" % (VOLUME, "exists without INFO_UF2.TXT" if os.path.exists(VOLUME) else "not mounted"))
    for volume in volumes:
        disk = mounted_disk(volume)
        owner = disk_owner(disk) if disk else None
        if owner is None:
            where = "no USB device found for it"
        else:
            where = "USB location %s: %s serial=%s" % (owner.location, owner.product or "(no product string)", owner.serial or "-")
        print("%s  UF2 bootloader on %s, %s" % (volume, disk or "(not a mount point)", where))
    try:
        running = subprocess.run(["pgrep", "-fl", FLASHERS], capture_output=True, text=True).stdout.strip()
    except OSError:
        running = "(pgrep unavailable)"
    print("flashers  %s" % (running.replace("\n", "; ") if running else "none running"))
    return 0


def cmd_port(args):
    print(the_device(args.device).ports[0])
    return 0


def cmd_find(args):
    for dev in find({args.device}):
        print(US.join([dev.serial, str(dev.session), dev.location, " ".join(dev.ports), dev.manufacturer]))
    return 0


def cmd_at(args):
    try:
        location = int(args.location, 16)
    except ValueError:
        raise Failure("not a USB location: %r (0x02114000, as find prints it)" % args.location, 2)
    for root in ioreg("-p", "IOUSB", "-l"):
        for node, usb in walk(root):
            if node is usb and node.get("locationID") == location:
                dev = usb_device(node)
                print(US.join([dev.product, dev.serial, str(dev.session), dev.manufacturer]))
    return 0


def cmd_owner(args):
    disk = mounted_disk(args.mountpoint)
    if disk is None:
        raise Failure("%s is not a mount point" % args.mountpoint)
    owner = disk_owner(disk)
    fields = [owner.product, owner.serial, str(owner.session), owner.location] if owner else ["", "", "", ""]
    print(US.join([disk] + fields))
    return 0
