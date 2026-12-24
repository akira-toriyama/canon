#!/usr/bin/env bash
# Table-test scripts/build-scope.sh, which decides whether the build jobs of a
# pull request build. A wrong `false` is silent: the jobs pass without a build,
# and they are the required checks. So the table holds every way to a `false`
# next to the smallest change that must turn it into a `true`.
#
# Each case is a throwaway git repository with the commits GitHub would hand
# the workflow: a merge commit for a pull request. Runs the REAL script;
# .github/workflows/build-scope-test.yml invokes this. Needs git only.
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
script="$root/scripts/build-scope.sh"
fails=0

[ -f "$script" ] || { echo "FAIL - $script is missing"; exit 1; }

# zmk-build.yml runs the script directly, so a missing exec bit is a
# "Permission denied" that the cases below, run through `bash`, cannot see.
if [ -x "$script" ]; then
  echo "ok   - the script is executable"
else
  echo "FAIL - the script is not executable, and zmk-build.yml runs it directly"
  fails=$((fails + 1))
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/build-scope-test.XXXXXX")" || exit 1
trap 'rm -rf "$work"' EXIT
# The runner sets these for the job that runs this table.
unset GITHUB_OUTPUT GITHUB_STEP_SUMMARY
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

n=0
dir=""
g() { git -C "$dir" "$@"; }

put() { # put <path> [<line>]
  mkdir -p "$dir/$(dirname "$1")"
  printf '%s\n' "${2:-changed}" >> "$dir/$1"
}

commit() { g add -A && g commit -q --allow-empty -m "$1"; }

# The repository every case starts from: one file of each kind that the rule
# tells apart. Only the names matter, the script reads no file's content.
dir="$work/template"
mkdir -p "$dir"
g init -q -b main
g config user.name test
g config user.email test@example.invalid
for f in build.yaml config/west.yml config/imprint.keymap config/imprint.conf \
  patches/zmk/vkey-report.patch patches/zmk/README.md \
  scripts/zmk-west.sh scripts/stamp.py scripts/image_diff.py scripts/build-scope.sh \
  scripts/build-zmk.sh scripts/dongle.py scripts/flash-dongle.sh \
  scripts/gen-vkey-aliases.py scripts/test_serial_log.py \
  .github/workflows/build.yml .github/workflows/zmk-build.yml \
  .github/workflows/release.yml .github/dependabot.yml \
  tests/keymap/native_sim.keymap tests/build-scope.test.sh \
  keymap-drawer/imprint.svg keymap_drawer.config.yaml assets/sprite-name.py \
  .vscode/settings.json .gitignore CLAUDE.md README.md LICENSE glyph.toml \
  docs/glossary.md docs/plain.md; do
  put "$f" 'first'
done
commit base

package() {
  n=$((n + 1))
  dir="$work/$n"
  cp -R "$work/template" "$dir"
}

# expect <name> <true|false> <reason, a fixed string> — runs the script with the
# EVENT_NAME, BASE_REF and SHA in `event`, `base_ref` and `sha`. The reason must
# be in the log and in the job summary.
expect() {
  local name="$1" want="$2" why="$3" out rc=0 got
  : > "$work/output"
  : > "$work/summary"
  out="$(cd "$dir" && EVENT_NAME="$event" BASE_REF="$base_ref" SHA="$sha" \
    GITHUB_OUTPUT="$work/output" GITHUB_STEP_SUMMARY="$work/summary" bash "$script" 2>&1)" || rc=$?
  got="$(cat "$work/output")"
  if [ "$rc" -eq 0 ] && [ "$got" = "build=$want" ] && grep -qF -e "$why" <<< "$out" &&
    grep -qF -e "build=$want" "$work/summary" && grep -qF -e "$why" "$work/summary"; then
    echo "ok   - $name"
  else
    echo "FAIL - $name (want build=$want because \"$why\")"
    echo "       rc=$rc output: $got"
    echo "       log: $out"
    echo "       summary: $(cat "$work/summary")"
    fails=$((fails + 1))
  fi
}

# start a pull request; its commits go on the branch `pr`
open_pr() { package; g switch -q -c pr; }

# merge it the way GitHub builds github.sha: base first, head second
merged() {
  g switch -q main
  g merge -q --no-ff -m merge pr
  event=pull_request base_ref=main sha="$(g rev-parse HEAD)"
}

# pr <name> <want> <reason> <path>... — a pull request that changes the paths
pr() {
  local name="$1" want="$2" why="$3" f
  shift 3
  open_pr
  for f in "$@"; do put "$f"; done
  commit change
  merged
  expect "pull request: $name" "$want" "$why"
}

none="the pull request changes no file that the build reads"
reads="changed, and the build reads it"
unlisted="changed, and unread() in scripts/build-scope.sh does not list it"

# --- pull_request: what may be skipped, and its nearest neighbour ------------
pr "CLAUDE.md alone skips" false "$none" CLAUDE.md
pr "a document under docs/ skips" false "$none" docs/plain.md
pr "a new document skips" false "$none" docs/new.md
pr "a document beside the patches skips" false "$none" patches/zmk/README.md
pr "a patch builds" true "patches/zmk/vkey-report.patch $reads" patches/zmk/vkey-report.patch
pr "a new patch for another tree builds" true "patches/zephyr/new.patch $reads" patches/zephyr/new.patch
pr "a document under config/ builds" true "config/NOTES.md $reads" config/NOTES.md
pr "the keymap builds" true "config/imprint.keymap $reads" config/imprint.keymap
pr "a conf builds" true "config/imprint.conf $reads" config/imprint.conf
pr "the west manifest builds" true "config/west.yml $reads" config/west.yml
pr "a new file below config/ builds" true "config/boards/shields/new/new.overlay $reads" config/boards/shields/new/new.overlay
pr "build.yaml builds" true "build.yaml $reads" build.yaml
pr "a document beside the keymap builds" true "config/imprint.keymap $reads" CLAUDE.md config/imprint.keymap
pr "LICENSE and glyph.toml skip" false "$none" LICENSE glyph.toml
pr "a LICENSE below the root builds" true "vendor/LICENSE $unlisted" vendor/LICENSE
pr "a file of no known kind builds" true ".gitignore $unlisted" .gitignore
pr "a new file at the root builds" true "Kconfig $unlisted" Kconfig
pr "a new directory builds" true "boards/shields/new/new.overlay $unlisted" boards/shields/new/new.overlay
pr "keymap-drawer's files skip" false "$none" keymap-drawer/imprint.svg keymap_drawer.config.yaml
pr "the sprite files and the editor's settings skip" false "$none" assets/sprite-name.py .vscode/settings.json
pr "the keymap test skips" false "$none" tests/keymap/native_sim.keymap
pr "another test directory builds" true "tests/other/native_sim.conf $unlisted" tests/other/native_sim.conf

# --- pull_request: workflows and scripts -------------------------------------
pr "a workflow that is not the build's skips" false "$none" .github/workflows/release.yml
pr "a new workflow and the other files of .github/ skip" false "$none" .github/workflows/new.yml .github/dependabot.yml
pr "build.yml builds" true ".github/workflows/build.yml $reads" .github/workflows/build.yml
pr "zmk-build.yml builds" true ".github/workflows/zmk-build.yml $reads" .github/workflows/zmk-build.yml
pr "the rule itself builds" true "scripts/build-scope.sh $reads" scripts/build-scope.sh
pr "the rule's table test skips" false "$none" tests/build-scope.test.sh
pr "zmk-west.sh builds" true "scripts/zmk-west.sh $reads" scripts/zmk-west.sh
pr "stamp.py builds" true "scripts/stamp.py $reads" scripts/stamp.py
pr "image_diff.py builds" true "scripts/image_diff.py $reads" scripts/image_diff.py
pr "the scripts that run on the Mac skip" false "$none" scripts/build-zmk.sh scripts/dongle.py \
  scripts/flash-dongle.sh scripts/gen-vkey-aliases.py scripts/test_serial_log.py
pr "a new unit test and a new flash script skip" false "$none" scripts/test_new.py scripts/flash-new.sh
pr "a script that the list does not know builds" true "scripts/new.py $unlisted" scripts/new.py
pr "a script beside the Mac's builds when the list does not know it" true "scripts/dongle_new.py $unlisted" scripts/dongle.py scripts/dongle_new.py

# --- pull_request: removals, moves and names ---------------------------------
open_pr
g rm -q config/imprint.conf
commit "remove a conf"
merged
expect "pull request: the removal of a conf builds" true "config/imprint.conf $reads"

open_pr
g rm -q docs/plain.md
commit "remove a document"
merged
expect "pull request: the removal of a document skips" false "$none"

open_pr
g mv config/imprint.keymap docs/imprint.md
commit "move the keymap"
merged
expect "pull request: the keymap moved to docs/ builds" true "config/imprint.keymap $reads"

open_pr
g mv docs/plain.md config/plain.md
commit "move a document"
merged
expect "pull request: a document moved into config/ builds" true "config/plain.md $reads"

open_pr
put "docs/用語 集.md"
commit "a name with a space and Japanese"
merged
expect "pull request: a name with a space and Japanese skips" false "$none"

open_pr
put $'a\n::error::b.toml'
commit "a name that would be a runner command"
merged
expect "pull request: a newline in a name does not start a log line" true "\$'a\\n::error::b.toml' changed"

# --- pull_request: which commits are compared --------------------------------
open_pr
put CLAUDE.md
commit change
g switch -q main
put config/imprint.keymap
commit "the base moves on"
merged
expect "pull request: a keymap the base changed meanwhile does not count" false "$none"

open_pr
put config/imprint.keymap
commit "keymap first"
put CLAUDE.md
commit "document last"
merged
expect "pull request: a keymap in an earlier commit counts" true "config/imprint.keymap $reads"

open_pr
put config/imprint.keymap
commit "change the keymap"
g revert --no-edit HEAD > /dev/null
put CLAUDE.md
commit "document last"
merged
expect "pull request: a keymap changed and changed back does not count" false "$none"

open_pr
commit "empty"
merged
expect "pull request: one that changes nothing builds" true "changes no file"

open_pr
put CLAUDE.md
commit change
event=pull_request sha="$(g rev-parse HEAD)"
expect "pull request: a commit that is not the merge builds" true "is not a merge commit"

pr "the control for the cases below skips" false "$none" CLAUDE.md
base_ref=wo/other
expect "pull request: one to another branch builds" true "only a pull request to main can skip the build, and the base is 'wo/other'"
base_ref=""
expect "pull request: one with no base named builds" true "only a pull request to main can skip the build, and the base is ''"
base_ref=main
full="$dir" good="$sha"
git clone -q --depth 1 "file://$full" "$work/shallow"
dir="$work/shallow"
expect "pull request: a checkout without the parents builds" true "is not a merge commit, or its parents are not fetched"
git clone -q --depth 2 "file://$full" "$work/depth2"
dir="$work/depth2"
expect "pull request: a checkout of depth 2 holds what the rule compares" false "$none"
dir="$full" sha=""
expect "pull request: an empty SHA builds" true "cannot resolve the commit under test ''"
sha=1111111111111111111111111111111111111111
expect "pull request: a SHA that is not in the checkout builds" true "cannot resolve the commit under test"
mkdir -p "$work/empty"
dir="$work/empty" sha="$good"
expect "outside a repository builds" true "cannot resolve the commit under test"

# A git whose one subcommand fails, and a mktemp whose file cannot be read back,
# in front of the real ones.
real_git="$(command -v git)" real_mktemp="$(command -v mktemp)"
mkdir -p "$work/bin"
cat > "$work/bin/git" << STUB
#!/usr/bin/env bash
if [ "\$1" = "\${GIT_FAILS:-}" ]; then echo "fatal: stub" >&2; exit 128; fi
exec "$real_git" "\$@"
STUB
cat > "$work/bin/mktemp" << STUB
#!/usr/bin/env bash
file="\$("$real_mktemp" "\$@")" && chmod "\${MKTEMP_MODE:-600}" "\$file" && echo "\$file"
STUB
chmod +x "$work/bin/git" "$work/bin/mktemp"
dir="$full" sha="$good"
path="$PATH"
export PATH="$work/bin:$path"
expect "the stubs alone change nothing" false "$none"
export GIT_FAILS=diff-tree
expect "a diff that git cannot read builds" true "git cannot compare"
export GIT_FAILS=rev-parse
expect "a git that cannot resolve a commit builds" true "cannot resolve the commit under test"
unset GIT_FAILS
export MKTEMP_MODE=200
expect "a list of changed files that cannot be read back builds" true "cannot read the list of changed files"
unset MKTEMP_MODE
export PATH="$path"

# --- other events ------------------------------------------------------------
# The commit is the control's, a skip for a pull request, so each `true` below
# comes from the event alone.
for event in schedule workflow_dispatch push pull_request_target ""; do
  expect "the event '$event' builds" true "only a pull request can skip the build, and the event is '$event'"
done

# --- the filter and the usage ------------------------------------------------
got="$(printf '%s\0' CLAUDE.md config/imprint.conf 'docs/a b.md' .gitignore scripts/dongle.py scripts/stamp.py |
  bash "$script" unread | tr '\0' '\n')"
want=$'CLAUDE.md\ndocs/a b.md\nscripts/dongle.py'
if [ "$got" = "$want" ]; then
  echo "ok   - unread passes the paths that the build does not read, and no other"
else
  echo "FAIL - unread passes the paths that the build does not read, and no other"
  echo "       got: $got"
  fails=$((fails + 1))
fi

: > "$work/output"
rc=0
GITHUB_OUTPUT="$work/output" bash "$script" unknown > /dev/null 2>&1 || rc=$?
if [ "$rc" -eq 2 ] && [ ! -s "$work/output" ]; then
  echo "ok   - an unknown argument is a usage error that decides nothing"
else
  echo "FAIL - an unknown argument is a usage error that decides nothing (rc=$rc, output: $(cat "$work/output"))"
  fails=$((fails + 1))
fi

echo
if [ "$fails" -eq 0 ]; then echo "all build-scope cases passed"; else echo "$fails case(s) failed"; exit 1; fi
