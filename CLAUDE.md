# CLAUDE.md

Claude Code notes: what breaks, and how to build, flash and read the devices. Usage:
[README.md](README.md). English only, per the fleet's
[doc-consistency policy](https://github.com/akira-toriyama/.github/blob/main/docs/doc-consistency-policy.md).

## What this repository is

- The ZMK user-config, at the repository root, of the **Cyboard Imprint** (board `assimilator-bt`,
  shields `imprint_left` / `imprint_right`, from Cyboard's `zmk-keyboards`) and its split central,
  the **Imprint Dongle** (ZMK's `xiao_ble/nrf52840/zmk`, Cyboard's shield `imprint_dongle`).
- The companion **Prospector Dongle** (`xiao_ble/nrf52840/zmk`, shield `prospector` of the own
  module [zmk-vfx-beacon](https://github.com/akira-toriyama/zmk-vfx-beacon), documented there) shows both
  halves' battery from the Imprint Dongle's status advertisement, under a sprite (its back view
  while the advertisement reports a modifier held). It scans
  passively for that, and since zmk-vfx-beacon's sprite receiver (`CONFIG_BEACON_SPRITE_RECEIVE`, the
  shield's default) it also advertises connectably as `Prospector Dongle` so that the sprite sender
  (zmk-vfx-beacon's `tools/sprite-sender`, run once a day by a LaunchAgent in dotfiles, config and state
  in dotfiles-private; the glossary) can write a sprite pack into its sprite room
  (2026-10-12; daily on hardware since 2026-10-13); it never pairs (`CONFIG_ZMK_BLE=n`). On USB it is
  one CDC ACM port, product `Prospector Dongle`, no HID (2026-09-26). Its screen turns off after five minutes without
  a key press (`CONFIG_BEACON_SCREEN_OFF_AFTER_S`, default 300; seen with 20 s on 2026-10-04).
- [chord](https://github.com/akira-toriyama/chord) (separate repository), the macOS host bridge,
  reads the Imprint Dongle's vendor HID reports (`&vkey` 0x20, split battery 0x21).
- Low dependency: Python is stdlib only and runs on macOS's `/usr/bin/python3` (3.9: no `match`, no
  `X | Y` unions); the rest is shell; no Node or heavy toolchains. Tasks: the furrow board in
  [akira-toriyama/projects](https://github.com/akira-toriyama/projects).
- [docs/glossary.md](docs/glossary.md) is binding: canonical names only, never a `Don't call it:`
  synonym; a new or renamed term lands in the same PR as the code (devices: Cyboard Imprint,
  Imprint Dongle, Prospector Dongle; never "XIAO" or "Canon Dongle").

## Where to look

- `config/`: `imprint.keymap` (includes `behavior_macros.h` and the keymap-side `*.dtsi`; the halves' overlays include `lantern_rail.dtsi`, `cdc_acm_port.dtsi` and `lantern_keys.dtsi`), `west.yml`, the generated `vkey-aliases.toml`,
  `imprint.json` (keymap-drawer's physical layout), and confs and overlays per shield: ZMK merges the
  `.conf` of every shield-name prefix (`imprint.conf` serves all three imprint targets) but takes only
  the first matching overlay: a `config/imprint.overlay` would silently replace `imprint_left.overlay`
  (`app/boards/post_boards_shields.cmake`). [build.yaml](build.yaml): the only list of build targets.
  `patches/zmk/`, `patches/zephyr/`: applied before every build; their READMEs give reasons and PRs.
- `scripts/`: each header documents its flags and contracts; `flash-impl.sh` is the body of
  `flash-watch.sh` / `flash-reset.sh`. `dongle.py` parses the arguments, and the code of each command
  is in a file beside it (its header lists them). Build, Debugging and Invariants below place every
  other script. The tests (`test_*.py`) need no device: `python3 -m unittest discover -s scripts`
  (CI: `tools-test.yml`, on macOS's `/usr/bin/python3` and on Ubuntu).
- `tests/keymap/`: the keymap test (Build, below).
- [docs/recovery.md](docs/recovery.md): pairing recovery, new-unit provisioning. The glossary also
  builds the glossary site (`glossary.yml`): keep its entry format. [assets/README.md](assets/README.md):
  the sprite files. `keymap_drawer.config.yaml` configures keymap-drawer (output: `keymap-drawer/`).

## Build

- `./scripts/build-zmk.sh [all | imprint | <shield> | <board>:<shield>]... [flags]` (Docker; no
  target = all, `imprint` = build.yaml's `imprint*` shields). Flags (its header): `--update` (west
  update; otherwise zmk@main and the branches stay at the cached commits), `--clean`, `--reset`
  (`CONFIG_ZMK_SETTINGS_RESET_ON_START=y`: wipes settings and bonds at every boot), `--logging`,
  `--kconfig CONFIG_X=V`, `--tag <name>`, `--module <dir>` (a local tree of an own module in place
  of its pin, or of one not pinned yet; repeatable), `--sprite`, `--sender-config`.
- One local build at a time on this Mac: `build-zmk.sh` and both modules' `build.sh` take turns on
  `~/.cache/zmk-docker-build.lock`, in whichever checkout and `ZMK_WS`. A run that finds another one
  building names it on stderr (`waiting for the build of <checkout> (pid …, since …)`), waits, then
  reads its inputs anew and builds, so no `docker ps` first. A container started any other way
  takes no turn. The workspace has a lock of its own, `$ZMK_WS/.lock`: a build stops (exit 1) while
  a `--clean` or a `stamp.py` holds it, and `stamp.py digest` and `dongle.py check` wait for it only
  to fetch a pin the clone lacks.
- Images: `firmware/<shield>[-sprite][-logging][-kconfig][-<module>…][_RESET][-<tag>].uf2`
  (`-<module>` is the name without `zmk-vfx-` or `zmk-`: `-beacon`, `-lantern`, in name order); a bare
  `<shield>.uf2` / `<shield>_RESET.uf2` (what flash-watch.sh, flash-reset.sh and `flash-dongle.sh
  <device>` take) is always a pinned build. West topdir `~/.cache/zmk-canon/cfgrepo` (each run syncs
  `config/`, `patches/`, `scripts/`, `build.yaml` into it); per image, `build/<image name>/` keeps
  `build.log` (FLASH/RAM at its end) and `zephyr/{.config,zephyr.dts,zmk.map,zmk.elf}` (macOS's
  `nm -S -n` and `objdump -d --disassemble-symbols=<function>` read the elf, no container).
- Every image carries the firmware stamp (Invariants): `zmk-west.sh build` sets
  `CONFIG_USB_DEVICE_MANUFACTURER` from `scripts/stamp.py stamp` and runs `stamp.py verify` after
  the build, which fails the run when `config/` files the build read and the stamp's table differ
  or `.config` lacks the stamp (Zephyr only warns about a value that does not take); its line
  `=== STAMP <image>: ZMK Project (canon <shield> <12 hex><variant>) (N config files, M patches)`
  ends `build.log`. `python3 scripts/stamp.py digest <shield> [--ref origin/main] [--files]`
  prints the digest and table by hand.
- Never edit the cached clone of an own module (`modules/zmk-vfx-beacon`, `modules/zmk-vfx-lantern`: the
  projects `python3 scripts/stamp.py pins` lists): every build checks each out at its pin (one a
  `--module` replaces too: the stamp takes the pin's tree id from the clone) and stops on local
  changes, so a pin bump needs no `--update`. A `--module` image on a device lasts only until the
  next pinned flash, which any session does after a merge: bump the pin here in the same sitting
  as the module's merge (2026-10-26: #278's session flashed main's `prospector.uf2` over
  zmk-vfx-beacon#45's worktree build while the pin still predated that merge, and the screen could
  not draw what the sprite room held until the pin bump).
  `zmk-west.sh update` takes the patches off first (west refuses to move a patched
  file); `patch` skips applied ones and fails on a stale one; a changed patch file needs the cached
  tree reset once ([patches/zmk/README.md](patches/zmk/README.md)). An update that was cut off runs
  again in the next build (`cfgrepo/.west-update-started`). Work that adds, changes or drops a patch
  builds in a workspace of its own (`ZMK_WS=<dir>`, `cfgrepo` copied with `cp -Rc` but for `build/`):
  a patch applied to the shared tree stays in the next build of a checkout that does not have it.
- CI: `build.yml` (PRs, by hand, Mondays for zmk@main breaks) and `release.yml` (every push to main,
  main's only build) call the local reusable `zmk-build.yml`, not ZMK's `build-user-config.yml`,
  which applies no patches (`&vkey` would not resolve) and could run only at a SHA (fleet zizmor
  policy). Keep the job id `build` and the job name: they form the required checks
  `build / Build (<board>, <shield>)`. On a PR to main that changes no file the build reads, these jobs pass
  with their steps skipped: `scripts/build-scope.sh` lists the files that no build reads (its header;
  its table test: `tests/build-scope.test.sh`), and a file it does not list builds. Release: a push
  to main that moves the version upserts a rolling draft (`release.yml`) with the `ASSETS`
  allowlist's images, tagged when published by hand; a new build.yaml target joins `ASSETS`, or the
  draft job fails. On a PR the build jobs also build the base's image and compare: the summary and
  the log say, per image, identical, identical apart from the firmware stamp, or how far FLASH and
  RAM moved. That is the check that a comment or a refactoring leaves the image alone, in place of
  two local builds.
  A script, workflow or action that the build comes to call leaves `unread()`'s list in the same PR.
- The keymap test (`keymap-test.yml`, `tests/keymap/`): ZMK's `native_sim` build of
  `config/imprint.keymap` plays the presses `native_sim.keymap` lists and compares the log lines
  `events.patterns` picks with `keycode_events.snapshot`. It runs when `config/`, `patches/`,
  `tests/keymap/`, `scripts/zmk-west.sh` or the workflow changes, and weekly; so filtered, it is no
  required check. After an intended keymap change, take `keycode_events.log` from the red run's
  artifact `keymap-test-logs` as the new snapshot, once its diff reads as the change meant. A red run
  after a pin or ZMK bump is either a change of behaviour or one of the wording of ZMK's debug log:
  the diff tells which. It does not see the trackballs, the LEDs, the split and BLE, or what the USB
  reports hold (vkey's hidden Ctrl and Alt show only as `mask mods`). Running it in Docker on the Mac
  is unverified.

## Debugging and device operations

| Goal | Command | Healthy result |
| --- | --- | --- |
| Images | `./scripts/build-zmk.sh <targets> [--logging]` | `images:` lines `firmware/<name>.uf2  <12 hex>  FLASH … RAM …`, then `revisions: zmk …, zmk-keyboards …, zmk-vfx-beacon <hash> (pin), zmk-vfx-lantern <hash> (pin)` (a `--module` tree: `<dir> @ <describe> (--module)`) |
| Flash any one device on USB, no double-tap | `./scripts/flash-dongle.sh <prospector \| imprint_dongle \| imprint_left \| imprint_right \| image.uf2>` (`--dry-run` checks only, `--wait N` for a dongle a KVM switch hid, `--reset` for `*_RESET*`; a half only over a data cable while USB powers it, both halves may stay plugged in) | last line `[HH:MM:SS] DONE <device> serial=… <image> sha256=<the build summary's 12 hex>`, exit 0; then the display, both halves typing, or the flashed half typing and lit (re-enumeration does not show which image booted). `TIMES` counts each field from the 1200 baud touch; the Imprint Dongle's phases took mount 2.2-2.6 s, copy 9.5-12.2 s, re-enumeration 0.7-1.3 s (2026-09-27, t-eray, #222); a half's: mount 2.6-2.9 s, volume gone 4.0-4.3 s (an unchanged image), back with its port 5.0-5.3 s (2026-10-19, t-y6dz, two runs per half) |
| Flash the halves and the Imprint Dongle by double-tap (the first image with the 1200 baud entry, a `_RESET` flow, a failed run) | `./scripts/flash-watch.sh` or `./scripts/flash-reset.sh` (`--yes` skips the prompt), then double-tap one device at a time, the left half before the right (the mount order decides which is which); after a reset build, the order of [docs/recovery.md](docs/recovery.md) B (from source, not yet run on hardware) | `[HH:MM:SS] ALL DONE: left + right + dongle` (flash-reset.sh adds ` (NVS wiped)`), exit 0 |
| Find canon's devices | `python3 scripts/dongle.py list` | each of the four targets with its `/dev/cu.*` port, `location=… serial=…`, `port free` (a half by its stamp: the right half's product string is empty); `/Volumes/XIAO-SENSE  not mounted`; `flashers  none running` |
| Is the firmware on USB what origin/main builds? | `python3 scripts/dongle.py check [--json]` (after `git fetch`; opens no port) | one line per device and absent target: `imprint_dongle  current  stamp=<12 hex>  main=<12 hex>  serial=…  product="Imprint Dongle"`; exit 0 when every device is `current` (absent targets count as fine), 1 for `behind` (`since=<commits>`), `off-main`, `debug` (`inputs=current\|behind\|off-main`), `unstamped`; 3 when the digests could not be computed |
| See the Prospector Dongle's screen, dark or lit | `python3 scripts/dongle.py shot --out <scratch>/shot.png` (never inside a git work tree; refuses while a log reader holds the port), then Read the PNG | stdout the PNG's path, stderr `dongle.py shot: 280x240 in N bands, CRC-32 ok, …` |
| Pick or ask the halves' effect (the pick) | `python3 scripts/dongle.py effect [--wait N] [<name> …] [RRGGBB]` (`thin-ring`, `disc`, `stain`, `cross-ring`, `beams`, `water`, `dart`, `heatmap`, `layer-keys`, one or more, then one colour at most; none = ask; `--daily` in place of them = the effect of the day, the eight press effects in that order at the local date's ordinal modulo eight, no colour; the same refusals and `--wait` as palette, below) | stdout `effect ok` and the names, then the colour when one was given (pick; `--daily` first says on stderr `the effect of <date> is <name> (day <ordinal>, <i> of the 8 in the round)`) or `effect <names> [RRGGBB]` / `effect none` (ask; `none` until the Mac's first pick, the halves then drawing the crossing ring), exit 0; the next key on a lit half draws the picked effect (`layer-keys`: a held Number, Symbol 1, Symbol 2 or Function layer lights its keys, all on the right half; a held Vkey layer fifteen on each half; an arrow layer or a key alone nothing), every effect in that one colour while one is set (the stain's dye too) and in the palette's colours without; a logging image: `effect: <mask> rrggbb stored` on a half, `effect: pick <mask> rrggbb from …` and `effect: resent to half N` on the dongle (`<mask>` the pick's bits in eight hex digits, `00000100` for `layer-keys`; `rrggbb` is `000000` without a colour) |
| Pick or ask the halves' intro (the boot light's show) | `python3 scripts/dongle.py intro [--wait N] [<name>]` (`bands`, `star-waves`, one; none = ask; the same refusals and `--wait` as palette, below) | stdout `intro ok` and the name (pick) or `intro <name>` / `intro none` (ask; `none` until the Mac's first pick, the halves then playing the star waves), exit 0; the next boot light on a half (a cable plugged in, or a boot) plays the picked intro: the bands a second, the star waves ten; a logging image: `intro: 0000000X stored` on a half, `intro: pick 0000000X from …` and `intro: resent to half N` on the dongle |
| Pick or ask the tempo (the effects faster the faster you type) | `python3 scripts/dongle.py tempo [--wait N] [on \| off]` (none = ask; the same refusals and `--wait` as palette, below) | stdout `tempo ok on` / `tempo ok off` (pick) or `tempo on` / `tempo off` / `tempo none` (ask; `none` until the Mac's first pick, the halves then running it), exit 0; on, the next thin ring, disc, stain's ring, crossing ring, beams, water or dart run up to twice as fast while the user types eight a second; a logging image: `tempo: 0000000X stored` on a half, `tempo: pick 0000000X from …` and `tempo: resent to half N` on the dongle |
| Set or ask the halves' LED colour (the palette) | `python3 scripts/dongle.py palette [--wait N] [RRGGBB …]` (one to six colours = slots 0…, none = ask; refuses while a log reader holds the port; no Imprint Dongle on USB = exit 1, and no retry unless `--wait N` polls for it first, every 0.5 s, and asks again while it answers `not ready`: a KVM switch hides it, and may have rebooted it) | stdout `palette ok` and the six `RRGGBB` (set) or `palette RRGGBB …` / `palette none` (ask; `none` also from a device flashed across the four-to-six-slot change, until the next set), exit 0; with `--wait` also stderr `dongle.py: waited N s for the "Imprint Dongle"` and, while a rebooted dongle's settings load, `palette error: not ready …; asking again`; the next effect on a lit half takes the new colours; a logging image: `slots 0-1 … stored` on a half, `N colour(s) from …` and `resent to half N` on the dongle |

- **`ERROR … no bootloader volume` or `went away before the copy` once: stop; no other keyboard
  device is tried.** flash-dongle.sh enforces it with a latch (`~/.cache/zmk-canon/flash-dongle.latch`,
  its header, which lists the other runs that set it: a copy that hung, a volume that stayed
  mounted): after such a run it refuses the Imprint Dongle and the halves, `--dry-run` included,
  until a run ends in `DONE` (the Prospector Dongle is the canary: no keyboard) or the Mac reboots.
  The device sits in its bootloader and types nothing (the Imprint Dongle: the whole keyboard, so
  the user cannot even type an instruction) until replugged. On 2026-10-19 six runs in a row failed
  this way (the Imprint Dongle and the left half twice each, the Prospector Dongle twice, two
  sessions) after the LG monitor's hub (USB location `0x0211x000`, both dongles and the halves) had
  re-enumerated three times (18:25-19:04, a KVM switch?), while six runs through the same hub
  earlier that day had passed: `/usr/bin/log show --info --debug --predicate 'sender ==
  "IOUSBMassStorageDriver"'` (zsh's builtin `log` prints nothing) showed the bootloader's first
  WRITE failing on its bulk OUT endpoint 0x03 with `0xe00002ed` (not responding) five times about
  0.4 s apart, macOS resetting the device each time and then terminating the driver, the bootloader
  re-enumerating without it; READ and the CDC port kept working, and Chrome's user client was not
  it (its open fails the same way during a good run). A reboot of the Mac cleared it (23:32; the
  Prospector Dongle at 23:36 with no WRITE timeout in the log, then the Imprint Dongle, through the
  same hub). **The state lies with the monitor hub's 4-port downstream hub (`0x1a40/0101`, a
  single-TT hub, `bDeviceProtocol` 1, that every canon device hangs off at 12 Mbps; at
  `0x02110000` until 2026-10-21, at `0x02120000` since, t-skdt), in the hub or in the Mac's
  handling of it, not measured which: unplugging that hub from the monitor and plugging it back
  cleared it once, and a reboot of the Mac each of the four times it was tried (2026-10-19, 10-20
  and 10-21, t-skdt; 2026-11-16, t-xe2q)** (2026-10-20, t-v31c): three more runs had failed the same way
  at 09:26-09:49 on port 4 after the monitor's hub had reconnected at 09:12-09:16, the evening's
  on ports 1 and 3 that passed at other times, and the same device, cable, port and image had
  failed at 23:08 and passed at 23:36; the host's re-enumeration of the hub (a bus reset, the hub
  powered throughout) and a replug of the device did not clear it, 26 s without power at 10:27
  did (Prospector Dongle `DONE` at 10:29 and 10:31 on port 4, the write's only log line the normal
  `0xe0005000 (pipe stalled)` at its reboot). That afternoon it did not (t-gsm2): after runs failed
  at 14:52-14:58, the hub went without power for about 11 s and then about 20 s, the Prospector
  Dongle failed the same way after each, and a reboot of the Mac cleared it (`DONE` at 15:07).
  Nor on 2026-10-21: the hub came back at another port of the monitor's hub (`0x0212xxxx`; the
  record infers a replug of unknown length) and the Prospector Dongle failed again before the
  reboot (t-skdt). Whether a longer time without power is what the hub needs, and what puts it
  into the state, is open: by the morning of 2026-10-20, three of four reconnections of the
  monitor's hub (a KVM switch) had been followed by it (t-v31c); that afternoon it came with no
  switch, after a run had passed at 14:42 (t-gsm2); and on 2026-10-21 runs passed after each of
  three reconnections (t-skdt). On 2026-11-16 two Prospector Dongle runs failed (15:05, the volume
  gone before the copy; 15:10, gone 3 s into it and no port within 30 s, the log's five resets and
  the driver terminated), whether the hub was replugged between them is not recorded, and after
  the reboot both dongles flashed (15:36, 15:38; t-xe2q).
  Recovery: replug the stranded device, unplug the 4-port hub at the monitor for 30 s or more and
  plug it back, one Prospector Dongle run; if that fails the same way, reboot the Mac and run the
  Prospector Dongle again; then the keyboard devices. The devices stay on that hub (the external
  drives sit on the Mac's own ports, the Imprint devices on the monitor: the layout is fixed).
- **A test never runs the sprite sender's `daily` without `--dry-run`, nor `send`**: any build on this
  Mac, a bare `swift build` in a scratch copy too, reaches the real Prospector Dongle over BLE, and the
  sprite room keeps no copy of what it overwrites; a replug or a flash does not bring it back
  (2026-11-05, e-ehzy: a review's scripts overwrote it four times, each sure its run stopped before
  the send). A brief for an agent says so in words. To see the path past `--dry-run`, stub `Sender` in
  a copy and check that the stub took. `report` only reads.
- An unchanged image copies in about 3 s, not 24 s (Prospector Dongle, bootloader 0.6.1, 2026-09-26:
  it skips matching pages, `src/flash_nrf5x.c`, and finishes only once every block has arrived,
  `src/usb/msc_uf2.c`): not a truncated copy.
- `python3 scripts/dongle.py log prospector imprint_dongle --seconds N [--grep RE] [--out FILE]`:
  lines `MM-DD HH:MM:SS.mmm <device>`, a bar, the text; exit 0 at the deadline, 1 if a device never
  appeared; 115200 only; follows a dongle through a reboot (start it before a flash for the boot
  log); drops key-event lines unless `--raw`. ZMK logs there only in a `--logging` image (a 4 KiB
  CDC ring keeps the boot log; ZMK at INFO); zmk-vfx-beacon's CLAUDE.md explains its periodic lines.
  Never write log output into a repository, nor paste `--raw` lines anywhere: they carry keystrokes.
- Split battery and connection lines are ZMK DEBUG: build `imprint_dongle --logging --kconfig
  CONFIG_ZMK_LOGGING_MINIMAL=n`, flash `firmware/imprint_dongle-logging-kconfig.uf2`, read with
  `--grep '(?i)battery level|connected'`. DEBUG overflows the boot log and logs keycodes:
  power-cycle a half to see a connect; flash the product image back afterwards. A plain `--logging`
  image shows levels only in zmk-vfx-beacon's minute line (`--grep 'battery [0-9]+/[0-9]+'`).

## Invariants

- **The west manifest is [config/west.yml](config/west.yml), with the repository root as topdir**,
  so never `west init` / `west update` in the repository: the work tree would take clones of zmk,
  zephyr and every module (build-zmk.sh builds in its workspace copy). Besides ZMK it lists three
  modules (zmk-keyboards' imported manifest adds `zmk-pmw3610-driver`):
  - **Cyboard `zmk-keyboards` at branch `zephyr-4.1`, never `main`**: since 2026-07-07 `main` pins ZMK
    `v0.3.0` with the HWv1 `assimilator-bt` (`boards/arm/`), which fails against zmk@main with
    `Kconfig/soc/Kconfig.defconfig not found` on the two assimilator-bt targets (a partial red, first
    in CI on 2026-07-11, while canon's then-local `imprint_dongle` shield stayed green). The HWv2
    board is on `zephyr-4.1`, as Cyboard's own west.yml says; kept 2026-07-30 (t-wz4k).
  - **Own `zmk-vfx-beacon`, pinned by commit SHA** so that canon takes a change without a zmk-vfx-beacon
    release (2026-09-26, t-5gxp): the `prospector` shield and the Imprint Dongle's status
    broadcaster (payload: its `src/status_payload.h`). Bump the SHA by hand after a merge there.
  - **Own `zmk-vfx-lantern`, pinned by commit SHA the same way** (2026-10-19, t-26y4): the halves' key
    LEDs, lit only while USB powers the half and it is in use, and the boot light; the LED rail is
    its (the invariant below). Bump the SHA by hand after a merge there.
    - What the LEDs show is the user's pick on hardware (t-skdt, t-5v1f, t-6ttk, t-5hqx;
      `config/imprint_left.conf` carries the lines and says why, `imprint_right.conf` the same
      lines): no picture, every key black while lit (`CONFIG_LANTERN_NO_PICTURE`, the countdown off
      with it, `CONFIG_LANTERN_COUNTDOWN=n`); an intro as the boot light and at every cable plugged
      in, two built into the image (the glossary: intro): the bands, a second of the palette's bands
      (`CONFIG_LANTERN_INTRO_BANDS`), and the star waves (ten seconds in red, blue and green only,
      never white, from the outer keys to the thumbs and back, `CONFIG_LANTERN_INTRO_STAR_WAVES`;
      the glossary: star waves); and after a key press, or while a layer is held, the effect (the
      glossary: effect, thin ring, disc, stain, crossing ring, beams, water, dart, heatmap, layer
      keys), nine built into the image (`CONFIG_LANTERN_THIN_RING`, `CONFIG_LANTERN_DISC`,
      `CONFIG_LANTERN_STAIN`, `CONFIG_LANTERN_CROSS_RING`, `CONFIG_LANTERN_BEAMS`,
      `CONFIG_LANTERN_WATER`, `CONFIG_LANTERN_DART`, `CONFIG_LANTERN_HEATMAP`,
      `CONFIG_LANTERN_LAYER_KEYS`), with the tempo (`CONFIG_LANTERN_TEMPO`; the glossary: tempo):
      the effects that grow with a press's age (the thin ring, the disc, the stain's ring, the
      crossing ring, the beams, the water, the dart) run up to twice their speed at eight presses a
      second over the last two seconds, both halves' presses counted, eased so that no ring jumps;
      the heatmap and the layer keys keep their own time. The countdown (the glossary) and the
      other pictures (the bands, the solid, the gradient, the scatter) stay in the module for a
      trial image (`--kconfig`); `CONFIG_LANTERN_BRIGHTNESS` (the module's default, 16 %) sets the
      frame's cap, under which an effect draws at full brightness.
    - The picks say which intro plays, which effects draw and whether the tempo runs, one
      mechanism in the module (`src/pick.c`), a word and a behavior each:
      `python3 scripts/dongle.py <word> …` hands the Imprint Dongle a line on its CDC ACM port
      (`<word>` alone asks; the replies `<word> ok …`, `<word> …`, `<word> none`,
      `<word> error: …`), the dongle stores the pick in NVS (`lantern/<word>/mask`) and forwards it
      to both halves through the behavior node `<word>` of `config/imprint_behaviors.dtsi` (one
      invocation, param1 = a mask of the module's bits for the word), and each half stores it and
      follows what it picks among what the half builds; until the Mac's first pick, or when the
      stored pick names nothing the half builds, the default below. The names and bits are the
      module's table for the word and the list of the same names, in the table's order, in
      `scripts/lantern_line.py`: a new name lands in both, with its conf line and its glossary entry,
      in one PR.
      - `effect` (`thin-ring`, `disc`, `stain`, `cross-ring`, `beams`, `water`, `dart`, `heatmap`,
        `layer-keys`: the module's `LANTERN_EFFECT_LIST`, its `src/effect.h`, each line an entry
        defined in a file under its `src/effects/`, the stain's in the thin ring's, and `EFFECTS`):
        one or more names, one at a time today, two or more drawing
        together, then a colour, one at most (t-rgp5): every picked effect then draws in that one
        colour, the stain's dye too, in place of the colour sources below, and a pick without one
        returns to them; the reply gives the colour last when one is set, the NVS value holds the
        mask and then the colour, and param2 is the colour (`0xRRGGBB`, 0 for the effects' own
        colours). Default: the crossing ring, the user's highest mark
        (`CONFIG_LANTERN_EFFECT_DEFAULT_CROSS_RING`, the module's choice `LANTERN_EFFECT_DEFAULT`;
        its colour `CONFIG_LANTERN_EFFECT_COLOUR`, left at 0 = the palette's). Bits 7 and 9 are no
        effect's, so `layer-keys` is bit 8, mask `0x100`, and `heatmap` bit 10, `0x400`, the line
        above the layer keys, which stay the table's last line. The colour on hardware 2026-10-27
        (t-rgp5, the pinned images of zmk-vfx-lantern 3b6c21e on all three): `effect stain FF0000` dyed
        red on a half, `effect stain` returned it to the palette's colours, and the dongle's stored
        pick survived the flash from the image before the colour (`effect dart` answered before and
        after, the four-byte mask read with the colour 0).
      - `intro` (`bands`, `star-waves`: the module's `LANTERN_INTRO_LIST`, its `src/intro.h`, and
        `INTROS`; t-qvgv):
        one name, played at a half's next boot light (boot, or a cable plugged in). Default: the
        star waves (`CONFIG_LANTERN_INTRO_DEFAULT_STAR_WAVES`).
      - `tempo` (`on` bit 0, `off` bit 1: the module's `LANTERN_TEMPO_LIST`, its `src/tempo.h`,
        and `TEMPOS`; t-6ttk, 2026-11-02): one state, followed at a half's next frame. Default: the tempo runs (the
        module's `CONFIG_LANTERN_TEMPO_DEFAULT`, y). On hardware 2026-11-02 (trial images of
        zmk-vfx-lantern 4d95faf on both halves, the dongle unchanged, the pick cross-ring): the user's
        OK on sight; the pick is on hardware from the pin bump.
      - The module also lets a split central's keymap bind `&effect <mask> <colour>`, its node
        `effect_next` (the next effect in turn), `&intro` or `&tempo`, for a keyboard without a
        host: canon's keymap binds none of them, the Mac picks (t-5hqx),
        `config/imprint_behaviors.dtsi` declares no `effect_next` node (so
        `CONFIG_LANTERN_EFFECT_NEXT` stays out of the dongle's `.config`), and none is verified on
        hardware.
    - The colours are the palette (the glossary; t-k9e9; six slots since t-0967): six colours
      `python3 scripts/dongle.py palette RRGGBB…` hands the Imprint Dongle the same way (`palette`
      alone asks; the replies `palette ok …`, `palette …`, `palette none`, `palette error: …`); the
      dongle stores them in NVS (`lantern/palette/colours`) and forwards them through the behavior
      node `palette`. The crossing ring's and the beams' colour is the pressed key's band
      (`config/lantern_keys.dtsi` slots: 0..4 left to right in five bands across both halves, which
      show nowhere else now but in the bands intro), the water's the palette's first colour on a
      crest and its last in a trough, the dart's the palette from its first colour at the pressed
      key to its last a board's width on (the glossary's palette entry has every effect's). Every
      device, the dongle too, ignores a stored palette of another slot count (an image from before
      t-0967) at load, so the dongle answers `palette none` until the Mac sends again. The daily
      palette (t-0967): the five colours of the sprite GIF the sprite sender last sent, from
      zmk-vfx-beacon's `sprite-sender colours`, which the LaunchAgent in dotfiles hands to
      `dongle.py palette --wait 600` after each successful swap (since 2026-10-21; the values are
      GIF-derived: never in a commit, PR or doc, the Privacy section). The daily effect (t-2d9r):
      `dongle.py effect --daily`, the fourth stage of the same run, after the palette, picks the
      press effect of the day without a colour (`DAILY_EFFECTS` in `scripts/lantern_line.py`, `EFFECTS`
      without `layer-keys`, at the local date's `toordinal()` modulo their count: no state file,
      the same name on any machine on the same date; the layer keys never join the round, since
      alone they light nothing for a press, t-gwsw's layering), so the halves draw a new effect
      each morning in the day's palette; a stored pick of the layer keys is replaced by it. A new
      press effect joins the round by joining `EFFECTS`.
    - ZMK's split transport names a behavior by its node name, so `palette`, `hit`, `layer`,
      `effect`, `intro` and `tempo` are the same nodes on all three imprint targets (the keymap's
      behaviors), and the dongle builds the module's palette, picks, hit and layer sides (the
      Prospector Dongle none of the module). The dongle resends the palette and the picks a second
      after each battery report of a half, the first of which follows every reconnection (ZMK
      4dd95d78 raises no central-side connection event), so a half that was away gets them all
      when it is back; a half writes NVS only for a changed palette or pick. A disconnection counts
      as a report of 0 too (the module's `src/palette.c`): ZMK drops that resend to the absent half
      with up to six `Source not connected` lines in the dongle's log, which are no fault. A reply's
      `ok` says the dongle stored and queued, not that a half has it: a palette set of any count (the
      slots not sent are cleared to black, which the halves show as slot 0), or a resend, queues three
      split invocations a half (two slots each), and each pick one more, so
      `config/imprint_dongle.conf` sets `CONFIG_ZMK_SPLIT_BLE_CENTRAL_SPLIT_RUN_QUEUE_SIZE=12` (six
      a half, both halves resent at once; ZMK's default 5: a put into a full queue waits 100 ms for
      the drain and then drops the oldest, only when the drain stalls on a half that stopped
      acknowledging, never on an idle link; the module's `src/pick.c` asserts the size).
    - The hit: the dongle relays each half's key presses to the other half through the behavior
      node `hit` (the module's `src/hit.c`, `CONFIG_LANTERN_HIT` on by the node), only to a half
      whose link is at peripheral latency 0, which a half asks for while USB powers it (the
      module's `src/latency.c`), so a half on battery, dark, gets nothing. The crossing ring needs
      it, the beams' row beam crosses the split by it, the thin ring, the disc, the water and the
      dart draw the other half's presses with it, the stain dyes with it, the tempo counts the
      other half's presses by it, and the wake lights a half dark for idle at it (the rail
      invariant below).
    - The layer keys need the behavior node `layer` (t-6ttk; `CONFIG_LANTERN_LAYER` on by the
      node, as the hit's): the dongle, where the keymap runs, sends the halves which keys the
      highest held layer named in its `layers` pairs binds to something of its own (neither
      `&none` nor `&trans` nor the same behavior and parameters as Base at that key) and the
      palette slot of its colour (`config/imprint_behaviors.dtsi`: Number 0, Symbol 1 1, Symbol 2
      3, Function 4, Vkey LL and LM 1, Vkey RM and RR 3, the arrow layers left out), a layer 60 ms
      after it becomes the highest held one the pairs name and no layer at once, from the module's
      relay queue (its `src/relay.c`, shared with the hit) to the halves at latency 0, and again
      to a half whose link comes to latency 0; a half drops it when its link or its USB power
      goes, and nothing of it is stored (the module's `src/layer.c`). So Number, Symbol 1, Symbol
      2 and Function light keys of the right half only (10, 16, 16 and 12), each Vkey layer
      fifteen on each half, and a held Ctrl or Alt thumb (`TU_LL`, `TU_LM`, which hold a Vkey
      layer with the modifier) lights its Vkey layer's keys too. On hardware 2026-10-28 (the trial
      images of zmk-vfx-lantern 959f194 on all three, the pick `layer-keys` alone): the user's OK on
      sight.
    - The heatmap on hardware 2026-11-02 (the trial images of zmk-vfx-lantern e470587 on all three, the
      pick `heatmap` alone, both halves typed): the user's OK on sight, and the footprints (bit 9;
      OK on sight that morning, the trial images of faedf33, in main for #305) dropped for it the
      same day: the user kept one of the two "keys that stay lit after a press", so a stored pick
      of bit 9 falls to the default.
    - The scripts treat every project of west.yml's `akira-toriyama` remote alike (`stamp.py pins`;
      t-66ww, 2026-10-19): the stamp takes its tree id, every build checks its clone out at the
      pin, and `build-zmk.sh --module <dir>` builds a local tree of it, so a third module needs no
      script change, only its project written like these two (`- name:` first,
      `remote: akira-toriyama`, `revision:` a full commit SHA: a branch or tag fails
      `stamp.py pins`, and the build; the glossary: own module).
- **ZMK tracks `main`, never a tag**, against ZMK's advice: the HWv2 `assimilator-bt` needs Zephyr's
  new hardware model; `v0.3.0` failed in `arch.cmake`: `Could not find ARCH=cyboard` (2026-05-17).
- **No local boards or shields**: `imprint_dongle` went upstream with Cyboard#19 (merged
  2026-07-28); canon's part is `config/imprint_dongle.{conf,overlay}`.
- **eiji: [config/eiji_macros.dtsi](config/eiji_macros.dtsi) is the single source** of the `en_*`
  labels: `python3 scripts/gen-eiji-drawer-map.py` writes the AUTO-GENERATED block of
  `keymap_drawer.config.yaml` (never edit between its markers), checked by `verify-eiji-sync.yml`.
- **vkey: `&vkey <id>` in [config/imprint.keymap](config/imprint.keymap) is the single source**
  (node: `config/imprint_behaviors.dtsi`): `python3 scripts/gen-vkey-aliases.py` writes
  `config/vkey-aliases.toml` for chord's `[v-key-aliases]` (pasted by hand into dotfiles), checked
  by `verify-vkey-sync.yml`. Ids: `0x01` and a 30-id block per Vkey layer at `0x10`, `0x30`, `0x50`,
  `0x70` (last `0x8D`). `0xA0`-`0xBF` is the ist dongle's (zmk-hid-host): chord maps ids in one
  namespace per host, so a reused id fires ist's buttons; `decode()` refuses other ids.
- **The USB product string `Imprint Dongle` is a contract**: chord's `VKeyHIDSource` finds the dongle
  by it, and flash-dongle.sh / dongle.py (`DEVICES` in `scripts/usb_devices.py`) by it when the
  device or image carries no firmware stamp (the stamp names the target first, 2026-10-19), as
  VID/PID `0x1D50`/`0x615E` are ZMK's defaults
  on all three dongles (the Imprint and ist dongles on one Mac, 2026-09-24; the Prospector Dongle's
  shield sets only the product string). It comes from the upstream shield's `ZMK_KEYBOARD_NAME`:
  never set `CONFIG_ZMK_KEYBOARD_NAME` for it in `config/`; an upstream rename changes chord's
  `productName` and `DEVICES` at once.
- **The USB manufacturer string is the firmware stamp, `ZMK Project (canon <shield> <12 hex><variant>)`**
  (`scripts/stamp.py`, the glossary): a digest of what this repository feeds that target's build,
  by content (`build.yaml`, `config/west.yml`, `scripts/zmk-west.sh`, every `patches/*/*.patch`,
  the `config/` files ZMK's candidate rule reads for the shield and board plus their includes,
  and the tree id of each own module's pin in place of its SHA), upstream left out; `<variant>` is
  the image suffix without its leading `-sprite`. The manifests of #263 to #266 (zmk-vfx-lantern's
  first) hashed its SHA as text: a device flashed from them reads `off-main` since t-66ww, until
  it is flashed again. Comments and blank runs drop out of `config/`,
  `build.yaml`, `west.yml` and `zmk-west.sh` (except Kconfig's `# CONFIG_X is not set`), so a
  comment-only change to `config/` keeps every stamp (#248); a patch is hashed as it applies and
  zmk-west.sh's messages count, so #242 moved them, and a pin bump moves all four targets, the
  halves included. Never set `CONFIG_USB_DEVICE_MANUFACTURER` in `config/`, keep the string under
  126 characters (a USB string descriptor's bLength), and never `--tag sprite`. `dongle.py check`
  reads it with `kUSBVendorString` (never "USB Vendor Name") and compares it with `origin/main`
  through the work tree's `stamp.py` (bumping its `ALGORITHM` turns every flashed device
  `off-main` until it is flashed again); its lines and `--json` are the contract with the daily
  check in dotfiles (t-ajkz: the LaunchAgent `org.nixos.canon-firmware-check`,
  `system/modules/scripts/canon-firmware-check.py`, hourly 10:00-21:00 through the `canon-dongle`
  wrapper, one terminal-notifier notification a day for a device that is not `current`, for the
  check failing, and for seven days without a device; it fetches the clone's `origin/main` over
  https each run and leaves the work tree alone). macOS's keyboard type is keyed on VID, PID and
  country code, not the manufacturer, and chord matches the product string: the stamp changes neither (Imprint Dongle,
  2026-10-13). The halves carry it too: plugged in to charge, they show it the same way
  (the right half on 2026-10-19: it enumerates without a product string, and stamped it is reported
  with its target; unstamped it would be reported without one).
- **Cyboard's `ZMK_RGB_UNDERGLOW` default `y` reaches every target**: zmk-keyboards'
  `boards/shields/imprint/Kconfig.defconfig` sets it outside any `SHIELD_` guard, so a target
  without a `zmk,underglow` chosen node fails with `#error` in `rgb_underglow.c` (2026-09-25).
  `config/imprint.conf` sets `CONFIG_ZMK_RGB_UNDERGLOW=n` for every imprint target, the halves included
  since t-69g7 (zmk-vfx-lantern paints the strip itself and asserts the `n`: ZMK's tick would repaint
  it; up to #268 the halves' confs set it back to `y` for the module), and `config/prospector.conf`
  for the Prospector Dongle.
- **The halves' LED rail (assimilator-bt P1.02) is zmk-vfx-lantern's, never ZMK's `ext_power` driver's**:
  `config/lantern_rail.dtsi` (both halves' overlays) keeps the board's `EXT_POWER` node disabled,
  holds the pin low with a hog until the module takes it, and declares the `lantern,rail` node;
  `imprint_left.conf` / `imprint_right.conf` carry `CONFIG_ZMK_IDLE_TIMEOUT=300000`, the module's
  idle rule (`CONFIG_LANTERN_OFF_WHEN_IDLE`, its default): five minutes without a key, sensor or
  pointing
  input on a half, and as long without a key press of the other half, which the dongle relays as
  the hit (the wake, `CONFIG_LANTERN_WAKE_ON_HIT`, the module's default with `CONFIG_ZMK_SLEEP=n`;
  t-6ttk, 2026-11-01: up to zmk-vfx-lantern 49e0eef each half counted for itself, so a half left
  untouched for five minutes stayed dark while the other was typed and the crossing ring stopped at
  it, the user's report of 2026-10-28; on hardware 2026-11-02, zmk-vfx-lantern#34's trial images on
  both halves with a 20 s timeout and the pick `cross-ring`: two presses on one half past the
  timeout, and the second's ring reached the other, both ways, the user's OK on sight), and its
  LEDs go dark on USB too, lit again at the next
  input of either half (the waking press itself draws no effect, the next does); a cable plugged
  into an idle half plays the intro and goes dark again until its next key or the other half's
  (the module's source says why nothing else lights it). The timeout is ZMK's, not the module's
  (ZMK's activity state already counts the half's own inputs, and t-6ttk's effects read the same;
  the wake runs the other half's presses against the same timeout on a clock of the module's,
  since ZMK's activity cannot be moved from a module); with `CONFIG_ZMK_SLEEP=n` it moves nothing
  else in a half but the battery sampling, paused while idle (the half's zmk.map, 2026-10-19), so
  a half the wake keeps lit samples no battery.
  Never re-enable the node: the driver turns the rail on at init and
  restores a stored `ext_power/state/EXT_POWER` at settings load, and the left half's NVS holds off
  (the stock keymap's `&ext_power EP_OFF`), which kept it dark while the right half lit (t-y4ec,
  2026-10-19); erasing it is a settings reset, bonds included. No `&ext_power` or `&rgb_ug` key:
  through the dongle a press never reaches the halves, and with the underglow off `&rgb_ug` has no
  driver (zmk-vfx-lantern's CLAUDE.md). On battery the rail is off, as since #207 (10-18 mA per half at
  rest with it on, 0.79 mA off; 2026-09-15). On hardware 2026-10-19 (t-26y4, both halves): the boot
  light on battery, then dark; lit on plugging in and dark on unplugging, per half; lit through a
  boot on USB.
- **The Imprint Dongle builds with `CONFIG_BT_EXT_ADV` and a pool of two advertising sets**:
  `CONFIG_BEACON_STATUS_BROADCAST` (`config/imprint_dongle.conf`) selects it for a second set, and the
  host serves ZMK's legacy `bt_le_adv_start()` from the same pool, so the option also raises the
  default of `CONFIG_BT_EXT_ADV_MAX_ADV_SET` to 2 (no line in `config/`; a pool below 2 fails
  zmk-vfx-beacon's `BUILD_ASSERT`). Costs: about 34 KB flash and 11 KB RAM, the host on
  extended HCI commands, and an extended scan following nearby AuxPtr fields, where ZMK's Zephyr
  fork lacks upstream 5ce9d0c621 (an assert on an invalid `chan_idx`; if it bites, carry it in
  `patches/zephyr/`). Hardware 2026-09-26/27 (t-eray): reconnects unchanged over 5 reboots and a
  half's power cycle, 0 advertising errors, 255-269 payloads a minute.
- **Both dongles mount the same `XIAO-SENSE` bootloader volume, and flash-watch.sh / flash-reset.sh
  copy `imprint_dongle*.uf2` onto the first XIAO bootloader they see and the halves' images onto any
  other**: never put the Prospector Dongle into its bootloader while they run, nor both dongles at
  once. flash-dongle.sh guards this (their shared lock; no start while any UF2 volume is mounted; a
  copy only onto the volume whose disk sits at that device's USB location, which its bootloader
  keeps (the XIAOs 2026-09-26, the halves 2026-10-19), never onto a volume by name: both halves mount
  as `ASSIMILATOR` (Adafruit UF2 bootloader 0.9.2); details: its header). The
  first image with the 1200 baud entry, or a failed run, takes a double-tap + `cp -X` (README,
  docs/recovery.md).
- **A canon device's port rate is a command**: 1200 baud reboots either dongle or either half into
  its UF2 bootloader (the halves seen 2026-10-19, t-y6dz), 2400 makes the Prospector Dongle send its screen (zmk-vfx-beacon's
  `CONFIG_BEACON_BOOTLOADER_ON_1200_BAUD`, on in its shield, since 2026-09-27 in
  `config/imprint_dongle.conf`, whose product image has the port too, and since 2026-10-19 in
  `config/imprint_left.conf` / `imprint_right.conf` with the port from `config/cdc_acm_port.dtsi`;
  `CONFIG_BEACON_SCREEN_DUMP`). Any program that sets the rate does it (`stty`, a serial monitor):
  never open a canon device's port at either rate by hand. A line `palette …` or `effect …` on
  the Imprint Dongle's port at 115200 is a command too (zmk-vfx-lantern's `CONFIG_LANTERN_PORT`): only
  `dongle.py palette`, `effect`, `intro` and `tempo` send them, each after a prelude of 1024 spaces and a
  newline, more than port.c's `LINE_LIMIT`, so that a leftover in the dongle's line buffer (a set typed
  in a terminal and never sent) is dropped at the newline, never completed and run (t-tbrb; zmk-vfx-lantern's
  `tools/lantern_port.py` sends the same), and they refuse while a log reader holds the port, which
  would take the reply. Find ports by the firmware stamp or a
  dongle's USB product string, never by VID/PID or a `/dev/cu.usbmodem*` name (it follows the USB
  location). The entry selects `USB_CDC_ACM` and `SERIAL`, so a target that loses its port (the okay
  `zephyr,cdc-acm-uart` node) stops at the Kconfig step, never builds without the entry.
- **A split peripheral's slot index is the order the dongle first hears it, persisted**: ZMK's
  `zmk_ble_put_peripheral_addr()` (`app/src/ble.c`) saves a new advertiser in the first free slot,
  before pairing and even if pairing fails, and `reserve_peripheral_slot()` (`central.c`) maps it back
  until the Imprint Dongle's NVS reset (read 2026-10-04, ZMK 5b51501f). Consumers: chord's split
  battery `source` and zmk-vfx-beacon's `src/status_broadcaster.c` (slot 0 → the left byte). Slot 0 is the
  left half (2026-09-27, t-eray); after a reset, the left half pairs first (docs/recovery.md B).
- **Generated and tool-managed files are never formatted (`.prettierignore`) or edited where
  generated**: the AUTO-GENERATED block of `keymap_drawer.config.yaml`, `config/vkey-aliases.toml`,
  `keymap-drawer/imprint.{yaml,svg}`, `config/imprint.json`. Draw keymap commits `keymap-drawer/`
  onto the branch after a push that changes the keymap's inputs: pull before the next push.
- **README.md is the user's**: without an instruction, fix facts only, never restructure it.
- **The layout is constrained**: `config/` and `build.yaml` stay at the root (ZMK and west expect
  them); a local board or shield needs root `boards/` and `zephyr/module.yml` again plus the
  `-DBOARD_ROOT` / `-DDTS_ROOT` flags c49da40 removed (2026-07-30). `keymap_drawer.config.yaml`
  beside `keymap-drawer/` is keymap-drawer's default; `scripts/` gets no subdirectories. glyph's
  `[[packages]]` is not used (2026-09-10, t-ptp3): the four images are one product (one manifest,
  patch set and draft; t-tbaf), and split, a patch-only fix (e.g. #148) would move no version.

## Privacy: the sprite

- **This repository is public; the sprite GIF is personal, and the sprite name names its subject.**
  Never put a GIF or anything made of one (sprite packs, frames, C arrays, previews, `shot` PNGs)
  into a commit, PR, issue, CI or release. Never write the following into a commit message, a PR's
  title, body or comments, an issue, a release note, a doc, a code comment, a test or a workflow
  (the same list as zmk-vfx-beacon's CLAUDE.md, Privacy: the sprite; change the two together):
  - the user's GIF's path or file name, its number, its place in the rotation, the rotation's range
    or count, its subject, the sprite name or any of its characters;
  - anything seen or measured of a sprite the user showed, built or sent: its canvas, ink or margin
    size, its scale, delays or bits a pixel; the bytes, FLASH, RAM or pool share of its GIF, its
    pack or its image; its animations, pictures or frames; its colours, the `colours` line, the slot
    a colour took or the keys it lit; its pack's page count or its erase, transfer or decode time;
    its image's hash; its name's alphabet, length, marks or rendered width; its rank in the
    collection;
  - a line of the sender or of a sprite build, or a device log's line about a sprite or its transfer
    (`sprite ...`, `begin: ...`, `end: ...`).

  Each of these, matched against the public collection, can narrow which GIF it is, and the rotation
  takes the next number each morning, so one dated fact also tests guesses at the sprites of the days
  after it. A hardware note says what the device did (the sprite showed, stepped, fell back). A
  figure written here is a rate or a range a log is read against, a figure of the sprite box or of
  the whole collection, or of a GIF a test wrote itself.
- The picture ban keeps the files out (t-gm39, 2026-11-08): the hub's
  `picture-ban` reusable (caller `.github/workflows/picture-ban.yml`) fails a PR on a tracked
  picture by name or first bytes (GIF, PNG, JPEG, WebP, BMP), a sprite pack (`.spk`, the embedded
  `.inc`), a path naming the sprites' source or a `sprites/` directory, or a binary of 16 KiB or
  more (the repository tracks no binary), and the same script is every clone's pre-commit hook
  (the Commits section), so a picture never reaches history, where a red PR would still leave it.
- Local only: `./scripts/build-zmk.sh prospector --sprite <gif>` writes
  `firmware/prospector-sprite.uf2` (zmk-vfx-beacon's `CONFIG_BEACON_SPRITE_GIF`): the configure step
  converts the GIF into a sprite pack (zmk-vfx-beacon's `tools/sprite_pack.py`, format and reasons in
  its `docs/sprite-pack.md`; since zmk-vfx-beacon fe32b13, t-4dsj) and embeds the pack, never the GIF.
  The player keeps the canvas and picture 0 in the LVGL pool, which zmk-vfx-beacon's shield sizes at
  64 KiB, since canon's image builds the sprite receiver (48 KiB with neither the receiver nor a
  sprite; `config/prospector.conf` never sets it), and CMake stops a GIF that does not fit, naming
  the pool size that would. The CI and release
  `prospector.uf2` carries neither sprite nor name, but flashing it removes neither: the sprite
  room survives a flash and its pack plays at boot (zmk-vfx-beacon's README; seen 2026-10-13 after
  flash-dongle.sh put the pinned image on). The GIFs are a sparse clone off the repository that
  only dotfiles-private's `sprite-sender/` names (`sender.json`, `clone.sh`; e-ehzy): write neither
  its repository nor its path here. `shot` PNGs go to `~/.cache/zmk-canon/shots/`
  ([assets/README.md](assets/README.md)). `assets/`'s ignore rules stay as a guard.
- [assets/sprite-name.py](assets/sprite-name.py) gives the name: for a `<number>.gif`, the name
  dictionary's katakana name of that number when the HP bar can show it, else its English one,
  whole (t-rq9h; the config `--sender-config` or `$SPRITE_SENDER_CONFIG` names the name dictionary);
  else the file name's (t-er81), which for a number is the number. The rule is zmk-vfx-beacon's
  `tools/name_dictionary.py`, which the script imports from the `tools/` that build-zmk.sh passes
  with `--tools`: the pinned clone's, or a `--module` tree's.
  build-zmk.sh passes the name as `CONFIG_BEACON_SPRITE_NAME` in a Kconfig fragment
  (`cfgrepo/.sprite/sprite.conf`, `EXTRA_CONF_FILE`), never `-DCONFIG_...`, which west prints when
  the configure step fails (reproduced 2026-09-29). Of the sprite, build-zmk.sh prints only the
  GIF's size, whether the name is katakana or ASCII and, in the `images:` line, the sprite image's
  sha256 and its FLASH use, which grows by the pack's size; zmk-vfx-beacon's build prints its
  `Sprite:` line (canvas, bits a pixel, colours, pictures, frames, bytes), and flash-dongle.sh's
  `DONE` line repeats the sha256. All of them fall under the first item, so a PR pastes the
  `images:` lines of a build without a sprite only. `cfgrepo/.sprite/` and a sprite build's directory
  (`zephyr/.config`, `zephyr/include/generated/zephyr/autoconf.h`, the image,
  `modules/zmk-vfx-beacon/beacon_sprite.spk` and `beacon_sprite_pack.inc`) hold the GIF, the pack and
  the name: never print or paste from them. The screen layout (zmk-vfx-beacon's README, the
  glossary) is the user's pick (t-dzxf; t-er81, layout M of twelve trials; t-rq9h, 2026-10-26: the
  sprite name above the HP bar, centred, a katakana name in the katakana font, an ASCII one in
  unscii 16): change it only on request.

## Commits, pull requests, fleet files

- Commits ([CONTRIBUTING.md](https://github.com/akira-toriyama/.github/blob/main/CONTRIBUTING.md)):
  glyph's `<:gemoji:>[(scope)]<sigil> <subject>`; the sigil is the version signal (`=` none, `~`
  patch, `^` minor, `!` major; `%` acts as `!` past 1.0), the gemoji decides nothing (`glyph
  emoji`); English imperative subjects, lowercase start; a PR title (the squash subject) is linted
  too. `glyph lint --range origin/main..HEAD` before pushing; once per clone, `glyph hook install`
  and `bash ../.github/scripts/picture-ban-check.sh --install-hook` (the picture ban's pre-commit
  hook, run from the hub's clone beside this one; a worktree shares its clone's hooks; the hook
  fails a commit when that clone has moved, and says how to reinstall).
- Public repository on free Actions minutes: PR gates are deterministic checks only (build,
  build-scope-test, keymap-test, tools-test, commit-lint, shellcheck, verify-eiji-sync,
  verify-vkey-sync, draw-keymap's `fail_on_error`, actionlint, zizmor, repo-policy, picture-ban,
  review-gate, taplo, textlint, the glossary build); never add a workflow that calls a paid API;
  Claude reviews run locally. The main ruleset requires `lint / lint`, all four builds (prospector's
  since 2026-10-04), `picture-ban / picture-ban` (since 2026-11-08), `review-gate / gate` and
  `repo-policy / repo-policy`: a new build.yaml target joins it.
- Fleet-managed, never edited here (fleet-sync in akira-toriyama/.github overwrites them):
  `.github/workflows/{actionlint,commit-lint,repo-policy,taplo,task-lane,version-preview,zizmor}.yml`,
  `.github/zizmor.yml`, `.github/dependabot.yml`, `docs/commit-convention.md`. `glyph.toml` came
  from glyph v3's `glyph init --gemoji --v1-window`, carries a hand edit (#197) and has had its v1-acceptance
  window removed: edit it, never regenerate it.
