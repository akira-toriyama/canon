#!/usr/bin/env python3
"""The name the Prospector Dongle shows above its HP bar for a sprite GIF of a
local build (scripts/build-zmk.sh --sprite), printed on stdout:

  assets/sprite-name.py --tools <zmk-vfx-beacon>/tools [--sender-config <sender.json>] <gif>

A GIF named `<number>.gif` takes its name from the name dictionary, the CSV
`names` of the sprite sender's config (--sender-config, else
$SPRITE_SENDER_CONFIG, which dotfiles sets), by the rule the sender runs by:
name_dictionary.py of --tools, the tools/ of the zmk-vfx-beacon tree that the
build reads. Nothing of that rule is written here.

Without a config, with a GIF of another name, a name dictionary with no name of
the number that fits, a config without a usable `names`, or a CSV that
name_dictionary.py refuses, the name is the GIF's file name (projects t-er81):
its extension dropped (`.gif` alone leaves nothing), spaces and tabs trimmed at
both ends, the first letter upper-cased ("my sprite.gif" -> "My sprite"), cut to
the bytes a sprite pack's name holds and trimmed again. So `<number>.gif` then
shows the number. At those last two the sender's daily run sends nothing (a CSV
it cannot read skips the day, exit 1; a CSV the tool rejects is a config error
like a `names` that is no path, exit 2; a config without `names` is none, and
the number is the name), where a build falls back and says so. Only
`names` is read: a config the sender refuses for another key (`front`, `state`,
`back`, `range`, `device`, or a key it does not know) still gives the name
dictionary's name, with no word of the refusal.

No name has a double quote, a backslash or "??", which the sender's rule allows:
Kconfig would need escaping, and "??x" is a C trigraph in autoconf.h. A name
dictionary's name with one counts as one that does not fit. A file name with
one, or with anything outside printable ASCII, is an error (exit 2), so a build
never shows a wrong name.

One line on stderr says whether the name is katakana or ASCII, as the sender's
log does, and why a build fell back to the file name; never the name or its
length (matched against the public list of names, a rare length narrows the
subject down to a few). For a GIF of the collection the alphabet still says
whether the katakana name fit, a fact about the name, so the line stays out of
commits, PRs and docs like the name. stdout is UTF-8 whatever the locale.

build-zmk.sh passes the name to zmk-vfx-beacon as CONFIG_BEACON_SPRITE_NAME, whose
sprite_pack.py checks it again. Committed, like assets/README.md: the two
exceptions to the ignore rule on assets/, while the personal files live off the
repository. The name names the subject, so never paste the output into a commit,
a PR or a doc; the messages name neither the file nor the name for the same
reason. Standard library only, macOS /usr/bin/python3 (3.9).
"""
import argparse
import json
import os
import re
import sys

CONFIG_ENV = "SPRITE_SENDER_CONFIG"


class NameError_(ValueError):
    """The file name gives no name (exit 2)."""


class Parser(argparse.ArgumentParser):
    """argparse's errors echo the arguments, and a GIF's path names its subject."""

    def error(self, message):
        self.exit(2, "usage: sprite-name.py --tools <zmk-vfx-beacon>/tools [--sender-config <sender.json>] <gif>\n")


def note(why):
    print("sprite-name: %s" % why, file=sys.stderr)


def kconfig_takes(name):
    return '"' not in name and "\\" not in name and "??" not in name


def from_file_name(file_name, name_bytes):
    """The name from the GIF's file name; NameError_ when it gives none."""
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    name = stem.strip(" \t")
    if not name:
        raise NameError_("the GIF's file name leaves no name")
    if not all(" " <= c <= "~" for c in name) or not kconfig_takes(name):
        raise NameError_('the GIF\'s file name must be printable ASCII on one line without a '
                         'double quote, a backslash or "??"')
    name = (name[0].upper() + name[1:])[:name_bytes].strip(" \t")
    if not name:
        raise NameError_("the GIF's file name leaves no name")
    return name


def from_dictionary(gif, config_path, rule):
    """(the name of the GIF or None, why the build falls back to the file name
    or None), by rule, the name_dictionary module. A GIF of the collection whose
    number gives no name that fits is no config's fault and gives no reason."""
    match = re.fullmatch(r"([1-9][0-9]*)\.gif", os.path.basename(gif))
    if match is None:
        return None, "the GIF's file name is no number"
    if not config_path:
        return None, "no sender config (--sender-config or $%s)" % CONFIG_ENV
    config_path = os.path.abspath(config_path)
    try:
        with open(config_path, encoding="utf-8-sig") as f:
            config = json.load(f)
    except OSError:
        return None, "cannot read the sender config"
    except (ValueError, RecursionError):
        return None, "the sender config is not JSON"
    csv_path = config.get("names") if isinstance(config, dict) else None
    if not isinstance(csv_path, str) or not csv_path:
        return None, "the sender config names no name dictionary"
    try:
        names = rule.read_names(os.path.normpath(os.path.join(os.path.dirname(config_path), csv_path)))
    except rule.DictionaryError as e:
        if isinstance(e.__context__, OSError):
            return None, "cannot read the name dictionary"
        return None, "the name dictionary is not the CSV the sender reads"
    species = names.get(int(match.group(1)), {})
    # Filtered before the rule picks: a Japanese name that Kconfig refuses must leave the English one.
    return rule.sprite_name({language: name for language, name in species.items() if kconfig_takes(name)}), None


def main(argv):
    parser = Parser(description="the sprite name of a local build's GIF")
    parser.add_argument("--tools", required=True, help="the tools/ directory of the zmk-vfx-beacon tree the build reads")
    parser.add_argument("--sender-config", default=os.environ.get(CONFIG_ENV), help="the sprite sender's sender.json")
    parser.add_argument("gif")
    args = parser.parse_args(argv)
    if not args.gif:
        parser.error("")
    sys.path.insert(0, os.path.abspath(args.tools))
    try:
        import name_dictionary
        import sprite_pack
    except ImportError:
        note("--tools holds no name_dictionary.py and sprite_pack.py, zmk-vfx-beacon's name rule")
        return 2
    gif = os.path.abspath(args.gif)
    name, problem = from_dictionary(gif, args.sender_config, name_dictionary)
    if name is None:
        try:
            name = from_file_name(os.path.basename(gif), sprite_pack.NAME_BYTES)
        except NameError_ as e:
            note(str(e))
            return 2
    if problem:
        note("ASCII from the file name (%s)" % problem)
    elif name.isascii():
        note("ASCII")
    else:
        note("katakana from the name dictionary")
    sys.stdout.buffer.write((name + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
