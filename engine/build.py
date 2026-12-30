#!/usr/bin/env python3
"""Compiles the duel code of a finished GBA build for the PC.

    python3 engine/build.py TREE OUT     TREE is a source tree where the game has been built, such as RSPK/build/ex

OUT gets `runner` (the duel program), `rom` (the game file), `ram` (the memory at the start) and `info.json`.
Needs only gcc, ld and ar for the PC. No 32-bit libraries.
"""
import concurrent.futures, glob, hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FLAGS = """-m32 -march=x86-64-v2 -mno-sse -O2 -std=gnu17 -w -fsigned-char -fno-strict-aliasing -fwrapv -ffreestanding -fno-builtin
    -fno-delete-null-pointer-checks -fno-tree-loop-distribute-patterns -fno-pic -fno-pie -fno-stack-protector -fcf-protection=none
    -fno-asynchronous-unwind-tables""".split()


def elf(path):
    """Sections and symbols of the GBA build"""
    d = open(path, "rb").read()
    off, = struct.unpack_from("<I", d, 32); size, count = struct.unpack_from("<HH", d, 46)
    secs = [struct.unpack_from("<10I", d, off + size * i) for i in range(count)]
    syms = {}
    for s in secs:
        if s[1] == 2:
            names = secs[s[6]][4]
            for o in range(s[4], s[4] + s[5], 16):
                n, value = struct.unpack_from("<II", d, o)
                name = d[names + n:d.index(b"\0", names + n)].decode()
                if name and name[0] != "$": syms.setdefault(name, value)
    return d, secs, syms


SMALL = re.compile(r"^(bool|_Bool|byte|uchar|undefined1|undefined2|ushort|short|char|u8|u16|s16|sbyte)( [A-Za-z]\w*\([^;]*)$", re.M)


def whole_results(text):
    """A GBA function leaves its result in a whole register. A PC function that returns a byte sets only that byte,
    and much of the code reads the whole register. So let these functions return an int of the same value."""
    m = SMALL.search(text)
    if not m: return text
    text = text[:m.start()] + "int" + m[2] + text[m.end():]
    return text[:m.start()] + re.sub(r"\breturn ([^;]+);", lambda r: "return (%s)(%s);" % (m[1], r[1]), text[m.start():])


def fixed(name, text):
    """whole_results, and one function that leaves its second argument in a register for the next one"""
    if name == "Slot_HasOwner.c" and "int Slot_HasOwner(int param_1)" in text:
        text = text.replace("int Slot_HasOwner(int param_1)", "int Slot_HasOwner(int param_1, int owner)").replace("* 0x30);", "* 0x30, owner);")
    if name == "Ex_Rules.c":
        # Most of the RSPK rules look through every card in play for a Body of some kind. host.c knows which kinds
        # the two decks have, so the search for any other kind can stop at once. The outcome is the same.
        old = "const Effect *Ex_Next(Walk *w)\n{\n"
        if old in text: text = text.replace(old, "extern unsigned char gKinds[256];\n" + old + "    if (!gKinds[w->kind & 255]) return 0;\n")
        else: print("Note: Ex_Next has changed, so duels run slower than they could")
        # and gHas says it for each card, so NextSource only stops at the cards that can matter
        for o, n in (("static int NextSource(Walk *w)\n{\n", "extern unsigned long long gHas[2048];\nstatic int NextSource(Walk *w)\n{\n    unsigned long long want = 1ULL << (w->kind & 63);\n"),
                     ("        while (w->part < 4) {\n", "        if (!(gHas[c - gCards] & want) && w->part < 4) w->part = 4;\n        while (w->part < 4) {\n"),
                     ("            } else if (gCards[card].stage && gCards[card].effectCount) {\n                w->card = card;", "            } else if (gHas[card] & want && gCards[card].stage && gCards[card].effectCount) {\n                w->card = card;")):
            if text.count(o) == 1: text = text.replace(o, n)
            else: print("Note: NextSource has changed, so duels run slower than they could")
    return whole_results(text)


def run(cmd, quiet=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode and not quiet: sys.exit(" ".join(cmd[:2]) + " ... " + cmd[-1] + "\n" + r.stderr[:3000])
    return r


def main():
    tree, out = map(os.path.abspath, sys.argv[1:3])
    rom, gba = tree + "/tcgadvanced_c.gba", tree + "/build/c/tcgadvanced.elf"
    for f in (rom, gba):
        if not os.path.exists(f): sys.exit("Build the game first. Missing: " + f)
    d, secs, syms = elf(gba)
    os.makedirs(out, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [("c", f, ["-I" + tree + "/src/c", "-I" + tree + "/build/c"]) for f in glob.glob(tree + "/src/c/*.c")]
        jobs += [("m", f, ["-DMODDABLE=1", "-DC_BUILD=1"]) for f in glob.glob(tree + "/src/matched/*.c")]
        jobs += [("x", tree + "/src/mod/effects.c", [])]
        jobs += [("own", HERE + "/" + f, ["-I" + tree + "/src/mod"]) for f in ("host.c", "brain.c")]
        jobs += [("own", HERE + "/net.c", ["-msse2", "-march=x86-64-v3", "-O3", "-ffast-math", "-mstackrealign", "-fno-tree-loop-distribute-patterns"])]

        def compile_(job):
            kind, f, extra = job
            obj = "%s/%s_%s.o" % (tmp, kind, os.path.basename(f)[:-2])
            if kind != "own":
                text = open(f, encoding="utf-8").read(); new = fixed(os.path.basename(f), text)
                if new != text:
                    extra = extra + ["-I" + os.path.dirname(f)]; f = "%s/%s_%s" % (tmp, kind, os.path.basename(f))
                    open(f, "w", encoding="utf-8").write(new.replace('"../types.h"', '"%s/src/types.h"' % tree))
                    obj = f[:-2] + ".o"
            # A few drawing files are written for the GBA's processor only. The duel doesn't need them: the linker would say so.
            return obj if not run(["gcc", *FLAGS, *extra, "-c", "-o", obj, f], quiet=kind != "own").returncode else None
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            objs = [o for o in pool.map(compile_, jobs) if o]
        own = [o for o in objs if "/own_" in o]
        lib = tmp + "/game.a"
        run(["ar", "rcs", lib] + sorted(set(objs) - set(own)))
        link = ["ld", "-m", "elf_i386", "-static", "-z", "noexecstack", "-Ttext-segment=0x40000000", "--wrap=Ai_ScorePosition", "--wrap=Ai_ChooseForEffect", "--wrap=Ai_PickSmartAction", "--wrap=Ai_PickAction", "-o", out + "/runner.new"] + own + [lib]
        need = set(re.findall(r"undefined reference to [`'](\w+)'", run(link, quiet=True).stderr))
        # Tables and texts stay in the game file, at their GBA address. Code must come from C.
        code = [n for n in need if n not in syms or not re.match(r"g[A-Z_]|str_|UNK_", n)]
        if code: sys.exit("These functions have no C version for the PC: " + ", ".join(sorted(code)))
        used = sorted({syms[n] for n in need})
        link[1:1] = ["--defsym=%s=0x%X" % (n, syms[n]) for n in sorted(need)]
        run(link)
        os.replace(out + "/runner.new", out + "/runner")
    ram = bytearray(0x8000)
    for s in secs:
        if s[1] == 1 and 0x3000000 <= s[3] < 0x3008000: ram[s[3] - 0x3000000:s[3] - 0x3000000 + s[5]] = d[s[4]:s[4] + s[5]]
    open(out + "/ram", "wb").write(ram)
    shutil.copy(rom, out + "/rom")
    if os.path.exists(tree + "/mods/decks.txt"): shutil.copy(tree + "/mods/decks.txt", out + "/decks.txt")
    json.dump({"cards": syms["gCards"], "count": syms["CARD_COUNT"] if "CARD_COUNT" in syms else 0, "rom": hashlib.sha1(open(rom, "rb").read()).hexdigest(), "used": used},
              open(out + "/info.json", "w"))
    print("The duel engine is ready in " + out)


if __name__ == "__main__":
    main()
