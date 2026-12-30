"""Decks and jobs for the runner."""
import hashlib, json, lzma, os, re, struct, subprocess

AI = [1, 45, 90, 30, 60, 500, 15, 120, 80, 40, 2, 350, 700, 40, 20, 60, 1, 12345, 1, 600, 60, 40, 2, 1, 1, 2, 12]   # mods/ai.inc of the original
OLD_NUMBERS = len(AI)

# ---- The rest of a brain, in the order of brain.h ----
PUBLIC = """Prizes taken|Close to the last Prize|Active: HP|Active: Energy|Spare Energy|Active: ready to attack|Active: damage next turn|Threatens a Knock Out|Prizes for that Knock Out|Hits needed for a Knock Out
Bench size|Empty Bench|Bench: HP|Bench: Energy|Bench: ready attackers|Bench: best damage|Energy missing on the Bench|Evolutions in play|Pokemon-ex in play|Damage on Pokemon-ex
Cards in hand|Deck running out|Asleep or Paralyzed|Poisoned or Burned|Confused|Tools|Pokemon with Powers|Can retreat|Weak to the other Active|Stadium in play|Nearly Knocked Out|Cards left in the deck|Behind in a race to run out of cards""".replace("\n", "|").split("|")
HELD = "Basics in hand|Evolutions in hand that fit|Energy in hand|Supporters in hand|Items in hand|Evolutions left in the deck that fit|Attackers left in the deck|Energy left in the deck".split("|")
CHOICES = """New Active: HP|New Active: Energy|New Active: can attack|New Active: damage|New Active: can Knock Out|New Active: survives the reply|New Active: ex|New Active: Retreat Cost
Target: HP left|Target: damage on it|Target: Energy|Target: ex|Target: evolved|Target: Active|Target: can attack
Wants: Basic, Bench is small|Wants: Basic|Wants: evolution that fits|Wants: evolution that doesn't fit|Wants: Energy it needs|Wants: other Energy|Wants: Supporter|Wants: Item|Wants: Tool|Wants: Stadium
Wants: a second copy|Wants: strong attackers|Wants: ex|Discards Energy first""".replace("\n", "|").split("|")
FACTS = ["Own " + n[0].lower() + n[1:] for n in PUBLIC + HELD] + ["Rival's " + n[0].lower() + n[1:] for n in PUBLIC]
PHASES = ["early", "middle", "late"]
USE_JUDGE, USE_CHOICES = OLD_NUMBERS, OLD_NUMBERS + 1
JUDGE = OLD_NUMBERS + 2
CHOICE = JUDGE + len(FACTS) * len(PHASES)
THINK = CHOICE + len(CHOICES)
PLAN = ["Plans kept", "Actions ahead", "Positions tried", "Guesses at hidden cards", "Lines played on", "Times each", "Trust in that", "Tries for luck", "Use the chain"] + ["Rule %d" % n for n in range(1, 25)]
RICH = THINK + len(PLAN)                         # the rules of chain.c start here
CHAIN_RULES, RULE_SIZE = 160, 20
SIZE = RICH + CHAIN_RULES * RULE_SIZE
STOCK = AI + [0] * (SIZE - OLD_NUMBERS)          # plays like the original
POSITION = 2 * (4 + len(FACTS))
SEE = 2 * (8 + 180 + 24 + 64 + 128 + 74 + 12)      # see.h
RESULT = struct.Struct("<7i")
JOB = struct.Struct("<I4B%di120H" % (2 * len(STOCK)))


def unpack(folder):
    """Makes the file `rom` from data.xz, when it is missing or belongs to an older engine. It holds the tables that the duel code reads,
    at the places where the RSPK game has them: cards, texts, effects. The rest is empty, so it isn't a game"""
    rom, want = folder + "/rom", json.load(open(folder + "/info.json"))["rom"]
    if os.path.exists(rom) and hashlib.sha1(open(rom, "rb").read()).hexdigest() == want: return
    if not os.path.exists(folder + "/data.xz"): return
    data = lzma.decompress(open(folder + "/data.xz", "rb").read())
    if hashlib.sha1(data).hexdigest() != want: raise SystemExit("engine/rspk/data.xz and info.json don't belong together. Download the folder again.")
    with open(rom + ".new", "wb") as f: f.write(data)
    os.replace(rom + ".new", rom)


class Game:
    def __init__(s, folder):
        unpack(folder)
        s.folder = folder
        info = s.info = json.load(open(folder + "/info.json"))
        s.rom = open(folder + "/rom", "rb").read()
        s.cards, s.id = [], {}
        for i in range(info["count"]):
            o = info["cards"] - 0x8000000 + 48 * i
            cid, name = (s.text(struct.unpack_from("<I", s.rom, o + k)[0]) for k in (0, 4))
            s.cards.append(dict(id=cid, name=name, kind=s.rom[o + 8], stage=s.rom[o + 9], type=s.rom[o + 10]))
            s.id.setdefault(cid, i)
        s.decks = s.read_decks(open(folder + "/decks.txt", encoding="utf-8").read())

    def text(s, p):
        o = p - 0x8000000
        return s.rom[o:s.rom.index(b"\0", o)].decode("latin1") if p else ""

    def read_decks(s, text):
        """name, cards, main Energy type of every deck of 60"""
        out = []
        for part in re.split(r"^\[", text, flags=re.M)[1:]:
            head, *lines = part.split("\n")
            number, name = head.split("]", 1)
            cards = []
            for l in lines:
                m = re.match(r"(\d+)\s+(\S+)", l)
                if m and m[2] in s.id: cards += [s.id[m[2]]] * int(m[1])
            if len(cards) == 60:
                out.append(dict(number=int(number), name=re.sub(r"\s+\(.*", "", name.strip()), source=(re.findall(r"\s\((.*)\)\s*$", name) or [""])[0], cards=cards))
        return out


def whole(b): return list(b) + [0] * (SIZE - len(b)) if len(b) < SIZE else b     # brains from before the chains are shorter

def pack(cards_a, cards_b, seed, brain_a=STOCK, brain_b=STOCK, levels=(1, 1), trace=0, wild=0):
    return JOB.pack(seed & 0xFFFFFFFF, *levels, trace, wild, *whole(brain_a), *whole(brain_b), *cards_a, *cards_b)


NETS = []            # files of networks. A brain with -1 as USE_JUDGE uses the first

class Runner:
    """One duel process. play() returns None if the duel crashed or got stuck."""
    def __init__(s, folder): s.folder, s.p, s.why = folder, None, ""

    def play(s, job, trace=False):
        if s.p is None:
            s.p = subprocess.Popen([s.folder + "/runner", s.folder + "/rom", s.folder + "/ram"] + NETS, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        steps = []
        try:
            s.p.stdin.write(job); s.p.stdin.flush()
            while trace == 2:                   # positions for learning: who has just moved, phase, turn, facts
                x = s.p.stdout.read(4)
                if len(x) < 4: break
                if x == b"\xff\xff\xff\xff": s.p.stdout.read(4); break
                steps.append(s.p.stdout.read(POSITION))
            while trace == 5:
                x = s.p.stdout.read(4)
                if len(x) < 4: break
                if x == b"\xff\xff\xff\xff": s.p.stdout.read(4); break
                steps.append(s.p.stdout.read(SEE))
            while trace == 1:
                x = s.p.stdout.read(8)
                if len(x) < 8: break
                x = struct.unpack("<2I", x)
                if x[0] == 0xFFFFFFFF: break
                steps.append(x)
            r = s.p.stdout.read(RESULT.size)
            if trace == 4: steps = struct.unpack("<%di" % CHAIN_RULES, s.p.stdout.read(4 * CHAIN_RULES))
        except (BrokenPipeError, struct.error): r = b""
        if len(r) < RESULT.size:
            s.p.kill(); s.why = "stopped with code %d" % s.p.wait(); s.p = None
            return (None, steps) if trace else None
        r = RESULT.unpack(r)
        return (r, steps) if trace else r

    def stop(s):
        if s.p: s.p.stdin.close(); s.p.wait(); s.p = None
