#!/usr/bin/env python3
"""ELO ranking of every deck: the true champion plays all of them against each other, in best of five matches.
Open ranking.html to watch. Ctrl+C stops, nothing is lost, and the next start goes on from there.

    python3 rank.py [PROCESSES] [MINUTES]
"""
import json, math, multiprocessing as mp, os, random, shutil, signal, struct, sys, tempfile, time
os.environ["DECKS"] = "all.txt"
import rules as R, duels
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = HERE + "/runs/ranking"
KINDS = {"limitless": "Limitless", "themes": "Theme deck", "starters": "Starter", "more": "Other tournament", "ai": "Built by the AI", "game": "In the game"}
D = R.DECKS; N = len(D)

def init(folder):
    global RUN
    signal.signal(signal.SIGINT, signal.SIG_IGN); duels.NETS[:] = [folder + "/true.net"]; RUN = duels.Runner(folder)
    b = duels.whole(json.load(open(HERE + "/engine/rspk/true.json")))
    if os.environ.get("QUICK"): b[duels.THINK:duels.THINK + 3] = [3, 3, 30]        # thinks a quarter as far
    init.b = struct.pack("<%di" % duels.SIZE, *b) * 2
def play(j):
    """One best of five. The decks take turns to have the first seat"""
    a, b, seed = j; w = [0, 0]
    for g in range(5):
        x, y = (b, a) if g & 1 else (a, b)
        r = RUN.play(struct.pack("<I4B", (seed + g * 0x9E3779B1) & 0xFFFFFFFF, 1, 1, 0, 0) + init.b + struct.pack("<120H", *D[x]["cards"], *D[y]["cards"]), False)
        if r and r[0] in (0, 1): w[r[0] ^ (g & 1)] += 1
        if 3 in w: break
    return a, b, w[0], w[1]

def fit(matches):
    """Strengths that explain every single duel best (Bradley-Terry), with a light pull to the middle. Returns ELO and its error"""
    d = [0.] * N
    pairs = {}
    for a, b, x, y in matches:
        p = pairs.setdefault((a, b), [0, 0]); p[0] += x; p[1] += y
    h = [1.] * N
    for _ in range(40):
        g = [-v / 1.0 for v in d]; h = [1.] * N
        for (a, b), (x, y) in pairs.items():
            q = 1 / (1 + math.exp(d[b] - d[a])); n = x + y; e = x - n * q; v = n * q * (1 - q)
            g[a] += e; g[b] -= e; h[a] += v; h[b] += v
        for i in range(N): d[i] += .7 * g[i] / h[i]
    m = sum(d) / N; k = 400 / math.log(10)
    return [1500 + k * (v - m) for v in d], [1.96 * k / math.sqrt(v) for v in h]
def five(q): return q ** 3 * (10 - 15 * q + 6 * q * q)       # the chance to win a best of five

PAGE = """<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="60"><title>Deck ranking</title><style>
body{font:16px/1.5 system-ui,sans-serif;margin:32px auto;max-width:1000px;padding:0 16px;color:#1c2024;background:#fff}
table{border-collapse:collapse;width:100%%}th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #ddd}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}th{position:sticky;top:0;background:#fff}
input{font:inherit;padding:6px 10px;width:260px}.s{color:#5a6068}@media(prefers-color-scheme:dark){body,th{background:#16181b;color:#e8eaed}th,td{border-color:#33373c}.s{color:#a0a6ad}input{background:#22262b;color:inherit;border:1px solid #444}}</style>
<h1>Deck ranking</h1><p>%s</p><p class="s">1500 is the average deck. A deck 100 points ahead of another wins about 64%% of single duels, 200 points about 76%%. The last column is the chance to win a best of five against a deck picked at random.</p>
<p><input id="q" placeholder="Find a deck" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.innerText.toLowerCase().includes(this.value.toLowerCase())"></p>
<table><thead><tr><th class="n">Place</th><th>Deck</th><th>Kind</th><th class="n">ELO</th><th class="n">Give or take</th><th class="n">Matches won</th><th class="n">Best of five v the field</th></tr></thead><tbody>%s</tbody></table>"""
def names():
    seen, out = {}, []
    for d in D: seen[d["name"]] = seen.get(d["name"], 0) + 1
    k = {}
    for d in D:
        n = d["name"].title()
        if seen[d["name"]] > 1: k[n] = k.get(n, 0) + 1; n += " (%d)" % k[n]
        out.append(n)
    return out
def write(matches):
    elo, err = fit(matches); won, n = [0] * N, [0] * N; nm = names()
    for a, b, x, y in matches: n[a] += 1; n[b] += 1; won[a] += x > y; won[b] += y > x
    order = sorted(range(N), key=lambda i: -elo[i]); rows = []; csv = ["place,deck,kind,elo,give_or_take,matches_won,matches,best_of_five_v_field"]
    for k, i in enumerate(order, 1):
        f = 100 * sum(five(1 / (1 + 10 ** ((elo[j] - elo[i]) / 400))) for j in range(N) if j != i) / (N - 1); kind = KINDS.get(D[i]["source"], D[i]["source"])
        rows.append('<tr><td class="n">%d</td><td>%s</td><td class="s">%s</td><td class="n"><b>%d</b></td><td class="n s">%d</td><td class="n">%d of %d</td><td class="n">%d%%</td></tr>' % (k, nm[i].replace("&", "&amp;"), kind, elo[i], err[i], won[i], n[i], f))
        csv.append('%d,"%s",%s,%d,%d,%d,%d,%d' % (k, nm[i], kind, elo[i], err[i], won[i], n[i], f))
    for f, t in (("ranking.html", PAGE % ("%d decks, %s best of five matches, both sides played by the true champion." % (N, format(len(matches), ",")), "\n".join(rows))), ("ranking.csv", "\n".join(csv))):
        open(HERE + "/" + f + ".new", "w", encoding="utf-8").write(t); os.replace(HERE + "/" + f + ".new", HERE + "/" + f)
    return elo

def main():
    procs = int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count(); end = time.time() + 60 * float(sys.argv[2]) if len(sys.argv) > 2 else 1e18
    os.makedirs(OUT, exist_ok=True); log = OUT + "/matches.txt"; matches = []
    if os.path.exists(log):
        for l in open(log):
            v = l.split()
            if len(v) == 4: matches.append(tuple(map(int, v)))
    folder = tempfile.mkdtemp(prefix="ranking-")
    for f in ("runner", "rom", "ram", "true.net"): shutil.copy(HERE + "/engine/rspk/" + f, folder)
    os.chmod(folder + "/runner", 0o755); rng = random.Random(); elo = write(matches) if matches else [1500] * N
    print("Ranking %d decks. %d matches so far. Results: ranking.html. Ctrl+C stops." % (N, len(matches)), flush=True)
    pool = mp.Pool(procs, init, (folder,)); f = open(log, "a"); shown = time.time()
    try:
        while time.time() < end:
            jobs = []; order = sorted(range(N), key=lambda i: elo[i] + rng.gauss(0, 150)) if len(matches) > 2 * N else rng.sample(range(N), N)      # mostly decks of about the same strength: those matches say most
            for i in range(0, N - 1, 2): jobs.append((*rng.sample(order[i:i + 2], 2), rng.getrandbits(32)))
            for m in pool.imap_unordered(play, jobs, 1):
                matches.append(m); f.write("%d %d %d %d\n" % m)
                if time.time() > end: break
            f.flush(); elo = write(matches); print("%s  %d matches" % (time.strftime("%H:%M"), len(matches)), flush=True)
    except KeyboardInterrupt: print("Stopped.")
    f.close(); pool.terminate(); write(matches); shutil.rmtree(folder, ignore_errors=True)
if __name__ == "__main__": main()
