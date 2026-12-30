#!/usr/bin/env python3
"""Makes a new engine/rspk from a finished RSPK build. This is how a new version of the cards or rules gets into the battler.

    make rspk                              in the RSPK repo first
    python3 engine/pack.py TREE            TREE is RSPK/build/ex

The repo has no ROM. This keeps only the tables that the duel code reads (about 0.6 of 32 MB) in data.xz, and leaves out pictures, music, maps
and the game's own code. Afterwards it plays duels with the whole game file and with data.xz, and stops if any of them differ.
Needs gcc, ld and ar for the PC.
"""
import bisect, concurrent.futures, hashlib, json, lzma, os, random, shutil, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); RSPK = HERE + "/rspk"; sys.path.insert(0, HERE)
import build, duels
ROM, CARDS_BLOCK = 0x8000000, 0x100000      # the tables of cards, moves, effects and texts lie together after gCards
WINDOW = 8192                               # kept after the start of any older table, whose length isn't known
SKIP = ("gMaps", "gSprites", "gSpriteBob", "gMusic_event_duel_theme")      # only used by code that never runs in the engine

def tables(rom, syms, used):
    """The game file with everything empty that the duel code doesn't read"""
    first = syms["gCards"]; last = min([first + CARDS_BLOCK] + [a for n, a in syms.items() if n.startswith("gCardArt") and a > first]); end = ROM + len(rom)
    places = sorted({a for a in syms.values() if ROM <= a < end} | {end}); skip = {syms.get(n) for n in SKIP}
    todo = [a for a in used if ROM <= a < end and a not in skip] + [syms["gCardsEnd"]]; seen, out = set(), bytearray(len(rom))
    while todo:
        a = todo.pop()
        if first <= a < last: i = bisect.bisect_right(places, a) - 1; start, stop = places[i], places[i + 1]
        else: start, stop = a, min(end, a + WINDOW)
        if start in seen: continue
        seen.add(start); out[start - ROM:stop - ROM] = rom[start - ROM:stop - ROM]
        if first <= start < last:           # follow the pointers: card -> attacks -> effects, texts
            for o in range((start + 3 & ~3) - ROM, stop - ROM - 3, 4):
                w, = struct.unpack_from("<I", rom, o)
                if first <= w < last: todo.append(w)
    return bytes(out)

def compare(whole, packed, count):
    """Both must play the same duels, move for move"""
    decks = [d["cards"] for d in duels.Game(whole).decks]; r = random.Random(1); duels.NETS[:] = [RSPK + "/true.net"]
    best = json.load(open(RSPK + "/true.json")); jobs = [(r.choice(decks), r.choice(decks), r.getrandbits(32), k % 25 == 0) for k in range(count)]
    def one(j):
        out = []
        for f in (whole, packed):
            p = duels.Runner(f); out.append(p.play(duels.pack(*j[:3], best if j[3] else duels.STOCK, duels.STOCK, trace=1, wild=0 if j[3] else 40), trace=1)); p.stop()
        return out[0] != out[1] or out[0][0] is None
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool: return sum(pool.map(one, jobs))

def main():
    if len(sys.argv) != 2: sys.exit(__doc__)
    tree = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory() as tmp:
        new, small = tmp + "/new", tmp + "/small"
        subprocess.run([sys.executable, HERE + "/build.py", tree, new], check=True)
        info = json.load(open(new + "/info.json")); used = info.pop("used"); rom = open(new + "/rom", "rb").read()
        data = tables(rom, build.elf(tree + "/build/c/tcgadvanced.elf")[2], used); info["rom"] = hashlib.sha1(data).hexdigest()
        shutil.copytree(new, small); json.dump(info, open(small + "/info.json", "w")); os.remove(small + "/rom")
        open(small + "/data.xz", "wb").write(lzma.compress(data, preset=9)); duels.unpack(small)
        print("Playing test duels ...", flush=True); bad = compare(new, small, 1000)
        if bad: sys.exit("%d of 1000 duels differ, so the data file lacks a table that the code reads. Nothing was changed." % bad)
        for f in ("runner", "ram", "decks.txt", "info.json", "data.xz"): shutil.copy(small + "/" + f, RSPK)
        if os.path.exists(RSPK + "/rom"): os.remove(RSPK + "/rom")
        duels.unpack(RSPK); print("1000 test duels are the same. engine/rspk is new, data.xz has %d KB" % (os.path.getsize(RSPK + "/data.xz") // 1024))

if __name__ == "__main__":
    main()
