#!/usr/bin/env python3
"""Three experiments side by side, each on its share of the processor. Open lab.html to watch. Ctrl+C stops, and every finished step is kept.

    python3 lab.py                     all three, a third of the processor threads each
    python3 lab.py chains=6 swings=6   only these, with this many processes
"""
import json, math, multiprocessing as mp, os, random, shutil, signal, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + "/engine")
import duels
CHAIN = duels.THINK + 8
SMALL = float(os.environ.get("SMALL", 1))          # SMALL=.05: a quick check that everything works
def z(n): return max(8, round(n * SMALL))
OUT = HERE + "/runs/" + os.environ.get("LAB", "lab"); NAMES = ["chains", "swings", "specialists"]

# ---- Playing ----
def init(folder):
    global R
    signal.signal(signal.SIGINT, signal.SIG_IGN); R = duels.Runner(folder)
def match(j):
    """Two duels with the same deck on both sides, the AIs changed over. What x won: 0, 0.25 ... 1"""
    seed, deck, x, y = j
    one, two = R.play(duels.pack(deck, deck, seed, x, y)), R.play(duels.pack(deck, deck, seed, y, x))
    if not one or not two: return None
    f = lambda r, q: .5 if r[0] > 1 else float(r[0] == q)
    return (f(one, 0) + f(two, 1)) / 2
def mean(v):
    v = [x for x in v if x is not None]
    if not v: return 50., 99.
    m = sum(v) / len(v); return 100 * m, 196 * math.sqrt(sum((x - m) ** 2 for x in v) + .1) / len(v)
def write(name, data):
    p = "%s/%s" % (OUT, name)
    with open(p + ".new", "w", encoding="utf-8") as f: f.write(data)
    for _ in range(20):
        try: os.replace(p + ".new", p); return
        except OSError: time.sleep(.1)

class Lab:
    def __init__(s, name, folder, processes):
        signal.signal(signal.SIGINT, signal.SIG_IGN); signal.signal(signal.SIGTERM, lambda *_: sys.exit())
        s.name, s.t0, s.count = name, time.time(), 0
        s.pool = mp.Pool(processes, init, (folder,)); s.step = json.load(open(folder + "/steps.json")); s.start = json.load(open(folder + "/start.json"))
        s.decks, seen = [], set()
        for d in duels.Game(folder).decks:
            k = tuple(sorted(d["cards"]))
            if k not in seen: seen.add(k); s.decks.append(d)
        try: s.st = json.load(open("%s/%s.json" % (OUT, name)))
        except (OSError, ValueError): s.st = None
        s.was = s.st["duels"] if s.st else 0
        s.rng = random.Random()
    def play(s, js, chunk=4):
        r = s.pool.map(match, js, chunk); s.count += 2 * len(js); return r
    def save(s):
        s.st["duels"] = s.was + s.count; s.st["rate"] = round(s.count / (time.time() - s.t0)); s.st["time"] = time.time(); write(s.name + ".json", json.dumps(s.st))
    def seed(s): return s.rng.randrange(1, 1 << 32)
    def battles(s, n, decks=None): return [(s.seed(), s.rng.choice(decks or s.decks)["cards"]) for _ in range(n)]

# ---- 1. Decision chains ----
KIND = {0: "play a Basic", 1: "evolve", 2: "attach Energy", 3: "play a Trainer", 4: "retreat", 5: "use a Power", 6: "attack", 8: "use the Stadium", 9: "end the turn"}
WHEN = ["", "the Bench has fewer than 2", "the Bench has fewer than 4", "it holds fewer than 4 cards", "it holds fewer than 7 cards", "that Pokemon still needs Energy", "it is the Active", "it is on the Bench",
        "its Active can Knock Out the rival now", "its Active can't attack", "its Active could be Knocked Out next turn", "the card is a Supporter", "the card is an Item", "the card is a Tool", "the card is a Stadium and none is in play",
        "more than 12 cards are left in the deck", "it isn't behind in cards left", "a Benched Pokemon can attack", "its Active is badly hurt", "the Energy is one it needs", "that Pokemon already has Energy", "that Pokemon is evolved or has 80 HP or more",
        "that Pokemon can attack now", "little Energy is lost by retreating"]
PICK = ["most HP or damage", "strongest attacker", "most Energy", "closest to its best attack"]
def rule(k, a=0, b=0, w=0): return k + 16 * a + 1024 * b + 65536 * w
def words(r):
    c = [WHEN[x] for x in (r >> 4 & 63, r >> 10 & 63) if x]
    return KIND[r & 15] + (" if " + " and ".join(c) if c else "") + ("" if r & 15 in (8, 9) or (r & 15 == 3) else " (first: %s)" % PICK[r >> 16 & 3])
BASIC = [rule(0), rule(2), rule(6)]
def chain_brain(rules): return duels.STOCK[:CHAIN] + [1] + list(rules) + [-1] * (24 - len(rules)) + [0] * (duels.SIZE - duels.RICH)
def chains(s):
    def new(): return rule(s.rng.choice(list(KIND)[:8]), s.rng.choice([0, s.rng.randrange(len(WHEN))]), s.rng.choice([0, 0, s.rng.randrange(len(WHEN))]), s.rng.randrange(4))
    def change(r):
        r = list(r); n = s.rng.choice([1, 1, 2, 3])
        for _ in range(n):
            i = s.rng.randrange(len(r)); what = s.rng.random()
            if what < .35 and len(r) < 24: r.insert(s.rng.randrange(len(r) + 1), new())
            elif what < .5 and len(r) > 1: del r[i]
            elif what < .7: x = r.pop(i); r.insert(s.rng.randrange(len(r) + 1), x)
            elif what < .85: r[i] = r[i] & ~(63 << 4) | s.rng.randrange(len(WHEN)) << 4
            elif what < .93: r[i] = r[i] & ~(63 << 10) | s.rng.randrange(len(WHEN)) << 10
            else: r[i] = r[i] & 0xFFFF | s.rng.randrange(4) << 16
        return r
    if not s.st: s.st = dict(generation=0, chains=[dict(rules=BASIC, n=0, won=0., born=0)] + [dict(rules=change(BASIC), n=0, won=0., born=0) for _ in range(59)], history=[], jumps=[], tested=[])
    st = s.st
    while True:
        K = z(100); same = s.battles(K)                       # everybody plays the very same battles
        js = [(q, d, chain_brain(c["rules"]), duels.STOCK) for c in st["chains"] for q, d in same]
        r = s.play(js, 16)
        for i, c in enumerate(st["chains"]):
            v = [x for x in r[i * K:i * K + K] if x is not None]; c["now"] = 100 * sum(v) / max(1, len(v))
            c["n"] = c["n"] * .8 + len(v); c["won"] = c["won"] * .8 + sum(v)
        average = sum(c["now"] for c in st["chains"]) / len(st["chains"])
        for c in st["chains"]:
            c["fair"] = c.get("fair", 0) * .8 + (c["now"] - average); c["w"] = c.get("w", 0) * .8 + 1       # against the others in the same battles
        by = {json.dumps(c["rules"]): c for c in st["chains"]}
        for c in st["chains"]:
            p = by.get(c.get("parent", ""))
            if p and c["born"] == st["generation"] and abs(c["now"] - p["now"]) >= 8:
                gone = [x for x in p["rules"] if x not in c["rules"]]; came = [x for x in c["rules"] if x not in p["rules"]]
                st["jumps"].append(dict(generation=st["generation"], change=round(c["now"] - p["now"], 1), now=round(c["now"], 1), added=[words(x) for x in came], removed=[words(x) for x in gone]))
        st["jumps"] = sorted(st["jumps"], key=lambda j: -j["change"])[:25] + sorted(st["jumps"], key=lambda j: j["change"])[:5] if len(st["jumps"]) > 40 else st["jumps"]
        ranked = sorted(st["chains"], key=lambda c: -(c["fair"] / (c["w"] + .7)))
        best = ranked[0]; st["history"].append([st["generation"], round(100 * best["won"] / best["n"], 1), round(average, 1)])
        if st["generation"] % 10 == 0:
            m, e = mean(s.play([(q, d, chain_brain(best["rules"]), duels.STOCK) for q, d in s.battles(z(1000))], 16))
            m2, e2 = mean(s.play([(q, d, chain_brain(best["rules"]), s.start) for q, d in s.battles(z(200))], 4))
            st["tested"].append([st["generation"], round(m, 1), round(e, 1), round(m2, 1), round(e2, 1)])
        st["best"] = dict(rules=best["rules"], words=[words(x) for x in best["rules"]])
        keep, kinds = [], set()
        for c in ranked:
            k = json.dumps(c["rules"])
            if k not in kinds and len(keep) < 20: kinds.add(k); keep.append(c)
        st["generation"] += 1; babies = []
        while len(babies) < 40:
            p = min(s.rng.sample(range(len(keep)), min(3, len(keep)))); p = keep[p]; r2 = change(p["rules"])
            if s.rng.random() < .25: q = s.rng.choice(keep)["rules"]; cut = s.rng.random(); r2 = (p["rules"][:round(cut * len(p["rules"]))] + q[round(cut * len(q)):])[:24] or r2
            babies.append(dict(rules=r2, n=0, won=0., born=st["generation"], parent=json.dumps(p["rules"])))
        st["chains"] = keep + babies; s.save()

# ---- 2. Drastic swings ----
def variables():
    N = len(duels.FACTS)
    return [(n, [duels.JUDGE + q * N + i for q in range(3)]) for i, n in enumerate(duels.FACTS)] + [(n, [duels.CHOICE + i]) for i, n in enumerate(duels.CHOICES)]
def swings(s):
    """One variable at a time gets pushed very far, or switched off. A few decks, and the same battles for every change."""
    V = variables(); WAYS = [("much more", 5), ("much less", -5), ("off", 0)]
    if not s.st: s.st = dict(sweep=0, at=0, champion=s.start, seeds=[], results={}, adopted=[], decks=[])
    st = s.st
    M = z(25)
    def changed(b, places, way):
        b = list(b)
        for i in places: b[i] = 0 if way == 0 else max(-9999, min(9999, round(b[i] + way * s.step[i])))
        return b
    while True:
        if not st["seeds"]:
            eight = s.rng.sample(s.decks, 8); st["decks"] = [d["name"].title() for d in eight]; st["seeds"] = [[s.seed(), d["cards"]] for d in eight for _ in range(M)]; st["results"] = {}; st["at"] = 0
        jobs = [(n, p, w, k) for n, p in V for w, k in WAYS]
        while st["at"] < len(jobs):
            part = jobs[st["at"]:st["at"] + 6]
            r = s.play([(q, d, changed(st["champion"], p, k), st["champion"]) for n, p, w, k in part for q, d in st["seeds"]], 4); L = len(st["seeds"])
            for i, (n, p, w, k) in enumerate(part):
                v = r[i * L:i * L + L]; m, e = mean(v)
                st["results"][n + "|" + w] = [round(m, 1), round(e, 1), [round(mean(v[q * M:q * M + M])[0]) for q in range(8)]]
            st["at"] += len(part); s.save()
        # the best few get a real test, on all decks and new battles. Only what passes is kept
        for key, (m, e, _) in sorted(st["results"].items(), key=lambda x: -x[1][0])[:8]:
            n, w = key.split("|"); p = dict((a, b) for a, b in V)[n]; k = dict(WAYS)[w]; b = changed(st["champion"], p, k)
            if b == st["champion"]: continue
            m, e = mean(s.play([(q, d, b, st["champion"]) for q, d in s.battles(z(1500))], 8)); kept = m - e > 50
            st["adopted"].append(dict(sweep=st["sweep"], name=n, way=w, win=round(m, 1), error=round(e, 1), kept=kept))
            if kept: st["champion"] = b
            s.save()
        m, e = mean(s.play([(q, d, st["champion"], duels.STOCK) for q, d in s.battles(z(1000))], 8)); st.setdefault("tested", []).append([st["sweep"], round(m, 1), round(e, 1)])
        st["sweep"] += 1; st["seeds"] = []; st["last"] = st["results"]; s.save()

# ---- 3. Specialists ----
def nudge(seed, step):
    g = random.Random(seed).gauss
    return [x and g(0, 1) for x in step]
def specialists(s):
    """One deck at a time, the ones the champion plays worst first. The champion learns that deck alone."""
    if not s.st: s.st = dict(order=[], done=[], doing="")
    st = s.st; name = lambda i: s.decks[i]["name"].title()
    def versus(b, c, i, n): return mean(s.play([(s.seed(), s.decks[i]["cards"], b, c) for _ in range(n)]))
    if not st["order"]:
        st["doing"] = "Finding the decks it plays worst"; s.save()
        r = s.play([(s.seed(), d["cards"], s.start, duels.STOCK) for d in s.decks for _ in range(z(60))]); w = [(mean(r[i * z(60):i * z(60) + z(60)])[0], i) for i in range(len(s.decks))]
        st["order"] = [i for _, i in sorted(w)]; st["first"] = {str(i): round(m) for m, i in w}; s.save()
    while len(st["done"]) < len(st["order"]):
        i = st["order"][len(st["done"])]; mid = [float(v) for v in s.start]; push = [0.] * len(mid)
        for t in range(12):
            st["doing"] = "%s, lesson %d of 12" % (name(i), t + 1); s.save()
            js, ways = [], []
            for _ in range(z(1000)):
                q = s.seed(); e = nudge(q, s.step); ways.append(e)
                x, y = [[round(m + k * a * b) for m, a, b in zip(mid, e, s.step)] for k in (1, -1)]; js.append((q, s.decks[i]["cards"], x, y))
            g = [0.] * len(mid); w = 0
            for e, r in zip(ways, s.play(js)):
                if r is None or r == .5: continue
                r = 2 * r - 1; w += r * r
                for k, v in enumerate(e): g[k] += r * v
            push = [.7 * a + .3 * b / max(1, w) ** .5 for a, b in zip(push, g)]; mid = [a + .3 * b * c for a, b, c in zip(mid, push, s.step)]
        b = [round(v) for v in mid]; st["doing"] = "Testing " + name(i); s.save()
        a, e = versus(b, s.start, i, z(700)); o, oe = versus(b, duels.STOCK, i, z(700)); before, be = versus(s.start, duels.STOCK, i, z(700))
        g, ge = mean(s.play([(q, d, b, s.start) for q, d in s.battles(z(500))]))
        moved = sorted(((abs(v - w) / z, n, p) for n, p in variables() for p, v, w, z in [max(((k, b[k], s.start[k], s.step[k] or 1) for k in p), key=lambda x: abs(x[1] - x[2]) / x[3])]), reverse=True)[:5]
        st["done"].append(dict(deck=name(i), champion=round(a, 1), error=round(e, 1), before=round(before, 1), after=round(o, 1), others=round(g, 1), others_error=round(ge, 1),
                               moved=[[n, s.start[p], b[p]] for _, n, p in moved], brain=b)); s.save()
    st["doing"] = "Every deck is done"; s.save()
    while True: time.sleep(60)

def begin(name, folder, n): globals()[name](Lab(name, folder, n))
def main():
    cores = os.cpu_count(); want = dict(a.split("=") for a in sys.argv[1:]) or {n: max(1, cores // 3) for n in NAMES}
    os.makedirs(OUT, exist_ok=True); folder = tempfile.mkdtemp(prefix="battle-arena-")
    for f in os.listdir(HERE + "/engine/rspk"): shutil.copy(HERE + "/engine/rspk/" + f, folder)
    os.chmod(folder + "/runner", 0o755)
    ps = {n: mp.Process(target=begin, args=(n, folder, int(k))) for n, k in want.items()}
    for p in ps.values(): p.start()
    print("Running: %s. Open lab.html to watch. Ctrl+C stops." % ", ".join("%s on %s" % x for x in want.items()), flush=True)
    def publish(running):
        d = {}
        for n in NAMES:
            try: d[n] = json.load(open("%s/%s.json" % (OUT, n)))
            except (OSError, ValueError): continue
            for k in ("chains", "seeds", "champion", "brain", "order", "first"): d[n].pop(k, None)
            for x in d[n].get("done", []): x.pop("brain", None)
            d[n]["running"] = running and n in ps and ps[n].is_alive()
        with open(HERE + "/lab-data.js.new", "w") as f: f.write("show(" + json.dumps(dict(time=time.time(), running=running, labs=d)) + ")\n")
        try: os.replace(HERE + "/lab-data.js.new", HERE + "/lab-data.js")
        except OSError: pass
        return "   ".join("%s: %s duels" % (n, format(d[n].get("duels", 0), ",")) for n in d)
    try:
        while any(p.is_alive() for p in ps.values()): time.sleep(8); print("\r" + publish(True).ljust(78), end="", flush=True)
        print("\nEverything stopped. If there is an error above, please report it.")
    except KeyboardInterrupt: print("\nStopping.")
    for p in ps.values(): p.terminate()
    publish(False); time.sleep(1); shutil.rmtree(folder, ignore_errors=True)
if __name__ == "__main__": main()
