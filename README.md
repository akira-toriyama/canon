# canon

ZMK firmware config (**Cyboard Imprint**, repo root = ZMK user-config).
A split keyboard; ZMK emits dedicated vendor-HID keys (vkeys).

The macOS host bridge that decodes those vkeys is a standalone
repo, [`chord`](https://github.com/akira-toriyama/chord) — a Swift 6
CGEventTap daemon driven by `~/.config/chord/config.toml`. This
repository covers only the ZMK side (keymap / firmware build).

```mermaid
flowchart LR
  subgraph KB["Keyboard (ZMK)"]
    FW["imprint_left / imprint_right<br/>ZMK firmware"]
    DONGLE["imprint_dongle<br/>Imprint Dongle (split central)"]
  end
  subgraph MAC["macOS host"]
    CHORD["chord daemon<br/>~/.config/chord/config.toml"]
    ACT["macOS action"]
  end
  FW -->|"BLE"| DONGLE
  DONGLE -->|"USB: vkeys + normal keys"| CHORD
  CHORD -->|"decode & map"| ACT
```

## Setup

After cloning, enable glyph's commit-msg and pre-push hooks (glyph checks the gitmoji
convention / [CONTRIBUTING.md](https://github.com/akira-toriyama/.github/blob/main/CONTRIBUTING.md)):

```sh
glyph hook install
```

## Layout

```
config/         ZMK keymap / behaviors / combos / west.yml (must stay at root)
build.yaml      4 build targets (imprint_left / imprint_right / imprint_dongle + prospector)
keymap-drawer/  keymap SVG (auto-generated & committed by the draw-keymap CI)
scripts/        build-zmk.sh (entrypoint), zmk-west.sh, build-scope.sh, stamp.py, image_diff.py,
                flash-*.sh, dongle.py and the files behind its commands, gen-*.py, test_*.py
tests/          the keymap test (ZMK's native_sim) and build-scope.sh's table test
docs/           commit convention, glossary, pairing recovery
.github/        CI (build / keymap-test / tools-test / draw / verify-eiji-sync / verify-vkey-sync / commit-lint / shellcheck / release)
```

Per ZMK/upstream constraints, `config/` and `build.yaml` must remain at the
repo root (do not move). Every board/shield comes from a module (no local
shields: `imprint_dongle` is upstreamed to Cyboard, and the Prospector Dongle's
shield lives in [zmk-vfx-beacon](https://github.com/akira-toriyama/zmk-vfx-beacon)). See [CLAUDE.md](CLAUDE.md).

The halves' key LEDs light only while USB powers the half and it is in use
(five minutes without a key on either half turn them off until the next one),
so on battery they cost nothing: the own module
[zmk-vfx-lantern](https://github.com/akira-toriyama/zmk-vfx-lantern), pinned by commit
in `config/west.yml` like zmk-vfx-beacon, drives their LED rail (its README says
how; on hardware 2026-10-19). Lit, the keys stay black until you type: each
key press draws the effect of the day. The effect is a disc, a stain, a ring
crossing both halves, beams along the key's row and column, water (waves in the
palette's first and last colours), a dart (a bar running from the key to the far
half through the palette's colours), a heatmap, a pinwheel (two arms turning
once round the key, over a wheel of the palette's colours), or bars (the key's
column stands up and falls, higher the faster you type). With the heatmap, the
keys you type most and the keys around them glow, the hotter the brighter and
the nearer the palette's first colour, and cool when you stop (the glossary:
effect).
A thin ring, which fades out within a second, is never the effect of the day:
you pick it by its name.
The layer keys instead light, while you hold a layer other than the four
arrow layers, the keys it gives a meaning of its own, in the layer's colour,
and nothing for a key press (the glossary: layer keys).
A cable plugged in plays an intro, the ten-second star waves in red, blue
and green until `python3 scripts/dongle.py intro bands` picks the palette's
bands for a second instead (the glossary: intro).
`python3 scripts/dongle.py effect <name>` (`thin-ring`, `disc`, `stain`,
`cross-ring`, `beams`, `water`, `dart`, `heatmap`, `pinwheel`, `bars`,
`layer-keys`) picks the effect through the Imprint Dongle, which sends it to
both halves over the split, where it survives a power cycle, and `python3
scripts/dongle.py effect` asks for it; until the first pick the halves draw the
crossing ring. `python3 scripts/dongle.py effect --daily` picks the effect of
the day instead, every press effect but the thin ring in turn, one a day by the
date, which is how the halves get a new effect each morning. A colour after the
name, `python3 scripts/dongle.py effect <name> RRGGBB`, draws that effect in
the one colour (the stain dyes in it), and the pick without one returns to the
palette's colours. The rings, the disc, the stain, the beams, the dart and the
pinwheel run faster the faster you type, up to twice at eight presses a second,
until `python3 scripts/dongle.py tempo off` stops that (`tempo on` starts it
again; the glossary: tempo). The effects' colours
are the palette: `python3 scripts/dongle.py palette RRGGBB ...` hands six
colours to the dongle the same way (slots 0..4 are five bands from the left
half's outer columns to the right half's; the crossing ring and the beams take
the pressed key's band, the water the first and last colours, the dart all of
them as it runs), and `python3
scripts/dongle.py palette` asks for them (the
glossary: palette).

## ZMK firmware build

After editing `config/imprint.keymap` etc., get the `.uf2` via one of the
following. Build targets are in [build.yaml](build.yaml) (`imprint_left` /
`imprint_right` / `imprint_dongle`, plus `prospector` for the Prospector
Dongle — 4 in total). ZMK itself tracks `main` (required by the
Cyboard module; pinning a release tag is not possible — see [CLAUDE.md](CLAUDE.md)).

### GitHub Actions (no local setup)

1. Open a PR with the change (a push to a branch without a PR does not build)
2. GitHub **Actions** tab → open the `Build` run
3. Download the run's **Artifacts**, one per target (`imprint_left`,
   `imprint_right`, `imprint_dongle`, `prospector`), and unzip them
4. Flash `imprint_left.uf2` / `imprint_right.uf2` to each half,
   `imprint_dongle.uf2` to the Imprint Dongle and `prospector.uf2` to the
   Prospector Dongle (see Flash below)

### Local (Docker)

```sh
./scripts/build-zmk.sh                 # all targets in build.yaml (=all)
./scripts/build-zmk.sh imprint         # the 3 imprint targets (without prospector)
./scripts/build-zmk.sh imprint_left    # a specific shield
./scripts/build-zmk.sh prospector     # the Prospector Dongle only
./scripts/build-zmk.sh prospector --sprite <gif>  # with a GIF animation (local only; assets/README.md)
./scripts/build-zmk.sh --update        # west update, then build all targets
./scripts/build-zmk.sh --clean         # drop the cached workspace
```

- Output: **`firmware/imprint_left.uf2`** / **`firmware/imprint_right.uf2`** /
  `firmware/imprint_dongle.uf2` / `firmware/prospector.uf2`, one per target
  built (git-ignored); the `--sprite` build writes
  `firmware/prospector-sprite.uf2` instead
- Requires Docker. Deps persist in `~/.cache/zmk-canon` (fast after the
  first run)
- One build at a time on a machine: a second one says which run it waits for and
  starts when that one ends. The `build.sh` of zmk-vfx-beacon and zmk-vfx-lantern
  wait in the same line

### Flash

Copy the built `.uf2` onto the device's bootloader volume (double-tap reset to
mount it; a single tap only reboots: a normal image keeps the bonds, a
`*_RESET.uf2` erases them at every boot). `scripts/flash-watch.sh`
watches `/Volumes` and copies in order (1st assimilator-bt mount → left, 2nd →
right, XIAO mount → Imprint Dongle), then exits once all three are done. To
wipe NVS (every BLE bond and setting, on all three devices) first, build
`*_RESET.uf2` with `./scripts/build-zmk.sh imprint --reset` and use
`scripts/flash-reset.sh`; the re-pairing procedure is in
[docs/recovery.md](docs/recovery.md).

The Imprint Dongle (images from 2026-09-27 on) and both halves (images after
#263 of 2026-10-19, which carry `config/cdc_acm_port.dtsi`; `flash-dongle.sh`
refuses an older halves image) also enter the bootloader when their CDC port is
opened at 1200 baud, the Prospector Dongle's mechanism. So `flash-dongle.sh` needs no
double-tap except the first time, coming from an image without that entry;
`flash-watch.sh` / `flash-reset.sh` and a failed `flash-dongle.sh` run take it
by double-tap (by hand: [docs/recovery.md](docs/recovery.md)). After a run whose
bootloader volume never served, `flash-dongle.sh` refuses the Imprint Dongle and
the halves until a run ends in `DONE` (the Prospector Dongle first) or the Mac
reboots (its header). Claude Code
flashes them with `./scripts/flash-dongle.sh imprint_dongle`, `imprint_left` or
`imprint_right`, which finds the port by the firmware stamp (the Imprint Dongle
also by its product string `Imprint Dongle`) and copies with `cp -X` only after
checking that the mounted bootloader volume (`XIAO-SENSE` for a dongle,
`ASSIMILATOR` for a half) carries that device's USB location; a half is reached only over a data cable while USB
powers it. Never open any of their ports at 1200 baud while `flash-watch.sh` /
`flash-reset.sh` runs.

### Prospector Dongle (companion status display)

Flashing `prospector.uf2` onto a
[Prospector](https://shop.beekeeb.com/products/pre-soldered-prospector-zmk-dongle)
(XIAO nRF52840 + 1.69" LCD) turns it into a display of both halves' battery
levels, received from the Imprint Dongle's BLE status advertisement. One HP bar
shows their mean (or the one half that has a reading), yellow under 50 % and
red under 20 %, under a sprite that the Mac swaps over BLE. zmk-vfx-beacon's
sprite sender sends the next GIF of the collection once
a day (zmk-vfx-beacon's README, "The sprite sender"; a LaunchAgent in dotfiles;
on hardware 2026-10-13). The sprite shows its back view while a modifier is held
on the keyboard. It listens
passively for the keyboard, advertises connectably as `Prospector Dongle` for
the sprite (zmk-vfx-beacon's README, "Swapping the sprite over BLE"; on hardware
2026-10-12) and never pairs. It appears on the Mac only as
one CDC serial port (product `Prospector Dongle`, no HID keyboard; seen on
hardware 2026-09-26), and that port is how it is reflashed (1200 baud enters
the bootloader), how `python3 scripts/dongle.py shot` reads its screen (2400
baud) and, in a logging build, where its log goes. The Imprint Dongle must run this repository's
`imprint_dongle.uf2`, which carries the status advertisement. The shield and
its screen come from [zmk-vfx-beacon](https://github.com/akira-toriyama/zmk-vfx-beacon),
whose README explains what the screen shows.

Flashing (not with `flash-watch.sh`):

- Normally `./scripts/flash-dongle.sh prospector`
  (`firmware/prospector.uf2`): it opens the port at 1200 baud to enter
  the bootloader, copies with `cp -X` and waits for the device to re-enumerate
  (two runs in a row on hardware 2026-09-26, about 8 s each; the copy of a
  new image alone took about 24 s the same day). Check the display yourself.
- The first time, coming from the USB power-only image that predates the
  1200 baud entry, and whenever the script fails, flash by hand:
  1. Double-tap the Prospector Dongle's reset → `/Volumes/XIAO-SENSE` mounts
  2. `cp -X firmware/prospector.uf2 /Volumes/XIAO-SENSE/` (a trailing
     `fcopyfile failed: Input/output error` is usual as the bootloader
     reboots under the copy, but proves nothing alone: step 3 is the check)
  3. Once it re-enumerates it picks up the advertisement and shows both
     halves' battery, provided the Imprint Dongle is running

**It shares the `XIAO-SENSE` bootloader with the Imprint Dongle**: never put
both dongles into bootloader at the same time, and never put the Prospector
Dongle into bootloader or open its port at 1200 baud while `flash-watch.sh` /
`flash-reset.sh` is running (those copy `imprint_dongle.uf2`, or
`imprint_dongle_RESET.uf2`, onto any XIAO mount; `flash-dongle.sh` refuses to
start then).

zmk-vfx-beacon's shield targets beekeeb's pre-soldered unit (no ambient light
sensor, touch panel unwired): 20% brightness, no touch. The screen turns off
after five minutes without a key press and lights at the next one (zmk-vfx-beacon's
`CONFIG_BEACON_SCREEN_OFF_AFTER_S`, default 300 seconds; 0 keeps it lit).
`config/prospector.conf` only adds what this manifest needs
(`CONFIG_ZMK_RGB_UNDERGLOW=n`, see [CLAUDE.md](CLAUDE.md)).

GIF animation (local builds only):
`./scripts/build-zmk.sh prospector --sprite <gif>` builds
`firmware/prospector-sprite.uf2` with the GIF above the HP bar and the sprite
name above it, the name dictionary's katakana name when the HP bar can show
it, else its English one, whole, else the file name's (rules:
[assets/README.md](assets/README.md));
the build converts the GIF into a sprite pack and embeds that, not the GIF
(zmk-vfx-beacon's [docs/sprite-pack.md](https://github.com/akira-toriyama/zmk-vfx-beacon/blob/main/docs/sprite-pack.md));
flash it with `./scripts/flash-dongle.sh firmware/prospector-sprite.uf2`.
Keep the GIF outside the repository (where: [assets/README.md](assets/README.md))
and never commit it. The CI / release
`prospector.uf2` embeds no animation: flashing it removes an embedded sprite,
but the sprite room survives a flash, so the sprite pack the sprite sender last
wrote there keeps playing with its sprite name; with an empty sprite room only
the HP bar remains. The sprite plays at three quarters of the GIF's own tempo and
steps with the key presses (either half, any key) while you type; zmk-vfx-beacon's
README has the details and lists which GIFs work.

### Release

Every merge to `main` updates a rolling **draft** Release once a change since
the last release moves the version: glyph computes the next version and the
notes (squash-safe), and the **Release** workflow attaches `imprint_*.uf2` and
`prospector.uf2`. Publish
the draft manually after review — the `vX.Y.Z` tag is created at publish time
([CONTRIBUTING.md](https://github.com/akira-toriyama/.github/blob/main/CONTRIBUTING.md)).

## keymap

<details>
<summary>Show keymap diagram</summary>

![keymap](keymap-drawer/imprint.svg)

</details>

The keymap is [`config/imprint.keymap`](config/imprint.keymap) (each `*.dtsi`
is `#include`d). The EIJI layer (macros that switch a Japanese input method to
alphanumeric input before each digit or symbol) has a single source,
[`config/eiji_macros.dtsi`](config/eiji_macros.dtsi):
`scripts/gen-eiji-drawer-map.py` generates the keymap diagram's labels from it,
and CI verifies they stay in sync.

The four thumb layers + X_1 are emitted as **vendor-HID vkeys**
(`&vkey <id>`) on a dedicated HID usage page that can't collide with any real
keystroke; the macOS host bridge [`chord`](https://github.com/akira-toriyama/chord)
maps them to actions. The id→name table
[`config/vkey-aliases.toml`](config/vkey-aliases.toml) is generated by
`scripts/gen-vkey-aliases.py` from the `&vkey <id>` ids in the keymap (the
single source) and checked in CI
([verify-vkey-sync.yml](.github/workflows/verify-vkey-sync.yml)); see
[CLAUDE.md](CLAUDE.md).

## Development & License

- Commits: **gitmoji + version sigil**, checked by glyph
  ([CONTRIBUTING.md](https://github.com/akira-toriyama/.github/blob/main/CONTRIBUTING.md))
- License: [MIT](LICENSE) © 2026 akira-toriyama
