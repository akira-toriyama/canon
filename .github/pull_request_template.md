<!--
Title = <:gemoji:>[(scope)]<sigil> <subject> — glyph.toml decides (docs/commit-convention.md).
The sigil is the version signal; always write one: = none / ~ patch / ^ minor / ! major.
  :lipstick:(keymap)~ name the arrow layers after their trigger key
A single-commit PR squash-merges with the commit message as the title — keep them in sync.
-->

## What & why

<!-- The change in a sentence or two, and the reason for it. -->

## Verification

<!-- Keep what applies, delete the rest. -->

- [ ] CI green: Build, commit-lint, actionlint, zizmor, repo-policy; and, when their files change, Keymap test, Tools, Build scope, ShellCheck, taplo, Verify eiji map sync, Verify vkey aliases sync, Draw keymap, Deploy glossary site
- [ ] Keymap, behavior, config or patch change: `./scripts/build-zmk.sh` builds (paste its closing `images:` and `revisions:` lines)
- [ ] `config/eiji_macros.dtsi` changed: `python3 scripts/gen-eiji-drawer-map.py` re-run, `keymap_drawer.config.yaml` committed
- [ ] `&vkey` ids in `config/imprint.keymap` changed: `python3 scripts/gen-vkey-aliases.py` re-run, `config/vkey-aliases.toml` committed
- [ ] Generated and tool-managed files not hand-edited or reformatted: the AUTO-GENERATED block of `keymap_drawer.config.yaml`, `config/vkey-aliases.toml`, `keymap-drawer/imprint.{yaml,svg}` (Draw keymap commits them), `config/imprint.json`
- [ ] Docs follow the change: `README.md`, `CLAUDE.md`, and `docs/glossary.md` for a term added or renamed
- [ ] Hardware, for a firmware change: device (Cyboard Imprint, Imprint Dongle, Prospector Dongle), image, what was seen, date; or why no flash is needed. Never a picture of a sprite build (a `shot` PNG or a photo), nor anything the "プライバシー: sprite" (privacy) section of `CLAUDE.md` lists of the sprite: its name, its size or colours, its image's hash or FLASH use, a line of its build, its transfer or the sender.

## Notes for reviewers

<!-- Anything subtle, deferred, or risky — state it explicitly rather than leaving it implicit. -->

<!--
Task footer, so the furrow task's lane follows this PR: a line of its own that starts with the
directive SetLane-task:, then the task's body URL
https://github.com/akira-toriyama/projects/blob/main/.furrow/bodies/<id>.md and an optional <lane>.
furrow reads this comment too, so no line in it starts with the directive. With <lane>: opening the
PR nudges the task to in-progress only when <lane> says the PR is the task's work (a `backlog`
footer on a spin-off PR leaves the task where it is), and the merge applies <lane> (e.g. `done`;
`furrow board` lists the lanes). Neither reopens a terminal task; `furrow apply --help` has
the rules. Without <lane>: open and merge only annotate the task body. Non-blocking: a bad id or
lane comments on the PR but never blocks the merge.
-->
