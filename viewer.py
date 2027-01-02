#!/usr/bin/env python3
"""Play against an AI, or watch two AIs, in the browser. The duels run in the same engine as the lab.

    python3 viewer.py [PORT]      then open http://localhost:8765
"""
import glob, gzip, http.server, json, os, random, re, shutil, struct, subprocess, sys, tempfile, threading, time, urllib.parse, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + "/engine")
import duels, lab, rules
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
FOLDER = HERE + "/engine/rspk"; NET = FOLDER + "/true.net"
if os.path.exists(NET): duels.NETS[:] = [NET]
G = duels.Game(HERE + "/engine/rspk"); G.decks = list({tuple(sorted(d["cards"])): d for d in reversed(G.decks)}.values())[::-1]
def kinds():
    """What kind of deck each one is, from the full list in engine/all.txt"""
    known = {tuple(sorted(d["cards"])): d["source"] for d in G.read_decks(open(HERE + "/engine/all.txt", encoding="utf-8").read())}
    return ["starter" if "starters" in d["source"] else {"limitless": "limitless", "themes": "theme", "starters": "starter", "ai": "ai"}.get(known.get(tuple(sorted(d["cards"]))), "more") for d in G.decks]
KINDS = kinds(); ENGINE = G.info.get("wasm", "")[:12]           # two pages can only play online with the same engine
NONE = 0xFFFF; FACTS = len(duels.FACTS); STEPS = 14; STEP = 8; WHY = 20 + STEPS * STEP + 4 * (FACTS + 1)

def cards():
    out, rom, t = [], G.rom, G.text
    while True:             # Holon's Pokemon have a second number, after the last card, while they are attached as Energy
        p = struct.unpack_from("<2I", rom, G.info["cards"] - 0x8000000 + 48 * len(G.cards))
        if not 0x8000000 < p[0] < 0x8000000 + len(rom) or t(p[0]) not in G.id: break
        G.cards.append(dict(id=t(p[0]), name=t(p[1])))
    for i in range(len(G.cards)):
        o = G.info["cards"] - 0x8000000 + 48 * i; f = struct.unpack_from("<2I4B2HI8B3I", rom, o); c = G.cards[i]
        d = dict(id=c["id"], name=t(f[1]), kind=f[2], stage=f[3], type=f[4], flags=f[5], hp=f[6], text=t(f[19]), weak=f[9], resist=f[11], retreat=f[13], attacks=[], powers=[])
        if f[8]: d["from"] = t(f[8])
        for k in range(f[15]):
            m = struct.unpack_from("<2I6BHB", rom, f[17] - 0x8000000 + 24 * k)
            d["attacks"].append(dict(name=t(m[0]), text=t(m[1]), cost=list(m[2:2 + min(5, m[7])]), damage=m[8]))
        for k in range(f[16]):
            m = struct.unpack_from("<2IB", rom, f[18] - 0x8000000 + 16 * k); d["powers"].append(dict(name=t(m[0]), text=t(m[1]), trigger=m[2]))
        out.append(d)
    return out
CARDS = cards(); name = lambda c: CARDS[c]["name"] if c < len(CARDS) else "nothing"

# ---- AIs to choose from. New ones from the lab appear by themselves ----
def brains():
    start = json.load(open(HERE + "/engine/rspk/start.json"))
    out = [dict(id="champion", name="Old champion", brain=start), dict(id="original", name="Original game", brain=duels.STOCK),
           dict(id="easy", name="Original game, easy level", brain=duels.STOCK, level=0), dict(id="basic", name="Basic chain: play a Basic, attach, attack", brain=lab.chain_brain(lab.BASIC))]
    def read(n):
        try: return json.load(open(HERE + "/runs/lab/%s.json" % n))
        except (OSError, ValueError): return {}
    try: f = json.load(open(HERE + "/runs/chains/state.json"))["families"]
    except (OSError, ValueError, KeyError): f = {}
    for n in reversed(f): h = f[n]["history"]; out.insert(1, dict(id="f:" + n, name="Decision chain: %s (%s%d rules)" % (n, "%s%% v original, " % h[-1][1] if h else "", len(f[n]["rules"])), brain=rules.brain(f[n]["rules"])))
    out.append(dict(id="handmade", name="Decision chain: 43 handmade rules", brain=rules.brain(rules.START["Handmade"])))
    d = read("chains")
    if d.get("best"): out.insert(2, dict(id="chain", name="Old simple chain from the lab (generation %d)" % d["generation"], brain=lab.chain_brain(d["best"]["rules"])))
    d = read("swings")
    if d.get("champion") and d["champion"] != start: out.insert(1, dict(id="swings", name="Lab champion after %d sweeps" % d["sweep"], brain=d["champion"]))
    for x in read("specialists").get("done", []): out.append(dict(id="s:" + x["deck"], name="Specialist: " + x["deck"], brain=x["brain"]))
    if duels.NETS: out.insert(0, dict(id="true", name="True champion", brain=json.load(open(HERE + "/engine/rspk/true.json"))))
    return [x for x in out if len(x["brain"]) >= duels.CHOICE]

# ---- One duel ----
def table(b):
    w = lambda o: struct.unpack_from("<H", b, o)[0]; many = lambda o, n: list(struct.unpack_from("<%dH" % n, b, o)); i32 = lambda o: struct.unpack_from("<i", b, o)[0]
    hp = struct.unpack_from("<12i", b, 0xAC0); sides = []
    gives = struct.unpack_from("<144i", b, 0xAC0 + 48) if len(b) >= 0xAC0 + 624 else None           # each attached Energy: how many it gives now, and which types
    off = struct.unpack_from("<12i", b, 0xAC0 + 624) if len(b) >= 0xAC0 + 672 else None             # what turns its Powers off: 1 + the card, or -1
    for p in (0, 1):
        o = p * 0x50A; field = []
        for s in range(6):
            q = o + 0x1A4 + s * 0x88
            if not b[q + 6]: field.append(None); continue
            field.append(dict(cards=many(q, b[q + 6]), energy=many(q + 8, b[q + 0x20]), tool=w(q + 0x22), damage=w(q + 0x2C), cond=b[q + 0x2E], hp=hp[p * 6 + s], played=w(q + 0x30)))
            if gives: field[-1]["gives"] = [[v & 255, v >> 8] for v in gives[(p * 6 + s) * 12:][:b[q + 0x20]]]
            if off and off[p * 6 + s]: field[-1]["off"] = off[p * 6 + s]
        sides.append(dict(deck=many(o, b[o + 0x80])[::-1], hand=many(o + 0x82, b[o + 0x102]), discard=many(o + 0x104, b[o + 0x194]), prizes=b[o + 0x1A2], prize=many(o + 0x196, b[o + 0x1A2]), field=field,
                          supporter=b[o + 0x4D4], attached=b[o + 0x4D5], retreated=b[o + 0x4D6]))
    return dict(sides=sides, turn=i32(0xA24), player=i32(0xA1C), first=i32(0xA20), stadium=w(0xA28), owner=b[0xA2C], winner=i32(0xA30))

def step(b, o):
    k, a, c, _, card, on = struct.unpack_from("<4B2H", b, o)
    if k == 0: return "play " + name(card)
    if k == 1: return "evolve %s into %s" % (name(on), name(card))
    if k == 2: return "attach %s to %s" % (name(card), name(on))
    if k == 3: return "play " + name(card) + (" on " + name(on) if on != NONE else "")
    if k == 4: return "retreat for " + name(card)
    if k == 5: q = CARDS[card]["powers"]; return "use %s's %s" % (name(card), q[c]["name"] if c < len(q) else "power")
    if k == 6: q = CARDS[card]["attacks"]; return "attack with " + (q[a]["name"] if a < len(q) else "another attack")
    if k == 7: return "discard %s from play" % name(card)            # a fossil: "at any time during your turn you may discard it"
    return "use the Stadium" if k == 8 else "end the turn"

def action(t, p, act):
    """An action in words, and the places it is about"""
    k, a, c = act & 255, act >> 8 & 255, act >> 16 & 255; s = t["sides"][p]; f = s["field"]; top = lambda i: f[i]["cards"][-1] if i < 6 and f[i] else NONE
    card = s["hand"][a] if k < 4 and a < len(s["hand"]) else top(a) if k in (4, 5, 7) else top(0) if k == 6 else NONE
    on = c if k in (1, 2) or (k == 3 and card != NONE and CARDS[card]["stage"] == 3) else a if k in (4, 5, 7) else 0 if k == 6 else -1
    text = step(struct.pack("<4B2H", k, a, c, 0, card, top(on) if k < 4 and on >= 0 else NONE), 0)
    if on >= 0 and k in (1, 2, 3, 4, 5, 7) and sum(1 for i in range(6) if name(top(i)) == name(top(on))) > 1: text += " (Active)" if on == 0 else " (Bench %d)" % on
    return dict(act=act, text=text, hand=a if k < 4 else -1, on=on)

class Duel:
    def __init__(s, setup, forced=(), human=None):
        s.id = "%x" % random.getrandbits(40); s.setup = dict(setup); s.lock = threading.Condition(); s.items, s.answers, s.forced = [], [], [list(x) for x in forced]
        s.human = [0, 0] if human is None else human; s.waiting = False; s.done = ""; s.before = []; s.touched = time.time()
        a, b = setup["ai"]; coach = setup["coach"]
        s.p = subprocess.Popen([FOLDER + "/runner", FOLDER + "/rom", FOLDER + "/ram"] + duels.NETS, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        s.p.stdin.write(duels.pack(*setup["cards"], setup["seed"], a["brain"], b["brain"], (a.get("level", 1), b.get("level", 1)), 3))
        s.p.stdin.write(struct.pack("<4i%di" % duels.SIZE, *s.human, len(s.forced), int(bool(coach)), *duels.whole(coach or duels.STOCK))); s.p.stdin.flush()
        threading.Thread(target=s.run, daemon=True).start()

    def take(s, n):
        b = s.p.stdout.read(n)
        if len(b) < n: raise EOFError
        return b
    def run(s):
        try: s.follow()
        except Exception as e:
            if not s.done: s.p.poll(); print("The duel stopped:", repr(e), "engine code", s.p.returncode, "seed", s.setup["seed"], s.setup["decks"], flush=True)
            with s.lock:
                if not s.done: s.done = "The duel stopped early: the engine crashed or was closed."
                s.waiting = False; s.lock.notify_all()
    def follow(s):
        now, why, asked, options = None, None, None, None
        while True:
            kind, n = struct.unpack("<2i", s.take(8)); b = s.take(n)
            if kind == 1: now = table(b)
            elif kind == 2:
                e = struct.unpack("<4i", b)
                with s.lock:
                    if s.items: s.items[-1].setdefault("events", []).append(e)
                    else: s.before.append(e)            # the opening hands and mulligans, before the first choice
            elif kind == 5: why = s.reasons(b, now)
            elif kind == 3:
                p, who, m = struct.unpack_from("<3i", b); q = b[12:]
                acts = [action(now, p, q[i * 3] | q[i * 3 + 1] << 8 | q[i * 3 + 2] << 16) for i in range(m)]
                s.add(dict(t="move", p=p, state=now, why=why, options=acts, asked=who == 1, decision=len(s.answers))); s.reply(who); why = None; asked = True
            elif kind == 6:
                p, act = struct.unpack("<2i", b); x = action(now, p, act)
                with s.lock:
                    if asked: s.items[-1].update(act=x)
                    else: s.items.append(s.first(dict(t="move", p=p, state=now, why=why, act=x, decision=len(s.answers)))); s.answers.append([act])
                    s.lock.notify_all()
                why = asked = None
            elif kind == 9: s.words = [b[i:i + 96].split(b"\0")[0].decode("latin1") for i in (0, 96)]
            elif kind == 4:
                h = struct.unpack_from("<14i", b); options = list(struct.unpack_from("<%dh" % h[2], b, 56)); ask = h, options
            elif kind == 7:
                h, options = ask; p, k, n, least, most, other = h[:6]; who = h[12]; scores = list(struct.unpack_from("<%di" % ((len(b) - 2 * h[13]) // 4), b)); idea = list(struct.unpack_from("<%dh" % h[13], b, len(b) - 2 * h[13]))
                x = dict(t="choice", p=p, kind=k, state=now, title=s.question(h), options=[s.option(now, h, v) for v in options], least=least, most=most, scores=scores if len(scores) == n else [], asked=who == 1, decision=len(s.answers))
                if who:
                    if who == 1: x["idea"] = idea
                    s.add(x); got = s.reply(who)
                else: got = idea; s.answers.append(got); s.add(x)
                with s.lock: s.items[-1]["picks"] = got; s.lock.notify_all()
            elif kind == 8:
                r = duels.RESULT.unpack(s.take(duels.RESULT.size))
                with s.lock: s.items.append(dict(t="end", state=now, p=r[0])); s.done = "end"; s.lock.notify_all()
                s.p.stdin.close(); s.save(); return
    def add(s, x):
        with s.lock: s.items.append(s.first(x)); s.lock.notify_all()
    def first(s, x):
        if not s.items and s.before: x["before"] = s.before
        return x
    def reply(s, who):
        k = len(s.answers)
        if who == 2:
            a = s.forced[k]
            if s.setup.get("people") and not s.allowed(s.items[-1], a): s.done = "The duel stopped: a move in it is not allowed."; raise EOFError        # online it comes from the other page
            s.answers.append(a)
        else:
            if k % 16 == 15: s.save()
            with s.lock:
                s.waiting = True; s.lock.notify_all()
                while len(s.answers) == k and not s.done: s.lock.wait(5)
                s.waiting = False
                if s.done: raise EOFError
            a = s.answers[k]
        s.p.stdin.write(struct.pack("<%di" % (len(a) + 1), len(a), *a)); s.p.stdin.flush(); return a
    def allowed(s, x, a): return a[0] in [o["act"] for o in x["options"]] + [9] if x["t"] == "move" and len(a) == 1 else x["t"] == "choice" and x["least"] <= len(a) <= x["most"] and len(set(a)) == len(a) and set(a) <= {o["value"] for o in x["options"]}
    def answer(s, k, a):
        with s.lock:
            if not s.waiting or k != len(s.answers): return False
            ok = s.allowed(s.items[-1], a)
            if ok: s.answers.append(a); s.lock.notify_all()
            return bool(ok)
    def save(s):
        """A duel with a person in it is kept in runs/played, for the AI to learn from. Only the decks, the moves and the tables, and only on this PC"""
        if not any(s.human) or s.setup.get("people") or len(s.answers) < 12: return
        try:
            with s.lock: d = json.dumps(dict(setup=s.setup, human=s.human, forced=len(s.forced), answers=s.answers, items=s.items, done=s.done))
            os.makedirs(HERE + "/runs/played", exist_ok=True); s.file = getattr(s, "file", "") or "%s/runs/played/%s.json.gz" % (HERE, time.strftime("%Y-%m-%d_%H-%M-%S"))
            with gzip.open(s.file, "wt") as f: f.write(d)
        except Exception as e: print("Could not save the duel:", repr(e), flush=True)
    def stop(s):
        if not s.done: s.save()
        with s.lock: s.done = s.done or "stopped"; s.lock.notify_all()
        s.p.kill(); s.p.wait()

    def reasons(s, b, now):
        who, act, rule, n = struct.unpack_from("<4i", b); p = now["player"]; out = dict(coach=bool(who), plays=action(now, p, act), rule=rule, lines=[], net=int((s.setup["coach"] if who else s.setup["ai"][p]["brain"])[duels.USE_JUDGE] < 0))
        if rule:
            m = s.setup["ai"][p]["brain"]; o = duels.RICH + (rule - 1) * duels.RULE_SIZE
            out["words"] = rules.words(m[o:o + duels.RULE_SIZE]) if m[lab.CHAIN] >= 2 else lab.words(m[lab.CHAIN + rule])
        for i in range(n):
            o = 16 + i * WHY; total, first, guesses, ends, steps = struct.unpack_from("<5i", b, o)
            if not guesses: continue
            out["lines"].append(dict(score=total, first=first, text=action(now, p, first)["text"], ends=ends, stop=i == n - 1, line=[step(b, o + 20 + STEP * k) for k in range(steps)],
                                     worth=struct.unpack_from("<%di" % (FACTS + 1), b, o + 20 + STEPS * STEP)))
        out["lines"].sort(key=lambda x: -x["score"]); return out
    def question(s, h):
        q = s.words[0]; title = {0: "Choose the Active Pokemon", 1: "Choose Pokemon for the Bench", 2: "How many cards to draw?", 3: "Choose the new Active Pokemon", 4: "Choose Energy", 5: "Switch with which Pokemon?", 6: "Choose one of the rival's Benched Pokemon",
            7: "Choose one of the rival's Pokemon", 8: "Choose one of your Pokemon", 9: "Choose one of your Benched Pokemon", 10: "Choose from the deck", 11: "Choose from the discard pile", 12: "Choose from the hand", 13: "Where to put a damage counter?", 14: "Yes or no?",
            15: "Choose a type", 16: "Choose an attack", 17: "Choose from the rival's hand", 18: "Choose an HP number", 19: "Choose a Prize card"}.get(h[1], "Choose")
        if q: title = q.split("|")[0].capitalize().replace("pokemon", "Pokemon")
        elif s.words[1] and h[1] == 14: title = "Use %s?" % s.words[1]
        return title
    def option(s, t, h, v):
        """What a choice is about: a card to show, a place on the table, or words"""
        p, kind, other = h[0], h[1], h[5]; me, they = t["sides"][p], t["sides"][p ^ 1]; from_ = they if other else me; x = dict(value=v)
        def card(pile):
            if 0 <= v < len(pile): x.update(card=pile[v], text=name(pile[v]))
        if kind in (0, 1, 12): card((from_ if kind == 12 else me)["hand"])
        elif kind == 17: card(they["hand"])
        elif kind == 10: card(from_["deck"][::-1])
        elif kind == 11: card(from_["discard"])
        elif kind == 4:
            if 0 <= h[9] < 6 and h[10] in (0, 1) and t["sides"][h[10]]["field"][h[9]]: card(t["sides"][h[10]]["field"][h[9]]["energy"])
        elif kind in (3, 5, 6, 7, 8, 9, 13) and 0 <= v < 6:
            side = p ^ 1 if kind in (6, 7, 13) else p; f = t["sides"][side]["field"][v]
            if f: x.update(card=f["cards"][-1], text=name(f["cards"][-1]) + (" (Active)" if v == 0 else " (Bench %d)" % v), side=side, slot=v)
        elif kind == 14:
            q = s.words[0].split("|"); x["text"] = (q[1].capitalize() if v else q[2].capitalize()) if len(q) > 2 else "Yes" if v else "No"
        elif kind == 15 and 0 <= v < 10: x["text"] = "Grass Fire Water Lightning Psychic Fighting Darkness Metal Dragon Colorless".split()[v]
        elif kind == 16:
            f = t["sides"][h[10]]["field"][h[9]] if 0 <= h[9] < 6 and h[10] in (0, 1) else None; c = f["cards"][-1] if f else h[11]
            if c < len(CARDS) and 0 <= v < len(CARDS[c]["attacks"]): x["text"] = CARDS[c]["attacks"][v]["name"]
        elif kind == 19: x["text"] = "Prize %d" % (v + 1)
        x.setdefault("text", str(v)); return x

# ---- The page's requests ----
NOW = {}
def new(d):
    if d.get("people"):         # two people: here (local), or one of them in another browser (online). Then the decks come as cards
        decks = [dict(name=str(n), cards=[int(c) for c in x]) for n, x in zip(d["decks"], d["cards"])] if d.get("cards") else [G.decks[int(i)] for i in d["decks"]]
        if len(decks) != 2 or any(len(x["cards"]) != 60 or not all(0 <= c < len(CARDS) for c in x["cards"]) for x in decks): raise ValueError("not a deck")
        ai = next(x for x in brains() if x["id"] == "original")
        return start(dict(people=str(d["people"]), open=bool(d.get("open")), names=[str(n) for n in d["names"]], seed=int(d.get("seed") or 0) & 0xFFFFFFFF or random.randrange(1, 1 << 32), cards=[x["cards"] for x in decks], decks=[x["name"] for x in decks], ai=[ai, ai], coach=None), d.get("answers") or (), [1, 1])
    ais = {x["id"]: x for x in brains()}; r = random.Random(); decks = [G.decks[int(i)] if str(i).isdigit() and int(i) < len(G.decks) else r.choice(G.decks) for i in d["decks"]]
    ai = [ais.get(x, ais["champion"]) for x in d["ais"]]; you = d.get("you")
    setup = dict(seed=int(d.get("seed") or 0) & 0xFFFFFFFF or r.randrange(1, 1 << 32), cards=[x["cards"] for x in decks], decks=[x["name"] for x in decks], ai=ai, coach=next(iter(ais.values()))["brain"])
    return start(setup, (), [int(you == 0), int(you == 1)])
def start(setup, forced, human):
    for x in list(NOW.values()): x.stop(); NOW.pop(x.id, None)
    x = Duel(setup, forced, human); NOW[x.id] = x; return about(x)
def about(x): return dict(id=x.id, seed=x.setup["seed"], decks=x.setup["decks"], ais=[a["name"] for a in x.setup["ai"]], human=x.human, forced=len(x.forced), people=x.setup.get("people", ""), names=x.setup.get("names"), open=x.setup.get("open", False))

SITE = "https://images.pokemontcg.io"
def picture(cid):
    """A card's picture, from the cards folder or, the first time, from the internet. Without a connection the viewer shows only the names"""
    if cid not in KNOWN: return b""
    f = "%s/cards/%s.png" % (HERE, cid)
    try: return open(f, "rb").read()
    except OSError: pass
    try:
        ask = urllib.request.Request("%s/%s/%s.png" % (SITE, *cid.split("-", 1)), headers={"User-Agent": "rspk-html-battler"})
        with urllib.request.urlopen(ask, timeout=20) as r: b = r.read()
        if b[:4] != b"\x89PNG": return b""
        new = "%s.%d" % (f, threading.get_ident())
        with open(new, "wb") as o: o.write(b)
        os.replace(new, f); return b
    except (OSError, ValueError): return b""
KNOWN = {c["id"] for c in CARDS} | {"ex10-" + x for x in (*"ABCDEFGHIJKLMNOPQRSTUVWXYZ!", "question")}      # the pictures of the Unown have letters. See art() in viewer.html

class Page(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(s, *a): pass
    def send(s, body, kind="application/json", code=200, keep=False):
        if not isinstance(body, bytes): body = json.dumps(body, separators=(",", ":")).encode()
        s.send_response(code); s.send_header("Content-Type", kind); s.send_header("Content-Length", str(len(body))); s.send_header("Cache-Control", "max-age=86400" if keep else "no-store"); s.end_headers(); s.wfile.write(body)
    def ours(s): return s.headers.get("Host", "").split(":")[0] in ("localhost", "127.0.0.1")
    def do_GET(s):
        u = urllib.parse.urlparse(s.path); q = dict(urllib.parse.parse_qsl(u.query))
        if not s.ours(): return s.send({}, code=403)
        try:
            if u.path == "/": return s.send(open(HERE + "/viewer.html", "rb").read(), "text/html; charset=utf-8")
            if u.path in ("/online.js", "/peerjs.min.js"): return s.send(open(HERE + "/web" + u.path, "rb").read(), "text/javascript; charset=utf-8")
            if u.path == "/cards": return s.send(CARDS)
            if u.path == "/setup": return s.send(dict(page=os.path.getmtime(HERE + "/viewer.html"), decks=[d["name"].title() for d in G.decks], kinds=KINDS, ais=[dict(id=x["id"], name=x["name"]) for x in brains()], facts=duels.FACTS, lists=[d["cards"] for d in G.decks], engine=ENGINE, now=[about(x) for x in NOW.values()]))
            if u.path.startswith("/card/"):
                i = PICTURES.get(u.path[6:])
                if not i:
                    b = picture(u.path[6:]); return s.send(b, "image/png", keep=True) if b else s.send(b"", "image/png", 404)
                with zipfile.ZipFile(i[0]) as z: return s.send(z.read(i[1]), "image/webp", keep=True)
            if u.path == "/items":
                x = NOW.get(q.get("id")); a = int(q.get("from", 0))
                if not x: return s.send(dict(gone=True))
                with x.lock:
                    if len(x.items) <= a + 1 and not x.done and not (x.waiting and len(x.items) > a and "seen" not in q): x.lock.wait(2)
                    return s.send(dict(items=x.items[a:a + 40], more=len(x.items) > a + 40, waiting=x.waiting, done=x.done))
            s.send({}, code=404)
        except BrokenPipeError: pass
    def do_POST(s):
        if not s.ours() or s.headers.get("Content-Type") != "application/json": return s.send({}, code=403)
        d = json.loads(s.rfile.read(int(s.headers.get("Content-Length", 0)))); x = NOW.get(d.get("id"))
        if s.path == "/new": return s.send(new(d))
        if not x: return s.send(dict(gone=True))
        if s.path == "/answer": return s.send(dict(ok=x.answer(d["decision"], [int(v) for v in d["picks"]])))
        if s.path == "/again":                                    # the same duel up to a decision, then with these people
            k = max(0, min(int(d["decision"]), len(x.answers))); you = d.get("you", -1); return s.send(start(x.setup, x.answers[:k], [1, 1] if x.setup.get("people") else [int(you == 0), int(you == 1)]))
        if s.path == "/flag":
            os.makedirs(HERE + "/runs/flags", exist_ok=True); n = "%s/runs/flags/%s.json" % (HERE, time.strftime("%Y-%m-%d_%H-%M-%S"))
            i = int(d["item"]); json.dump(dict(note=str(d.get("note", ""))[:2000], item=x.items[i], answers=x.answers, human=x.human, setup=x.setup), open(n, "w")); return s.send(dict(ok=True))
        s.send({}, code=404)

if __name__ == "__main__":
    FOLDER = tempfile.mkdtemp(prefix="rspk-html-battler-")            # Linux can't always run a program from a Windows folder
    for f in ("runner", "rom", "ram"): shutil.copy(HERE + "/engine/rspk/" + f, FOLDER)
    os.chmod(FOLDER + "/runner", 0o755)
    PICTURES = {n[:-5]: (f, n) for f in glob.glob(HERE + "/cards/*.zip") for n in zipfile.ZipFile(f).namelist()}
    web = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Page); web.daemon_threads = True
    print("The viewer is at http://localhost:%d . Keep this window open. Ctrl+C stops it." % PORT, flush=True)
    try: web.serve_forever()
    except KeyboardInterrupt: pass
    for x in list(NOW.values()): x.stop()
    shutil.rmtree(FOLDER, ignore_errors=True)
