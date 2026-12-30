#!/usr/bin/env python3
"""Refuse files that must not be in the repo: ROMs, saves and generated files.

python3 tools/check_repo.py            checks everything git tracks
python3 tools/check_repo.py --staged   checks what the next commit adds
"""
import subprocess
import sys

BAD_ENDINGS = (".gba", ".sav", ".srm", ".state", ".elf", ".o", ".pyc")
BAD_FOLDERS = ("build/", "extracted/", "data/custom/")
LOGO = bytes.fromhex("24ffae51699aa221")  # every GBA ROM has this at offset 4
MAX_SIZE = 5_000_000
SMALLEST_ROM = 100_000


def git(*args, **kw):
    return subprocess.run(("git",) + args, check=True, stdout=subprocess.PIPE, **kw).stdout


def sizes(names):
    """Size of each file as staged, from one git process for all of them."""
    ask = "".join(":%s\n" % n for n in names).encode()
    out = git("cat-file", "--batch-check=%(objectsize)", input=ask).decode().split("\n")
    return [int(x) for x in out[:len(names)]]


def main():
    if "--staged" in sys.argv:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        out = git("ls-files", "-z")
    problems = []
    names = [n for n in out.decode().split("\0") if n]
    for name, size in zip(names, sizes(names)):
        if name.lower().endswith(BAD_ENDINGS) or name.startswith(BAD_FOLDERS) or "__pycache__/" in name:
            problems.append(name + ": a ROM, save or generated file")
            continue
        if size > MAX_SIZE:
            problems.append(name + ": larger than 5 MB")
        elif size >= SMALLEST_ROM and git("cat-file", "blob", ":" + name)[4:12] == LOGO:
            problems.append(name + ": this is a GBA ROM")
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        sys.exit("Remove these from the commit: git restore --staged FILE")


main()
