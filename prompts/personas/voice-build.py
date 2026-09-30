#!/usr/bin/env python3
"""voice-build.py — assemble the voice system prompts from shared + per-surface sources.

ONE WRITER. This script is the only thing that should ever write car-voice.md,
pocket-voice.md or pocket-voice-other.md. Those three are GENERATED files: edit
_voice-common.md or _voice-<surface>.md and re-run this. Hand-edits to a generated file
are lost on the next build — the house rule for derived files is "never hand-edit a
mirror".

    python3 voice-build.py              # write the generated files in place
    python3 voice-build.py --out DIR    # write them somewhere else (staging)
    python3 voice-build.py --check      # verify the on-disk files match the sources
    python3 voice-build.py --diff DIR   # show assembled bodies vs another directory's
    python3 voice-build.py --src DIR    # read the sources from DIR (default: here)

The --src option exists so the builder can also be run from the exec sandbox during
development, where only the sandbox area is executable and writable.

Run it as root on the host that owns the personas directory: it writes into it, which is
outside the sandbox's writable area (the single-writer rule).

    pct exec 111 -- python3 prompts/personas/voice-build.py
"""
import argparse
import difflib
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SEPARATOR = "==="
DEFAULT_PERSON = {"name": "{{USER_NAME}}", "subj": "they", "obj": "them", "poss": "their"}
PERSON_KEYS = ("name", "subj", "obj", "poss")
COMMON = "_voice-common.md"
BUILD_DATE = "2026-09-26"

SURFACES = [
    dict(out="car-voice.md", src="_voice-car.md", person=DEFAULT_PERSON,
         title="Car Voice — Sentra Car Satellite system prompt",
         tags="voice,car,sentra-car,persona,tts,driving-mode",
         where="the deployed prompt path on the device (see addons/voice-satellite)",
         note="The car is a single-user device: {name}-style placeholders are substituted "
              "at BUILD time."),
    dict(out="pocket-voice.md", src="_voice-pocket.md", person=DEFAULT_PERSON,
         title="Pocket Voice — default profile system prompt",
         tags="voice,pocket-voice,persona,tts",
         where="read directly by voice-endpoint.py (:8100) — no deploy step",
         note="Default profile: placeholders are substituted at BUILD time."),
    dict(out="pocket-voice-other.md", src="_voice-pocket.md", person=None,
         title="Pocket Voice — second person system prompt (templated)",
         tags="voice,pocket-voice,persona,tts,templated",
         where="read directly by voice-endpoint.py for any NON-default account",
         note="Placeholders {name} {subj} {obj} {poss} are LEFT INTACT and substituted per "
              "account at RUNTIME by the endpoint."),
]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def body_of(text):
    """Everything below the first line that is exactly '===' (whole line)."""
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.strip() == SEPARATOR:
            return "\n".join(lines[i + 1:]).strip()
    return text.strip()


def parse_slots(text):
    """Split a surface source body into {NAME: text} on lines that are exactly [[NAME]]."""
    slots, cur, buf = {}, None, []
    for line in text.split("\n"):
        s = line.strip()
        if (s.startswith("[[") and s.endswith("]]")
                and s[2:-2].replace("_", "").isalpha()):
            if cur is not None:
                slots[cur] = "\n".join(buf).strip()
            cur = s[2:-2]
            buf = []
        else:
            if cur is None and s:
                raise SystemExit("  !! content before the first [[SLOT]] marker: %r" % s[:60])
            if cur is not None:
                buf.append(line)
    if cur is not None:
        slots[cur] = "\n".join(buf).strip()
    return slots


def substitute(text, person):
    for k in PERSON_KEYS:
        text = text.replace("{%s}" % k, person[k])
    return text


def find_slots(text):
    """Every [[NAME]] in `text`, wherever it sits — the template uses some INLINE
    (e.g. "* WRITE ACCESS: [[WRITE_ACCESS]]", "...inspect [[DEVICE]]."), so a
    line-based scan would miss them. No regex, deliberately."""
    found = set()
    i = 0
    while True:
        a = text.find("[[", i)
        if a < 0:
            break
        b = text.find("]]", a)
        if b < 0:
            break
        name = text[a + 2:b].strip()
        if name.replace("_", "").isalpha():
            found.add(name)
        i = b + 2
    return found


def header(surface, body_sha):
    return (
        "# {title} — v1.0 ({date})\n"
        "# status: active\n"
        "# category: persona\n"
        "# model: any\n"
        "# tags: {tags}\n"
        "#\n"
        "# *** GENERATED FILE — DO NOT HAND-EDIT. ***\n"
        "# Product of voice-build.py, assembled from:\n"
        "#     _voice-common.md  +  {src}\n"
        "# Edit those two, then re-run the builder. Hand-edits here are lost.\n"
        "# {note}\n"
        "# read by: {where}\n"
        "# body sha16: {sha}\n"
        "# changelog:\n"
        "#   v1.0 ({date}) — first generated release; merges the three near-identical voice\n"
        "#                       prompts into one shared template + per-surface slots.\n"
        "===\n"
    ).format(date=BUILD_DATE, sha=body_sha, **surface)


def build(src_dir):
    """Returns [(out_path_basename, full_text, body_sha)] or raises."""
    common = body_of(read(os.path.join(src_dir, COMMON)))
    tpl_slots = find_slots(common)

    out = []
    for s in SURFACES:
        src_body = body_of(read(os.path.join(src_dir, s["src"])))
        slots = parse_slots(src_body)

        missing = tpl_slots - set(slots)
        extra = set(slots) - tpl_slots
        if missing:
            raise SystemExit("  !! %s is missing slot(s): %s" % (s["src"], sorted(missing)))
        if extra:
            raise SystemExit("  !! %s has unused slot(s): %s" % (s["src"], sorted(extra)))

        body = common
        for k in sorted(tpl_slots):
            body = body.replace("[[%s]]" % k, slots[k])

        if "[[" in body:
            raise SystemExit("  !! %s: unsubstituted [[...]] left in the output" % s["out"])

        if s["person"]:
            body = substitute(body, s["person"])
            leftovers = [k for k in PERSON_KEYS if ("{%s}" % k) in body]
            if leftovers:
                raise SystemExit("  !! %s: unsubstituted person placeholders %s"
                                 % (s["out"], leftovers))
        else:
            absent = [k for k in PERSON_KEYS if ("{%s}" % k) not in body]
            if absent:
                raise SystemExit("  !! %s: templated output is missing placeholders %s"
                                 % (s["out"], absent))

        body = body.strip()
        text = header(s, sha16(body)) + body + "\n"
        out.append((s["out"], text, sha16(body)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=HERE,
                    help="directory holding the sources (default: this script's dir)")
    ap.add_argument("--out", default=None,
                    help="directory to write into (default: the --src directory)")
    ap.add_argument("--check", action="store_true",
                    help="do not write; report whether on-disk files match the sources")
    ap.add_argument("--diff", metavar="DIR",
                    help="show the assembled BODY against DIR/<file> (headers ignored)")
    args = ap.parse_args()
    out_dir = args.out or args.src

    built = build(args.src)

    if args.diff:
        print("ASSEMBLED (new)  vs  %s  — body only, headers ignored\n" % args.diff)
        for name, text, _ in built:
            other = os.path.join(args.diff, name)
            if not os.path.exists(other):
                print("=== %s: no file to compare ===\n" % name)
                continue
            new_body = body_of(text)
            old_body = body_of(read(other))
            if new_body == old_body:
                print("=== %s: IDENTICAL ===\n" % name)
                continue
            d = difflib.unified_diff(
                old_body.split("\n"), new_body.split("\n"),
                fromfile="%s (TODAY, what the agent reads)" % name,
                tofile="%s (NEW, assembled)" % name, lineterm="")
            print("\n".join(d))
            print()
        return 0

    if args.check:
        bad = 0
        for name, text, sha in built:
            path = os.path.join(out_dir, name)
            if not os.path.exists(path):
                print("   MISSING  %s" % name); bad += 1; continue
            if read(path) == text:
                print("   OK       %s  body sha16 %s" % (name, sha))
            else:
                print("   DRIFT    %s  (on-disk file differs from the sources)" % name); bad += 1
        print("\n" + ("all generated files match their sources" if not bad
                      else "%d file(s) drifted — re-run the builder" % bad))
        return 1 if bad else 0

    os.makedirs(out_dir, exist_ok=True)
    print("writing to %s\n" % out_dir)
    for name, text, sha in built:
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print("   %-24s %5d bytes  body %5d ch  sha16 %s"
              % (name, len(text.encode("utf-8")), len(body_of(text)), sha))
    return 0


if __name__ == "__main__":
    sys.exit(main())