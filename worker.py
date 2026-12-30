#!/usr/bin/env python3
"""Plays the test duels that training/jobs.py puts in the folder runs/worker. Only duels: it reads jobs like {"kind": "match", ...}, and writes the results next to them.
It stops by itself after 10 hours, when the window is closed, or when a file named stop is in that folder."""
import glob, gzip, json, math, multiprocessing as mp, os, random, shutil, signal, struct, sys, tempfile, time
os.environ["DECKS"] = "all.txt"
import rules as R, duels
HERE = os.path.dirname(os.path.abspath(__file__)); BOX = HERE + "/runs/worker"; D = [struct.pack("<60H", *d["cards"]) for d in R.DECKS]

def init(folder, nets):
    global RUN
    signal.signal(signal.SIGINT, signal.SIG_IGN); duels.NETS[:] = nets; RUN = duels.Runner(folder)
def play(j):
    x, y, a, b, seed, wild, trace = j
    r = RUN.play(struct.pack("<I4B", seed, 1, 1, trace, wild) + x + y + D[a] + D[b], trace or False)
    if not trace: return a, b, (r[0] if r else -1)
    r, steps = r
    if r is None or not steps: return a, b, b""
    out = bytearray(b"".join(steps)); w = duels.SEE; win = r[0]
    for o in range(0, len(out), w):
        who, = struct.unpack_from("<h", out, o); struct.pack_into("<3h", out, o + 10, 2 if win not in (0, 1) else int(win == who), *((a, b) if who == 0 else (b, a)))
    return a, b, bytes(out)
def games(j):
    """n duels of x and y with decks a and b, then with the decks changed over. Returns the wins of x"""
    x, y, a, b, seed, n, wild, trace = j; out = []
    for p, q in ((a, b), (b, a)):
        w = []
        for g in range(n):
            s = (seed + g * 0x9E3779B1) & 0xFFFFFFFF; r = play((y, x, q, p, s, 0, 0) if g & 1 else (x, y, p, q, s, 0, 0))[2]
            w.append(.5 if r not in (0, 1) else float(r == (g & 1)))
        out.append((p, q, w))
    return out

def run(name, job):
    folder = tempfile.mkdtemp(prefix="worker-"); rng = random.Random(job.get("seed")); t = time.time(); sec = job["seconds"]
    for f in ("rom", "ram"): shutil.copy(HERE + "/engine/rspk/" + f, folder)
    shutil.copy(BOX + "/" + job["runner"], folder + "/runner"); os.chmod(folder + "/runner", 0o755); nets = []
    for n in job["nets"]: shutil.copy(BOX + "/" + n, folder); nets.append(folder + "/" + n)
    ai = {k: struct.pack("<%di" % duels.SIZE, *duels.whole(v)) for k, v in job["ais"].items()}; decks = job.get("decks") or list(range(len(D)))
    with mp.Pool(os.cpu_count(), init, (folder, nets)) as pool:
        if job["kind"] == "match":
            res = {}
            def todo():
                while time.time() - t < sec:
                    k = rng.randrange(len(job["pairs"])); x, y = job["pairs"][k]; a = rng.choice(decks)
                    yield k, (ai[x], ai[y], a, rng.choice(job.get("against") or decks), rng.getrandbits(32), job.get("n", 2), 0, 0)
            q = todo()
            for k, r in pool.imap_unordered(tagged, q, 1): res.setdefault(k, []).extend(r)
            out = dict(pairs=job["pairs"], results={str(k): v for k, v in res.items()})
        else:
            def todo():
                while time.time() - t < sec:
                    x, y = rng.choices(job["pairs"], job.get("weights"))[0]
                    if rng.random() < .5: x, y = y, x
                    a = rng.choice(decks); yield ai[x], ai[y], a, a if rng.random() < .2 else rng.choice(decks), rng.getrandbits(32), job.get("wild", 8) if rng.random() < .6 else 0, 5
            n = m = bad = part = 0; f = None; files = []
            for _, _, b in pool.imap_unordered(play, todo(), 1):
                if not b: bad += 1; continue
                if f is None or size > 1500 << 20:
                    if f: f.close()
                    files.append("%s.%d.gz" % (name, len(files))); f = gzip.open(BOX + "/" + files[-1], "wb", 4); size = 0
                f.write(b); size += len(b); n += 1; m += len(b) // duels.SEE
            if f: f.close()
            out = dict(duels=n, positions=m, stopped=bad, files=files)
    out["seconds"] = time.time() - t; shutil.rmtree(folder, ignore_errors=True); return out
def tagged(j): return j[0], games(j[1])

def main():
    os.makedirs(BOX, exist_ok=True); t0 = time.time(); print("Ready. Waiting for test duels. Close this window to stop.", flush=True)
    while time.time() - t0 < 36000 and not os.path.exists(BOX + "/stop"):
        open(BOX + "/alive", "w").write(time.strftime("%Y-%m-%d %H:%M:%S"))
        for j in sorted(glob.glob(BOX + "/*.job")):
            name = os.path.basename(j)[:-4]
            if os.path.exists(BOX + "/" + name + ".done"): continue
            try:
                job = json.load(open(j))
                if not all(os.path.exists(BOX + "/" + f) for f in [job["runner"]] + job["nets"]): continue
                print("%s  %s, about %d minutes" % (time.strftime("%H:%M"), job.get("about", name), job["seconds"] / 60 + 1), flush=True); out = run(name, job)
            except ValueError: continue         # still being copied
            except Exception as e: out = dict(error=repr(e))
            open(BOX + "/" + name + ".part", "w").write(json.dumps(out)); os.replace(BOX + "/" + name + ".part", BOX + "/" + name + ".done"); print("%s  done" % time.strftime("%H:%M"), flush=True)
        time.sleep(3)
if __name__ == "__main__": main()
