# Which build target a UF2 image is for, read from its payload: dongle.py's
# image command, which flash-dongle.sh asks before it touches a device.

import hashlib
import re
import struct

import stamp
from failure import Failure
from usb_devices import DEVICES, DONGLES, HALVES, US

# Zephyr's device name for config/cdc_acm_port.dtsi's node, in a halves image's
# payload exactly when the image has the port and, with it, the 1200 baud entry
# (both come from that dtsi and the halves' confs): a halves image of #263
# (2026-10-19) or older carries the stamp but neither, and would strand the
# next flash. Nothing like it tells the dongles' images apart: their board's
# board_cdc_acm_uart holds the same string in every image.
HALVES_PORT_MARK = b"cdc_acm_uart"
STAMP_IN_IMAGE = re.compile(rb"ZMK Project \(canon [ -~]*?\)")  # the manufacturer string, ASCII in the UF2 payload


def uf2_payload(data):
    """The blocks' payloads joined in target-address order, None for no UF2.

    Joined, a string that straddles two blocks still matches. Raises Failure
    for an incomplete UF2: every block must carry the file's block count and
    the block numbers 0..N-1 in order. Bootloader 0.6.1 writes each block over
    the app as it arrives and resets only once numBlocks blocks came in, so a
    cut-short copy or download would leave the dongle in its bootloader with a
    half-written app.
    """
    if not data or len(data) % 512:
        return None
    total = len(data) // 512
    chunks = {}
    for i in range(total):
        off = i * 512
        magic0, magic1, _flags, addr, size, block_no, num_blocks = struct.unpack_from("<7I", data, off)
        (magic_end,) = struct.unpack_from("<I", data, off + 508)
        if (magic0, magic1, magic_end) != (0x0A324655, 0x9E5D5157, 0x0AB16F30) or size > 476:
            return None
        if (block_no, num_blocks) != (i, total):
            raise Failure("an incomplete UF2: the file holds %d blocks, but block %d says %d of %d "
                          "(a cut-short copy or download)" % (total, i, block_no, num_blocks), 2)
        chunks[addr] = data[off + 32:off + 32 + size]
    return b"".join(chunks[a] for a in sorted(chunks))


def cmd_image(args):
    # Messages leave out the path: flash-dongle.sh passes a snapshot and names
    # the image itself.
    try:
        with open(args.uf2, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Failure("cannot read the image: %s" % (e.strerror or e), 2)
    payload = uf2_payload(data)
    if payload is None:
        raise Failure("not a UF2 file", 2)
    stamped = STAMP_IN_IMAGE.search(payload)
    stamp_text = stamped.group(0).decode("ascii") if stamped else ""
    parsed = stamp.parse_stamp(stamp_text)
    if stamped and parsed is None:
        raise Failure("the image's manufacturer string %s is no stamp this stamp.py parses (another "
                      "ALGORITHM, or not canon's)" % stamp_text)
    named = [name for name in DONGLES if DEVICES[name].encode() in payload]
    if parsed is not None:
        device = parsed[0]
        if device not in DEVICES:
            raise Failure("the image's stamp names %s, which is no build target this dongle.py knows" % device)
        if named and named != [device]:
            raise Failure("the image's stamp names %s, but its payload holds the USB product string of %s"
                          % (device, ", ".join('"%s"' % DEVICES[name] for name in named)))
    elif len(named) == 1:
        device = named[0]
    elif named:
        raise Failure("the image holds more than one dongle's USB product string: %s"
                      % ", ".join('"%s"' % DEVICES[name] for name in named))
    else:
        raise Failure("the image carries no firmware stamp and no dongle's USB product string (%s): a halves "
                      "image built before the stamp, the Prospector Dongle's USB power-only one or another "
                      "board's" % ", ".join('"%s"' % DEVICES[name] for name in DONGLES))
    if device in HALVES and HALVES_PORT_MARK not in payload:
        raise Failure("the %s image lacks the CDC ACM port (built from #263 of 2026-10-19 or older, before "
                      "config/cdc_acm_port.dtsi), so it has no 1200 baud entry and the next flash would need a "
                      "double-tap; flash-watch.sh takes it" % device)
    print(US.join([device, DEVICES[device], hashlib.sha256(data).hexdigest(), stamp_text]))
    return 0
