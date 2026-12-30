#!/usr/bin/env python3
"""Battle Lab, decision chains. Four families of chains grow rule by rule, on tournament decks, in best-of-three matches.
Open chains.html to watch. Ctrl+C stops, every finished round is kept, and the next start goes on from there.

    python3 chains.py [PROCESSES]
"""
import json, math, multiprocessing as mp, os, random, shutil, signal, struct, sys, tempfile, time
import rules as R, duels
from lab import write as _write, HERE
import lab
OUT = lab.OUT = HERE + "/runs/" + os.environ.get("LAB", "chains"); SIZE = float(os.environ.get("SMALL", 1))
def z(n): return max(6, round(n * SIZE))
FAMILIES = {"From scratch": "Basic", "Handmade": "Handmade", "Card experts": "Handmade", "Wild": "Basic"}
ABOUT = {"From scratch": "started with only: play a Basic, attach, attack", "Handmade": "started with 43 rules written by hand", "Card experts": "the same start, but it mostly tries rules about single cards", "Wild": "a basic start, and it mostly tries invented and odd rules"}

# ---- Matches ----
def init(folder):
    global RUN, CARDS
    signal.signal(signal.SIGINT, signal.SIG_IGN); RUN = duels.Runner(folder); CARDS = [struct.pack("<60H", *d["cards"]) for d in R.DECKS]
def packed(brain): return struct.pack("<%di" % duels.SIZE, *duels.whole(brain))
def best_of_three(x, y, a, b, seed, fired=None):
    """Won 1, lost 0. x plays deck a. Both sides get the first seat in turn"""
    won = lost = 0
    for g in range(3):
        side = g & 1; s = struct.pack("<I4B", (seed + g * 0x9E3779B1) & 0xFFFFFFFF, 1, 1, 4 if fired is not None and not side else 0, 0)
        r = RUN.play(s + (y + x + CARDS[b] + CARDS[a] if side else x + y + CARDS[a] + CARDS[b]), 4 if fired is not None and not side else False)
        if fired is not None and not side:
            r, f = r
            if r:
                fired[-1] += 1
                for i, v in enumerate(f): fired[i] += v
        if r is None: continue
        if r[0] == side: won += 1
        elif r[0] == 1 - side: lost += 1
        if won == 2 or lost == 2: break
    return .5 if won == lost else float(won > lost)
def play(j):
    """Every battle is two matches with the decks changed over, so that a better deck gives nobody an edge"""
    x, ys, battles, count = j; fired = [0] * (duels.CHAIN_RULES + 1) if count else None
    out = [(best_of_three(x, ys[o], a, b, s, fired) + best_of_three(x, ys[o], b, a, s ^ 0x5bd1e995, fired)) / 2 for s, a, b, o in battles]
    return out, fired
def stat(v):
    n = len(v)
    if n < 2: return 0., 1.
    m = sum(v) / n; return m, math.sqrt((sum((x - m) ** 2 for x in v) + .05) / (n - 1) / n)

class Lab:
    def __init__(s, processes, folder):
        s.pool = mp.Pool(processes, init, (folder,)); s.t0 = time.time(); s.count = 0; s.rng = random.Random(); s.tally = {}
        try: s.st = json.load(open(OUT + "/state.json"))
        except (OSError, ValueError): s.st = dict(round=0, duels=0, families={n: dict(rules=[list(r) for r in R.START[k]], history=[], age=0) for n, k in FAMILIES.items()}, tried={}, log=[])
        s.was = s.st["duels"]
        try: s.champion = json.load(open(folder + "/start.json"))
        except OSError: s.champion = None
    def run(s, todo, count=False):
        """todo: (brain, opponents, battles). Returns the results of each battle, in order"""
        js, at = [], []
        for i, (x, ys, battles) in enumerate(todo):
            for k in range(0, len(battles), 8): js.append((x, ys, battles[k:k + 8], count)); at.append(i)
        out = [[] for _ in todo]; fired = [[0] * (duels.CHAIN_RULES + 1) for _ in todo] if count else None
        for i, (r, f) in zip(at, s.pool.imap(play, js, 1)):
            out[i] += r; s.count += round(4.9 * len(r))
            if count: fired[i] = [a + b for a, b in zip(fired[i], f)]
        return (out, fired) if count else out
    def battles(s, n, decks, opponents):
        d = sorted(decks); return [(s.rng.getrandbits(32), s.rng.choice(d), s.rng.choice(d), s.rng.randrange(opponents)) for _ in range(n)]

    # -- What to try next --
    def proposal(s, fam, chain):
        g = s.rng; q = g.random(); c = [list(r) for r in chain]; put = None
        wild, expert = fam == "Wild", fam == "Card experts"; lib, inv = (.22, .3) if wild else (.55, .08)
        def place(r):
            same = [i for i, x in enumerate(c) if x[1] == r[1]]; u = g.random()
            return 0 if u < (.6 if r[0] == R.NEVER or r[2] == 1 or r[4] == 1 else .25) else g.choice(same) + (g.random() < .3) if same and u < .8 else g.randrange(len(c) + 1)
        if q < lib and len(c) < duels.CHAIN_RULES - 4:
            for _ in range(30):
                if g.random() < .4 and s.good: key = g.choice(s.good); r = json.loads(key)
                else:
                    t = g.choice(R.L) if g.random() < .5 else g.choice([x for x in s.plain if not wild or x[0] == "Odd ideas"] if not expert else s.cardy); r = R.sample(t, g)
                if r not in c and (r[2] != 1 or g.random() < .25 + len(R.decks_for(r)) / 20): break
            k = place(r); c.insert(k, r); return c, "add", r, None, R.decks_for(r)
        if q < lib + inv and len(c) < duels.CHAIN_RULES - 4: r = R.invent(g); c.insert(place(r), r); return c, "add", r, None, R.decks_for(r)
        if q < lib + inv + .05:                                                      # borrow from another family
            o = g.choice([x for n, x in s.st["families"].items() if n != fam])["rules"]; r = list(g.choice(o))
            if r not in c and len(c) < duels.CHAIN_RULES - 4: c.insert(place(r), r); return c, "borrow", r, None, R.decks_for(r)
        i = g.randrange(len(c)); old = c[i]; q = g.random()
        if q < .55:
            r = R.tweak(old, g)
            if g.random() < .2 and len(c) < duels.CHAIN_RULES - 4: c.insert(i, r)
            else: c[i] = r
            return c, "change", r, old, R.decks_for(old) | R.decks_for(r)
        if q < .8 or len(c) < 4: c.pop(i); c.insert(g.randrange(len(c) + 1), old); return c, "move", old, None, R.decks_for(old)
        c.pop(i); return c, "remove", None, old, R.decks_for(old)

    def note(s, r, diffs):
        if r is None: return
        m = s.st["tried"].setdefault(json.dumps(r, separators=(",", ":")), [0, 0., 0., 0]); m[0] += len(diffs); m[1] += sum(diffs); m[2] += sum(x * x for x in diffs)

    def round(s, fam):
        st, f = s.st, s.st["families"][fam]; base = f["rules"]; everyone = set(range(len(R.DECKS)))
        T = [(k, v) for k, v in st["tried"].items()]; s.good = [k for k, v in T if v[1] > 0 and v[1] / v[0] > 1.2 * math.sqrt(v[2] + .05) / v[0]][-400:]
        s.plain = [t for t in R.L if t[0] in ("Bread and butter", "Odd ideas")] + [t for t in R.L if t[0] == "Staple cards"][:200]; s.cardy = [t for t in R.L if t[0] in ("Staple cards", "Pokemon")]
        others = [packed(R.brain(x["rules"])) for n, x in st["families"].items() if n != fam]; ys = [packed(duels.STOCK)] * 3 + others       # half against the original, half against the other families
        me = packed(R.brain(base)); props = []
        while len(props) < 96:
            p = s.proposal(fam, base)
            if p[0] != base and p[4]: props.append(p)
        def compare(ps, n):
            """Each idea and the chain as it is play the same battles, on decks where the idea can matter"""
            groups = {}; todo = []
            for p in ps:
                k = tuple(sorted(p[4]))
                if k not in groups: b = s.battles(n if len(k) > 1 else max(6, n // 2), k, len(ys)); groups[k] = (len(todo), b); todo.append((me, ys, b))
            first = len(todo)
            for p in ps: todo.append((packed(R.brain(p[0])), ys, groups[tuple(sorted(p[4]))][1]))
            r = s.run(todo); out = []
            for i, p in enumerate(ps): out.append([a - b for a, b in zip(r[first + i], r[groups[tuple(sorted(p[4]))][0]])])
            return out
        one = compare(props, z(28))
        for p, d in zip(props, one): s.note(p[2] if p[1] in ("add", "borrow") else None, d)
        left = sorted(range(96), key=lambda i: -stat(one[i])[0] / (stat(one[i])[1] + .02)); left = [i for i in left if any(one[i]) and stat(one[i])[0] > 0 or props[i][1] == "remove" and stat(one[i])[0] >= 0][:26]
        kept = []
        if left:
            two = compare([props[i] for i in left], z(130)); both = []
            for i, d in zip(left, two): s.note(props[i][2] if props[i][1] in ("add", "borrow") else None, d); both.append((stat(d), i))
            final = [i for (m, e), i in sorted(both, key=lambda x: -x[0][0] / x[0][1]) if m > .8 * e][:6]
            if final:                                                               # new battles, so that luck in the first two stages doesn't count
                three = compare([props[i] for i in final], z(900))
                for i, d in zip(final, three):
                    s.note(props[i][2] if props[i][1] in ("add", "borrow") else None, d); m, e = stat(d)
                    if m > 2 * e: kept.append((m, e, props[i]))
        kept.sort(key=lambda k: -k[0] * len(k[2][4])); new = base; used = []
        for m, e, p in kept:                                                        # the best one, and additions that don't get in its way
            if new is base: new = p[0]
            elif p[1] in ("add", "borrow") and p[2] not in new and len(new) < duels.CHAIN_RULES - 4: new = [list(r) for r in new]; new.insert(min(len(new), p[0].index(p[2])), p[2])
            else: continue
            used.append((m, e, p))
        if len(used) > 1:
            b = s.battles(z(500), everyone, len(ys)); r = s.run([(me, ys, b), (packed(R.brain(new)), ys, b)]); m, e = stat([a - c for a, c in zip(r[1], r[0])])
            if m < 0: used = used[:1]; new = used[0][2][0]
        for m, e, p in used:
            if p[2] is not None and p[1] in ("add", "borrow"): st["tried"][json.dumps(p[2], separators=(",", ":"))][3] += 1
            st["log"].append(dict(family=fam, round=st["round"], what=p[1], rule=R.words(p[2]) if p[2] else "", old=R.words(p[3]) if p[3] else "", gain=round(100 * m, 1), error=round(196 * e, 1), decks=len(p[4])))
        st["log"] = st["log"][-300:]; f["rules"] = [list(r) for r in new]; f["age"] += 1
        s.check(fam)
        st["round"] += 1

    def check(s, fam):
        """How strong the family is, what each rule is worth, and a clean-up"""
        f = s.st["families"][fam]; c = f["rules"]; stock = packed(duels.STOCK); every = range(len(R.DECKS)); me = packed(R.brain(c)); others = [packed(R.brain(x["rules"])) for n, x in s.st["families"].items() if n != fam]; ys = [stock] * 3 + others
        (r,), (fired,) = s.run([(me, [stock], s.battles(z(600), every, 1))], True); m, e = stat(r); games = max(1, fired[-1]); row = [s.st["round"], round(100 * m, 1), round(196 * e, 1), len(c)]
        if s.champion and f["age"] % 24 == 1: m, e = stat(s.run([(me, [packed(s.champion)], s.battles(z(120), every, 1))])[0]); f["champion"] = [round(100 * m, 1), round(196 * e, 1)]
        f["history"].append(row)
        if f["age"] % 24 != 1 and "worth" in f: return
        todo = []; sets = []
        for i, r in enumerate(c):
            d = R.decks_for(r); b = s.battles(z(150), d or every, len(ys)); x = c[:i] + c[i + 1:]; sets.append(d); todo += [(me, ys, b), (packed(R.brain(x)), ys, b)]
        res = s.run(todo); gone = []; f["worth"] = {}
        for i, r in enumerate(c):
            d = [a - b for a, b in zip(res[2 * i], res[2 * i + 1])]; m, e = stat(d)
            if not any(d) or m < -1.3 * e: gone.append(i)
            f["worth"][json.dumps(r, separators=(",", ":"))] = [round(100 * m, 1), round(196 * e, 1), round(fired[i] / games, 2), len(sets[i])]
        if len(gone) and len(c) - len(gone) > 2 and f["age"] > 1:
            x = [r for i, r in enumerate(c) if i not in gone]; b = s.battles(z(600), every, len(ys)); q = s.run([(me, ys, b), (packed(R.brain(x)), ys, b)]); m, e = stat([v - w for v, w in zip(q[1], q[0])])
            if m > -.5 * e: f["rules"] = x; s.st["log"].append(dict(family=fam, round=s.st["round"], what="clean-up", rule="%d rules that did nothing or harm were removed" % len(gone), old="", gain=round(100 * m, 1), error=round(196 * e, 1), decks=len(R.DECKS)))
    def save(s, running=True):
        st = s.st; st["duels"] = s.was + s.count
        if len(st["tried"]) > 12000: st["tried"] = dict(sorted(st["tried"].items(), key=lambda x: -(x[1][3] * 1000 + x[1][0]))[:9000])
        _write("state.json", json.dumps(st, separators=(",", ":"))); rows = []
        for k, (n, a, b, used) in st["tried"].items():
            if n >= 60 * SIZE: m = a / n; e = math.sqrt(max(b / n - m * m, 0) + .05 / n) / math.sqrt(n); rows.append((m - 2 * e, m, e, n, used, k))
        rows.sort(reverse=True); f = lambda q: dict(rule=R.words(json.loads(q[5])), gain=round(100 * q[1], 1), error=round(196 * q[2], 1), n=q[3] * 2, used=q[4], decks=len(R.decks_for(json.loads(q[5]))))
        data = dict(time=time.time(), running=running, round=st["round"], duels=st["duels"], rate=round(s.count / (time.time() - s.t0)), decks=len(R.DECKS), library=len(R.L), variants=VARIANTS, tried=len(st["tried"]), log=st["log"][-80:][::-1], best=[f(q) for q in rows[:60]], worst=[f(q) for q in sorted(rows, key=lambda q: q[1] + 2 * q[2])[:25]],
                    families=[dict(name=n, about=ABOUT[n], history=x["history"], champion=x.get("champion"), rules=[[R.words(r)] + (x.get("worth", {}).get(json.dumps(r, separators=(",", ":"))) or []) for r in x["rules"]]) for n, x in st["families"].items()])
        with open(HERE + "/chains-data.js.new", "w", encoding="utf-8") as g: g.write("show(" + json.dumps(data) + ")\n")
        try: os.replace(HERE + "/chains-data.js.new", HERE + "/chains-data.js")
        except OSError: pass

VARIANTS = sum(R.variants(t) for t in R.L)
def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count(); os.makedirs(OUT, exist_ok=True); folder = tempfile.mkdtemp(prefix="battle-chains-")
    for f in os.listdir(HERE + "/engine/rspk"): shutil.copy(HERE + "/engine/rspk/" + f, folder)
    os.chmod(folder + "/runner", 0o755); s = Lab(n, folder)
    print("Decision chains on %d processes: %d tournament decks, %d rules in the library with %d variants.\nOpen chains.html to watch. Ctrl+C stops." % (n, len(R.DECKS), len(R.L), VARIANTS), flush=True)
    try:
        s.save()
        while True:
            fam = list(FAMILIES)[s.st["round"] % len(FAMILIES)]; t = time.time(); s.round(fam); s.save(); h = s.st["families"][fam]
            print("Round %d, %s: %d rules, %s%% against the original. %.0f s, %d duels a second" % (s.st["round"], fam, len(h["rules"]), h["history"][-1][1] if h["history"] else "?", time.time() - t, s.count / (time.time() - s.t0)), flush=True)
    except KeyboardInterrupt: print("\nStopping."); s.save(False)
    finally: s.pool.terminate(); shutil.rmtree(folder, ignore_errors=True)
if __name__ == "__main__": main()
