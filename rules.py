"""The language of the decision chains: what a rule can say, how it reads in words, a library of rules, and how rules change.
The numbers are those of engine/chain.c."""
import json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + "/engine")
import duels
G = duels.Game(HERE + "/engine/rspk")
DECKS = G.read_decks(open(HERE + "/engine/" + os.environ.get("DECKS", "limitless.txt"), encoding="utf-8").read())      # only the tournament decks from Limitless
CARD, IN_DECKS = {}, {}                                     # name -> a card of that name, and which decks play it
for _i, _d in enumerate(DECKS):
    for _c in set(_d["cards"]): _n = G.cards[_c]["name"]; CARD.setdefault(_n, _c); IN_DECKS.setdefault(_n, set()).add(_i)
NAME = lambda c: G.cards[c]["name"]
TYPES = "Grass Fire Water Lightning Psychic Fighting Darkness Metal Dragon Colorless".split()

DO, NEVER = 1, 2
BENCH, EVOLVE, ATTACH, TRAINER, RETREAT, POWER, ATTACK, STADIUM, END, TAKE, DISCARD, SEND, HIT, HELP, OPENING = 0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15
KIND = {0: "play {c}", 1: "evolve into {c}", 2: "attach {c}", 3: "play {c}", 4: "retreat", 5: "use the Power of {c}", 6: "attack", 8: "use the Stadium", 9: "end the turn", 10: "take {c}", 11: "discard {c}", 12: "send out {c}", 13: "aim at {c}", 14: "choose {c} of its own", 15: "open with {c}"}
THING = {0: "a Basic Pokemon", 1: "any Evolution", 2: "any Energy", 3: "any Trainer", 5: "any Pokemon", 10: "any card", 11: "any card", 12: "any Pokemon", 13: "any Pokemon", 14: "any Pokemon", 15: "any Basic"}
WHAT = {1: "{a}", 2: "a Supporter", 3: "an Item", 4: "a Tool", 5: "a Stadium", 6: "a basic Energy", 7: "a Special Energy", 8: "a {t} card", 9: "a Pokemon-ex", 10: "a Pokemon that isn't an ex", 11: "a {s}", 12: "a Pokemon with a Power", 13: "a Pokemon", 14: "an Energy", 15: "anything but {a}", 16: "an Evolution", 17: "a Trainer"}
STAGE = ["Basic", "Stage 1", "Stage 2"]
# measure: words for "at least N", words for "at most N" ({n} is the number), lowest and highest useful number. Yes or no: words for yes, for no
M = {
 1: ("it is its turn {n} or later", "it is no later than its turn {n}", 1, 15), 2: ("it has {n} or more Prizes left", "it has {n} or fewer Prizes left", 1, 6), 3: ("the rival has {n} or more Prizes left", "the rival has {n} or fewer Prizes left", 1, 6),
 4: ("it is behind by {n} or more Prizes", "it is behind by {n} Prizes at most", -4, 5), 5: ("it holds {n} or more cards", "it holds {n} or fewer cards", 0, 10), 6: ("the rival holds {n} or more cards", "the rival holds {n} or fewer cards", 0, 10),
 7: ("its deck has {n} or more cards", "its deck has {n} or fewer cards", 2, 40), 8: ("its deck has {n} or more cards more than the rival's", "its deck is at most {n} cards bigger than the rival's", -12, 12), 9: ("its Bench has {n} or more", "its Bench has {n} or fewer", 0, 5),
 10: ("the rival's Bench has {n} or more", "the rival's Bench has {n} or fewer", 0, 5), 11: ("it has {n} or more Energy in play", "it has {n} or fewer Energy in play", 0, 10), 12: ("its Active has {n} HP or more left", "its Active has {n} HP or less left", 10, 150, 10),
 13: ("its Active has {n} damage or more", "its Active has {n} damage or less", 0, 100, 10), 14: ("its Active is short of {n} or more Energy", "its Active is short of {n} Energy at most", 0, 4), 15: ("its Active can do {n} damage or more", "its Active can do {n} damage at most", 0, 100, 10),
 16: ("its Active can Knock Out the rival's now", "its Active can't Knock Out the rival's now"), 17: ("the rival's Active threatens a Knock Out", "the rival's Active doesn't threaten a Knock Out"), 18: ("{n} or more Benched Pokemon are ready to attack", "{n} or fewer Benched Pokemon are ready to attack", 0, 3),
 19: ("the rival's Active has {n} HP or more left", "the rival's Active has {n} HP or less left", 10, 150, 10), 20: ("the rival's Active has {n} or more Energy", "the rival's Active has {n} or fewer Energy", 0, 4), 21: ("the rival's Active is a Pokemon-ex", "the rival's Active isn't a Pokemon-ex", 2, 2),
 22: ("the rival's Active has evolved {n} times or more", "the rival's Active has evolved {n} times at most", 0, 2), 23: ("retreating costs {n} or more", "retreating costs {n} or less", 0, 4), 24: ("its Active has a Special Condition", "its Active has no Special Condition"), 25: ("the rival's Active has a Special Condition", "the rival's Active has no Special Condition"),
 26: ("a Stadium of the rival is in play", "no Stadium of the rival is in play", 2, 2), 27: ("the rival has {n} or more Tools and Stadiums in play", "the rival has {n} or fewer Tools and Stadiums in play", 0, 3), 28: ("it has {n} or more evolved Pokemon", "it has {n} or fewer evolved Pokemon", 0, 4), 29: ("the rival has {n} or more evolved Pokemon", "the rival has {n} or fewer evolved Pokemon", 0, 4),
 30: ("it has {n} or more Pokemon-ex in play", "it has {n} or fewer Pokemon-ex in play", 0, 3), 31: ("the rival has {n} or more Pokemon-ex in play", "the rival has {n} or fewer Pokemon-ex in play", 0, 3), 32: ("it has played a Supporter this turn", "it hasn't played a Supporter this turn"), 33: ("it has attached Energy this turn", "it hasn't attached Energy this turn"),
 34: ("{n} or more Energy are in its discard pile", "{n} or fewer Energy are in its discard pile", 0, 8), 35: ("{n} or more Pokemon are in its discard pile", "{n} or fewer Pokemon are in its discard pile", 0, 8), 36: ("it holds {n} or more Supporters", "it holds {n} or fewer Supporters", 0, 3), 37: ("it holds {n} or more Energy", "it holds {n} or fewer Energy", 0, 4),
 38: ("it holds {n} or more Basics", "it holds {n} or fewer Basics", 0, 3), 39: ("it holds {n} or more Evolutions that fit", "it holds {n} or fewer Evolutions that fit", 0, 3), 40: ("{n} or more {a} are in play on its side", "{n} or fewer {a} are in play on its side", 0, 3), 41: ("it holds {n} or more {a}", "it holds {n} or fewer {a}", 0, 3),
 42: ("{n} or more {a} are in its discard pile", "{n} or fewer {a} are in its discard pile", 0, 3), 43: ("{n} or more {a} are left in its deck", "{n} or fewer {a} are left in its deck", 0, 3), 44: ("the rival has {n} or more {a} in play", "the rival has {n} or fewer {a} in play", 0, 2), 45: ("it has {n} or more {t} Pokemon in play", "it has {n} or fewer {t} Pokemon in play", 0, 4),
 46: ("the rival's Active is {t}", "the rival's Active isn't {t}"), 47: ("its Pokemon have {n} damage or more in all", "its Pokemon have {n} damage or less in all", 0, 200, 10), 48: ("its Active has {n} or more Energy", "its Active has {n} or fewer Energy", 0, 5), 49: ("its Active is a Pokemon-ex", "its Active isn't a Pokemon-ex", 2, 2),
 50: ("it holds {n} or more cards more than the rival", "it holds at most {n} cards more than the rival", -6, 6), 51: ("the rival has {n} or more Energy in play", "the rival has {n} or fewer Energy in play", 0, 8),
 60: ("it already has {n} or more of that in play", "it has {n} or fewer of that in play", 0, 3), 61: ("it holds {n} or more of that card", "it holds {n} or fewer of that card", 0, 3), 62: ("that card has {n} HP or more", "that card has {n} HP or less", 40, 120, 10), 63: ("that card's best attack does {n} or more", "that card's best attack does {n} or less", 0, 100, 10), 64: ("that card is Stage {n} or higher", "that card is Stage {n} or lower", 0, 2),
 65: ("that card is a Pokemon-ex", "that card isn't a Pokemon-ex", 2, 2), 66: ("one of its Pokemon needs that Energy", "none of its Pokemon needs that Energy"), 67: ("that card fits a Pokemon in play", "that card fits no Pokemon in play"), 68: ("that card's first attack costs {n} or more", "that card's first attack costs {n} or less", 0, 4), 69: ("{n} or more of that card are left in the deck", "{n} or fewer of that card are left in the deck", 0, 3),
 80: ("the Pokemon has {n} or more Energy", "the Pokemon has {n} or fewer Energy", 0, 5), 81: ("the Pokemon is short of {n} or more Energy", "the Pokemon is short of {n} Energy at most", 0, 4), 82: ("the Pokemon's dearest attack costs {n} or more", "the Pokemon's dearest attack costs {n} or less", 1, 5), 83: ("the Pokemon's best attack does {n} or more", "the Pokemon's best attack does {n} or less", 0, 100, 10),
 84: ("the Pokemon has {n} HP or more left", "the Pokemon has {n} HP or less left", 10, 150, 10), 85: ("the Pokemon has {n} damage or more", "the Pokemon has {n} damage or less", 0, 100, 10), 86: ("the Pokemon has {n} full HP or more", "the Pokemon has {n} full HP or less", 40, 150, 10), 87: ("the Pokemon has evolved {n} times or more", "the Pokemon has evolved {n} times at most", 0, 2),
 88: ("the Pokemon is a Pokemon-ex", "the Pokemon isn't a Pokemon-ex", 2, 2), 89: ("it is the Active", "it is on the Bench"), 90: ("the Pokemon has a Tool", "the Pokemon has no Tool"), 91: ("the Pokemon can attack now", "the Pokemon can't attack now"), 92: ("the Pokemon has a Special Condition", "the Pokemon has no Special Condition"), 93: ("its Active can Knock Out that Pokemon now", "its Active can't Knock Out that Pokemon now"),
 94: ("this Energy makes a new attack possible", "this Energy makes no new attack possible"), 95: ("an attack of the Pokemon asks for that type", "no attack of the Pokemon asks for that type"), 96: ("the Pokemon would do {n} damage or more", "the Pokemon would do {n} damage or less", 0, 100, 10), 97: ("the Pokemon would Knock Out the rival's Active", "the Pokemon wouldn't Knock Out the rival's Active"), 98: ("the Pokemon's retreat costs {n} or more", "the Pokemon's retreat costs {n} or less", 0, 4), 99: ("the Pokemon has a Power", "the Pokemon has no Power"),
 100: ("the attack's printed damage is {n} or more", "the attack's printed damage is {n} or less", 0, 100, 10), 101: ("the attack costs {n} or more", "the attack costs {n} or less", 0, 5), 102: ("the attack has an effect", "the attack has no effect"), 103: ("it isn't the first attack", "it is the first attack"),
 110: ("this takes {n} HP or more from the rival", "this takes {n} HP or less from the rival", 0, 100, 10), 111: ("this wins {n} or more Prizes", "this wins {n} or fewer Prizes", 1, 2), 112: ("this gives the rival {n} or more Prizes", "this gives the rival {n} Prizes at most", 0, 2), 113: ("this leaves its hand {n} or more cards bigger", "this leaves its hand at most {n} cards bigger", -5, 6), 114: ("this leaves the rival's hand {n} or more cards bigger", "this leaves the rival's hand at most {n} cards bigger", -6, 4),
 115: ("this adds {n} or more Energy to its side", "this adds {n} Energy at most to its side", -3, 4), 116: ("this adds {n} or more Pokemon to its side", "this adds {n} Pokemon at most to its side", -1, 3), 117: ("this makes {n} or more Pokemon ready to attack", "this makes {n} Pokemon at most ready to attack", -1, 2), 118: ("this wins the duel", "this doesn't win the duel"), 119: ("this leaves its own Pokemon with {n} HP or more extra", "this leaves its own Pokemon with {n} HP extra at most", -60, 60, 10),
 120: ("this takes {n} or more Energy from the rival", "this takes {n} Energy at most from the rival", 0, 2), 121: ("this evolves {n} or more of its Pokemon", "this evolves {n} of its Pokemon at most", 0, 2)}
YESNO = {21, 26, 49, 65, 88}
BOARD = [m for m in M if m < 60]; NAMED = {40, 41, 42, 43, 44}; TYPED = {45, 46}
GAIN = list(range(110, 122)); OF_CARD = [60, 61, 62, 63, 64, 65, 66, 67, 68, 69]; OF_MON = list(range(80, 100))
FOR = {BENCH: [60, 61, 62, 63, 65, 68, 69, 119, 115, 113], EVOLVE: [60, 63, 64, 65, 69, 80, 81, 82, 84, 85, 89, 91, 119, 113, 117], ATTACH: [66] + [80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 91, 94, 95, 96, 97, 99, 117], TRAINER: [61, 69, 88, 89, 90, 80, 81] + GAIN,
       RETREAT: [80, 81, 82, 83, 84, 85, 87, 88, 91, 96, 97, 98, 115], POWER: [60, 84, 85, 88, 89] + GAIN, ATTACK: [84, 85, 88, 100, 101, 102, 103] + [110, 111, 112, 113, 114, 115, 118, 119, 120], STADIUM: GAIN, END: [],
       TAKE: OF_CARD, DISCARD: OF_CARD, SEND: [80, 81, 82, 83, 84, 85, 86, 87, 88, 91, 96, 97, 98, 99], HIT: [80, 81, 83, 84, 85, 86, 87, 88, 89, 90, 91, 93, 96, 97, 99], HELP: [80, 81, 82, 83, 84, 85, 87, 88, 89, 91, 96, 97, 99], OPENING: [61, 62, 63, 65, 68]}
CARDS_FIT = {BENCH: [9, 10, 12, 8], EVOLVE: [9, 11, 12, 8], ATTACH: [6, 7, 8], TRAINER: [2, 3, 4, 5], POWER: [9, 10, 16], TAKE: [2, 3, 5, 6, 7, 9, 11, 12, 13, 14, 16, 17, 8], DISCARD: [2, 3, 4, 5, 6, 7, 9, 11, 13, 14, 16, 17], SEND: [9, 10, 11, 12, 16, 8], HIT: [9, 10, 11, 12, 16, 8], HELP: [9, 10, 11, 12, 16, 8], OPENING: [9, 10, 12, 8], RETREAT: [9, 10, 11, 12, 16, 8], ATTACK: [9, 10, 11, 16, 8]}
G_CARD = {n: G.cards[c] for n, c in CARD.items()}
POKEMON = [n for n, c in G_CARD.items() if c["kind"] == 0]; BASICS = [n for n in POKEMON if G_CARD[n]["stage"] == 0]; EVOS = [n for n in POKEMON if G_CARD[n]["stage"]]; TRAINERS = [n for n, c in G_CARD.items() if c["kind"] == 1]; ENERGY = [n for n, c in G_CARD.items() if c["kind"] == 2]
NAMES_FOR = {BENCH: BASICS, EVOLVE: EVOS, ATTACH: ENERGY, TRAINER: TRAINERS, RETREAT: POKEMON, POWER: POKEMON, ATTACK: POKEMON, TAKE: list(CARD), DISCARD: list(CARD), SEND: POKEMON, HIT: POKEMON, HELP: POKEMON, OPENING: BASICS}

def make(mode, kind, card=None, mon=None, pick=0, conds=()):
    """card and mon: a name, a (what, detail) pair, or None. pick: a measure, negative for the lowest. conds: (measure, op, number, detail)"""
    f = lambda x: [0, 0] if x is None else [1, CARD[x]] if isinstance(x, str) else list(x)
    r = [mode, kind] + f(card) + f(mon) + [abs(pick), -1 if pick < 0 else 1]
    for c in conds: m, op, n = c[:3]; a = c[3] if len(c) > 3 else 0; r += [m, {">": 1, "<": 2, "=": 3, "!": 4}.get(op, op), n, CARD[a] if isinstance(a, str) else a]
    return r + [0] * (20 - len(r))

def words(r):
    thing = lambda w, a: WHAT[w].format(a=NAME(a) if a < len(G.cards) else "?", t=TYPES[a] if a < 10 else "?", s=STAGE[min(a, 2)] if a >= 0 else "?")
    mode, kind = r[:2]; card = thing(r[2], r[3]) if r[2] else THING.get(kind, "")
    s = KIND.get(kind, "?").format(c=card)
    if kind == RETREAT: s += " for " + (thing(r[4], r[5]) if r[4] else thing(r[2], r[3]) if r[2] else "a Benched Pokemon")
    elif kind == ATTACK and (r[2] or r[4]): s += " with " + (thing(r[2], r[3]) if r[2] else thing(r[4], r[5]))
    elif r[4]: s += " to " * (kind == ATTACH) + " on " * (kind in (TRAINER, EVOLVE)) + " with " * (kind not in (ATTACH, TRAINER, EVOLVE)) + thing(r[4], r[5])
    c = []
    for k in range(8, 20, 4):
        m, op, n, a = r[k:k + 4]
        if not m: continue
        x = M[m]; d = dict(n=n, a=NAME(a) if a < len(G.cards) else "?", t=TYPES[a] if 0 <= a < 10 else "?")
        if m == 26 and op > 2 and n == 1: c.append("its own Stadium %s in play" % ("is" if op == 3 else "isn't"))
        elif len(x) == 2 or m in YESNO: yes = (n >= x[2] if len(x) > 2 else n >= 1) if op in (1, 3) else (n < 1 if len(x) == 2 else n < x[2]) if op == 2 else n == 0; yes = (not yes) if op == 2 else yes; c.append(x[0 if yes else 1].format(**d))
        elif m == 8 and op < 3: c.append("its deck is " + ("no smaller" if op == 1 else "no bigger") + " than the rival's" if n == 0 else "its deck is %d or more cards %s than the rival's" % (abs(n), "bigger" if op == 1 else "smaller") if (op == 1) == (n > 0) else "its deck is at most %d cards %s than the rival's" % (abs(n), "smaller" if op == 1 else "bigger"))
        elif op == 1: c.append(x[0].format(**d))
        elif op == 2: c.append(x[1].format(**d))
        else: c.append(x[0].replace("{n} or more", "exactly {n}" if op == 3 else "not {n}").replace("or later", "exactly").format(**d))
    if c: s += " if " + " and ".join(c)
    if r[6]:
        best = {60: "copies in play", 61: "copies held", 62: "HP", 63: "damage", 64: "Stage", 65: "Prizes", 68: "cost", 69: "copies left", 80: "Energy", 81: "Energy missing", 82: "dearest attack", 83: "damage", 84: "HP left", 85: "damage on it", 86: "full HP", 87: "evolved", 88: "Prizes", 89: "Active", 91: "ready", 96: "damage now", 97: "Knock Out", 98: "retreat cost", 100: "printed damage", 101: "cost", 102: "effects", 110: "HP taken", 111: "Prizes won", 112: "Prizes given", 113: "cards gained", 114: "rival's cards", 115: "Energy gained", 117: "ready attackers", 119: "own HP saved", 120: "Energy taken", 95: "right type", 94: "new attack", 93: "Knock Out", 116: "Pokemon gained", 118: "wins", 114: "rival's cards", 121: "evolved", 90: "Tools", 92: "Conditions", 103: "later attack", 66: "needed", 67: "fits", 99: "Power"}.get(r[6], "")
        s += " (first: %s %s)" % ("least" if r[7] < 0 else "most", best)
    return ("Never " if mode == NEVER else "") + (s if mode == NEVER else s[0].upper() + s[1:])

def brain(rules, planner=None):
    """planner: a brain that plans the turn and decides whatever the rules leave open. Without one, only the rules play"""
    return list((planner or duels.STOCK)[:duels.THINK + 8]) + [3 if planner else 2] + [0] * 24 + [x for r in rules[:duels.CHAIN_RULES] for x in r] + [0] * (duels.RULE_SIZE * (duels.CHAIN_RULES - len(rules)))
def decks_for(r):
    """The decks where a rule can matter: those that play every card it names"""
    s = set(range(len(DECKS)))
    if r[2] == 1 and r[1] != HIT: s &= IN_DECKS.get(NAME(r[3]), set())
    if r[4] == 1 and r[1] != HIT: s &= IN_DECKS.get(NAME(r[5]), set())
    for k in range(8, 20, 4):
        if r[k] in (40, 41, 42, 43): s &= IN_DECKS.get(NAME(r[k + 3]), set())
    return s

# ---- The library: rules written by hand. A list instead of a number means that all of these are variants ----
L = []
def add(group, mode, kind, card=None, mon=None, pick=0, conds=()):
    if any(isinstance(x, str) and x not in CARD for x in (card, mon)) or any(len(c) > 3 and isinstance(c[3], str) and c[3] not in CARD for c in conds): return
    L.append((group, mode, kind, card, mon, pick, conds))
def variants(t): n = 1; [n := n * len(x) for c in t[6] for x in c if isinstance(x, list)]; return n * (len(t[5]) if isinstance(t[5], list) else 1)
def sample(t, rng):
    g, mode, kind, card, mon, pick, conds = t; f = lambda x: rng.choice(x) if isinstance(x, list) else x
    return make(mode, kind, card, mon, f(pick), [tuple(f(x) for x in c) for c in conds])

def library():
    A = add; S = "Staple cards"; B = "Bread and butter"; O = "Odd ideas"; P = "Pokemon"
    # -- Supporters and other staples
    A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(4, ">", [1, 2, 3, 4])]); A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(3, "<", [1, 2, 3]), (6, ">", [3, 4, 5, 6])]); A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(1, "<", [1, 2, 3]), (113, ">", [1, 2, 3])])
    A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(113, ">", [1, 2, 3, 4])]); A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(114, "<", [-3, -2, -1]), (113, ">", [-1, 0, 1])]); A(S, NEVER, TRAINER, "Rocket's Admin.", None, 0, [(4, "<", [-3, -2, -1, 0])]); A(S, NEVER, TRAINER, "Rocket's Admin.", None, 0, [(39, ">", [1, 2])])
    A(S, DO, TRAINER, "Rocket's Admin.", None, 0, [(7, "<", [4, 6, 8, 10])])
    for n in ("Steven's Advice", "Holon Scientist", "Copycat", "Prof. Oak's Research", "Holon Adventurer", "TV Reporter", "Mary's Request"):
        A(S, DO, TRAINER, n, None, 0, [(113, ">", [1, 2, 3, 4])]); A(S, DO, TRAINER, n, None, 0, [(5, "<", [2, 3, 4, 5, 6])]); A(S, NEVER, TRAINER, n, None, 0, [(7, "<", [5, 8, 12, 16])])
    A(S, DO, TRAINER, "Steven's Advice", None, 0, [(10, ">", [2, 3, 4])]); A(S, DO, TRAINER, "Copycat", None, 0, [(50, "<", [-4, -3, -2, -1])]); A(S, DO, TRAINER, "Mary's Request", None, 0, [(28, "<", [0, 1])])
    for n in ("Holon Mentor", "Lanette's Net Search", "Pokemon Fan Club", "Dual Ball", "Great Ball"):
        A(S, DO, TRAINER, n, None, 0, [(1, "<", [1, 2, 3, 4])]); A(S, DO, TRAINER, n, None, 0, [(9, "<", [0, 1, 2, 3])]); A(S, NEVER, TRAINER, n, None, 0, [(9, ">", [3, 4, 5])])
    A(S, DO, TRAINER, "Holon Transceiver", None, 0, [(36, "<", [0, 1]), (32, "<", 0)]); A(S, DO, TRAINER, "Holon Transceiver")
    for n in ("Celio's Network", "Professor Elm's Training Method", "Wally's Training", "Rocket's Poke Ball"): A(S, DO, TRAINER, n); A(S, DO, TRAINER, n, None, 0, [(39, "<", [0, 1])]); A(S, DO, TRAINER, n, None, 0, [(28, "<", [0, 1, 2])])
    A(S, DO, TRAINER, "Scott", None, 0, [(36, "<", [0, 1])]); A(S, DO, TRAINER, "Castaway", None, 0, [(37, "<", [0, 1, 2])]); A(S, DO, TRAINER, "Castaway")
    A(S, DO, TRAINER, "Rare Candy"); A(S, DO, TRAINER, "Rare Candy", None, 0, [(121, ">", [1, 2])]); A(S, NEVER, EVOLVE, (11, 1), None, 0, [(41, ">", 1, "Rare Candy"), (39, ">", [1, 2])]); A(S, DO, TAKE, "Rare Candy", None, 0, [(41, "<", 0, "Rare Candy")])
    A(S, DO, TRAINER, "Pokemon Retriever", None, 0, [(35, ">", [2, 3, 4, 5])]); A(S, DO, TRAINER, "VS Seeker", None, 0, [(36, "<", 0), (32, "<", 0)]); A(S, DO, TRAINER, "Swoop! Teleporter", None, 0, [(1, "<", [2, 3, 5])])
    A(S, DO, TRAINER, "Windstorm", None, 0, [(27, ">", [1, 2])]); A(S, NEVER, TRAINER, "Windstorm", None, 0, [(27, "<", 0)])
    for n in ("Pow! Hand Extension", "Pokemon Reversal"): A(S, DO, TRAINER, n, None, 0, [(16, "<", 0)]); A(S, DO, TRAINER, n, None, 0, [(20, ">", [1, 2, 3])]); A(S, NEVER, TRAINER, n, None, 0, [(16, ">", 1)])
    A(S, DO, TRAINER, "Energy Removal 2", None, 0, [(51, ">", [1, 2, 3])]); A(S, DO, TRAINER, "Energy Removal 2", None, 0, [(20, ">", [1, 2])])
    for n in ("Warp Point", "Switch"): A(S, DO, TRAINER, n, None, 0, [(18, ">", 1), (14, ">", [1, 2])]); A(S, DO, TRAINER, n, None, 0, [(24, ">", 1)]); A(S, DO, TRAINER, n, None, 0, [(17, ">", 1), (18, ">", 1)]); A(S, NEVER, TRAINER, n, None, 0, [(18, "<", 0)])
    for n in ("Mr. Briney's Compassion", "Super Scoop Up"): A(S, DO, TRAINER, n, None, 0, [(47, ">", [40, 60, 80, 100]), (9, ">", [1, 2])]); A(S, NEVER, TRAINER, n, None, 0, [(47, "<", [10, 30, 50])])
    for n in ("Cursed Stone", "Crystal Beach", "Giant Stump", "Desert Ruins", "Battle Frontier", "Strange Cave", "Meteor Falls", "Island Cave", "Magnetic Storm"): A(S, DO, TRAINER, n); A(S, DO, TRAINER, n, None, 0, [(26, ">", 2)]); A(S, NEVER, TRAINER, n, None, 0, [(26, "=", 1)])
    A(S, DO, TRAINER, "Desert Ruins", None, 0, [(31, ">", [1, 2])]); A(S, NEVER, TRAINER, "Desert Ruins", None, 0, [(30, ">", [1, 2])]); A(S, DO, TRAINER, "Giant Stump", None, 0, [(10, ">", [3, 4, 5])])
    A(S, DO, TRAINER, "Cessation Crystal", None, 0, [(89, ">", 1)]); A(S, NEVER, TRAINER, "Cessation Crystal", (12, 0))
    for n in ("Holon's Castform", "Holon's Magnemite", "Holon's Voltorb", "Holon's Electrode", "Holon's Magneton"): A(S, DO, ATTACH, n, None, 83, [(82, ">", [2, 3, 4])]); A(S, NEVER, BENCH if n in BASICS else EVOLVE, n, None, 0, [(9, ">", [1, 2, 3])])
    # -- Special Energy
    A(S, DO, ATTACH, "Scramble Energy", None, [83, 81, 84], [(4, ">", [1, 2])]); A(S, NEVER, ATTACH, "Scramble Energy", None, 0, [(4, "<", 0)]); A(S, DO, ATTACH, "Double Rainbow Energy", None, 83, [(81, ">", [1, 2])]); A(S, DO, ATTACH, "Boost Energy", None, 0, [(89, ">", 1), (94, ">", 1)]); A(S, NEVER, ATTACH, "Boost Energy", None, 0, [(94, "<", 0)]); A(S, NEVER, ATTACH, "Boost Energy", None, 0, [(89, "<", 0)])
    A(S, DO, ATTACH, "Warp Energy", None, 0, [(89, ">", 1), (18, ">", 1), (14, ">", [1, 2])]); A(S, DO, ATTACH, "Cyclone Energy", None, 0, [(89, ">", 1), (16, "<", 0)]); A(S, DO, ATTACH, "Heal Energy", None, 85, [(85, ">", [10, 20, 30])]); A(S, DO, ATTACH, "Darkness Energy", (8, 6), 83); A(S, DO, ATTACH, "Metal Energy", (8, 7), 83)
    # -- Pokemon with a job
    A(P, DO, POWER, "Pidgeot"); A(P, DO, TAKE, "Pidgeot", None, 0, [(40, "<", 0, "Pidgeot")]); A(P, DO, EVOLVE, "Pidgeot"); A(P, DO, ATTACK, "Jirachi", None, 0, [(1, "<", [1, 2, 3, 4]), (103, "<", 0)]); A(P, DO, OPENING, "Jirachi"); A(P, DO, OPENING, "Stantler"); A(P, DO, OPENING, "Girafarig"); A(P, DO, OPENING, "Eevee")
    A(P, DO, ATTACK, "Eevee", None, 0, [(1, "<", [1, 2, 3]), (103, "<", 0)]); A(P, DO, POWER, "Electrode ex", None, 0, [(34, ">", [3, 4, 5]), (4, ">", [-1, 0, 1, 2])]); A(P, DO, POWER, "Electrode ex", None, 0, [(117, ">", [1, 2])]); A(P, NEVER, POWER, "Electrode ex", None, 0, [(34, "<", [2, 3, 4])]); A(P, DO, BENCH, "Rayquaza ex", None, 0, [(11, ">", [1, 2, 3])]); A(P, DO, ATTACH, None, "Rayquaza ex", 95); A(P, DO, ATTACH, (6, 0), "Rayquaza ex", 95, [(80, "<", [2, 3, 4, 5])])
    A(P, DO, BENCH, "Lapras", None, 0, [(36, "<", 0)]); A(P, NEVER, BENCH, "Lapras", None, 0, [(36, ">", [1, 2])]); A(P, NEVER, ATTACH, None, "Pidgeot"); A(P, NEVER, ATTACH, None, "Pidgey"); A(P, NEVER, ATTACH, None, "Electrode ex")
    for i, d in enumerate(DECKS): pass
    for n in POKEMON:
        k = len(IN_DECKS[n]); c = G_CARD[n]
        if k < 1: continue
        A(P, DO, ATTACH, None, n, 95, [(81, ">", 1)]); A(P, DO, ATTACH, None, n, 95, [(80, "<", [0, 1, 2, 3])]); A(P, DO, TAKE, n, None, 0, [(60, "<", [0, 1, 2]), (61, "<", [0, 1])]); A(P, DO, SEND, n); A(P, DO, SEND, n, None, 0, [(91, ">", 1)]); A(P, NEVER, ATTACH, None, n); A(P, NEVER, ATTACH, None, n, 0, [(80, ">", [1, 2, 3, 4])])
        A(P, DO, RETREAT, None, n, 0, [(91, ">", 1), (14, ">", [1, 2])]); A(P, NEVER, DISCARD, n); A(P, DO, HELP, n)
        if c["stage"] == 0: A(P, NEVER, BENCH, n, None, 0, [(60, ">", [1, 2, 3])]); A(P, DO, BENCH, n, None, 0, [(60, "<", [0, 1, 2])]); A(P, DO, OPENING, n)
        else: A(P, DO, EVOLVE, n); A(P, DO, EVOLVE, n, None, 0, [(80, ">", [1, 2])])
        for i in (0, 1): A(P, DO, ATTACK, n, None, 0, [(103, "=", i), (1, "<", [2, 4, 6])]); A(P, DO, ATTACK, n, None, 0, [(103, "=", i), (110, ">", [10, 30, 50])])
        A(P, DO, POWER, n); A(P, NEVER, POWER, n, None, 0, [(119, "<", [-40, -20, -10])])
    for n in TRAINERS:
        A(S, DO, TRAINER, n); A(S, DO, TRAINER, n, None, 0, [(5, "<", [2, 3, 4, 5, 6])]); A(S, DO, TRAINER, n, None, 0, [(4, ">", [0, 1, 2, 3])]); A(S, DO, TRAINER, n, None, 0, [(1, "<", [1, 2, 3, 5])]); A(S, NEVER, TRAINER, n, None, 0, [(113, "<", [-4, -2, 0])]); A(S, DO, TAKE, n, None, 0, [(61, "<", 0)]); A(S, DO, DISCARD, n, None, 0, [(61, ">", [1, 2])]); A(S, NEVER, TRAINER, n, None, 0, [(1, "<", [1, 2, 3])]); A(S, NEVER, TRAINER, n, None, 0, [(5, ">", [4, 5, 6])])
    for n in ENERGY: A(S, DO, ATTACH, n, None, [83, -81, 84, 82], [(81, ">", 1)]); A(S, DO, ATTACH, n, None, 83, [(82, ">", [2, 3, 4])]); A(S, DO, TAKE, n, None, 0, [(66, ">", 1), (61, "<", [0, 1])]); A(S, DO, DISCARD, n, None, 0, [(61, ">", [1, 2])])
    # -- Attacking
    A(B, DO, ATTACK, None, None, 0, [(118, ">", 1)]); A(B, DO, ATTACK, None, None, -101, [(111, ">", [1, 2])]); A(B, DO, ATTACK, None, None, [110, 100, 111]); A(B, DO, ATTACK, None, None, 110, [(110, ">", [10, 20, 30, 40, 50])]); A(B, DO, ATTACK, None, None, 102, [(110, "<", [0, 10]), (102, ">", 1)])
    A(B, DO, ATTACK, None, None, 113, [(1, "<", [1, 2, 3]), (113, ">", [1, 2, 3])]); A(B, NEVER, ATTACK, None, None, 0, [(112, ">", 1), (111, "<", 0)]); A(B, NEVER, ATTACK, None, None, 0, [(119, "<", [-50, -30, -20]), (111, "<", 0)]); A(B, NEVER, ATTACK, None, None, 0, [(115, "<", [-3, -2, -1]), (111, "<", 0)]); A(B, DO, ATTACK, None, None, -115, [(111, ">", 1)]); A(B, DO, ATTACK, None, None, 121, [(121, ">", 1)])
    # -- Energy
    A(B, DO, ATTACH, None, None, [96, 83, 84], [(94, ">", 1), (89, ">", 1)]); A(B, DO, ATTACH, None, None, [83, 84, 82, -81], [(94, ">", 1)]); A(B, DO, ATTACH, None, None, [83, -81, 84, 95, 80], [(81, ">", 1), (95, ">", 1)]); A(B, DO, ATTACH, None, None, [83, -81, 84], [(81, ">", 1), (89, "<", 0)]); A(B, DO, ATTACH, None, None, [83, 84, 82])
    A(B, DO, ATTACH, (6, 0), None, 83, [(81, ">", 1), (95, ">", 1)]); A(B, NEVER, ATTACH, (7, 0), None, 0, [(81, "<", 0)]); A(B, NEVER, ATTACH, None, None, 0, [(81, "<", 0), (89, "<", 0)]); A(B, NEVER, ATTACH, None, None, 0, [(17, ">", 1), (89, ">", 1), (94, "<", 0)]); A(B, NEVER, ATTACH, None, None, 0, [(84, "<", [20, 30, 40]), (94, "<", 0)]); A(B, NEVER, ATTACH, None, None, 0, [(82, "<", 1), (80, ">", 1)])
    A(B, DO, ATTACH, None, (9, 0), 83, [(81, ">", 1)]); A(B, DO, ATTACH, None, (16, 0), 83, [(81, ">", 1)]); A(B, DO, ATTACH, None, (11, 2), 83, [(81, ">", 1)])
    # -- Bench and evolving
    A(B, DO, BENCH, None, None, [63, 62, 69, -60, 65], [(9, "<", [0, 1, 2, 3, 4])]); A(B, NEVER, BENCH, None, None, 0, [(9, ">", [2, 3, 4])]); A(B, NEVER, BENCH, (9, 0), None, 0, [(3, "<", [1, 2])]); A(B, NEVER, BENCH, None, None, 0, [(60, ">", [1, 2, 3])]); A(B, NEVER, BENCH, None, None, 0, [(62, "<", [40, 50]), (1, ">", [4, 6, 8])]); A(B, DO, BENCH, None, None, 119, [(119, ">", [70, 80, 90])])
    A(B, DO, EVOLVE, None, None, [83, 80, 89, 63, 84]); A(B, DO, EVOLVE, (11, 2), None, [80, 89, 63]); A(B, DO, EVOLVE, None, None, 80, [(89, ">", 1)]); A(B, DO, EVOLVE, None, None, 85, [(85, ">", [10, 20, 30])]); A(B, DO, EVOLVE, None, None, 80, [(117, ">", 1)])
    # -- Trainers and Powers by what they do
    A(B, DO, TRAINER, None, None, 111, [(111, ">", 1)]); A(B, DO, TRAINER, (3, 0), None, 113, [(113, ">", [0, 1, 2])]); A(B, DO, TRAINER, (2, 0), None, 113, [(113, ">", [1, 2, 3, 4])]); A(B, DO, TRAINER, (2, 0), None, 113, [(5, "<", [2, 3, 4, 5])]); A(B, DO, TRAINER, None, None, 121, [(121, ">", 1)]); A(B, DO, TRAINER, None, None, 116, [(116, ">", 1)]); A(B, DO, TRAINER, None, None, 115, [(115, ">", 1)]); A(B, DO, TRAINER, None, None, 117, [(117, ">", 1)])
    A(B, DO, TRAINER, None, None, 110, [(110, ">", [10, 20])]); A(B, DO, TRAINER, None, None, 120, [(120, ">", 1)]); A(B, DO, TRAINER, None, None, 119, [(119, ">", [10, 20, 30, 40])]); A(B, DO, TRAINER, (4, 0), None, [89, 83, 84, 80]); A(B, DO, TRAINER, (5, 0), None, 0, [(26, "!", 1)]); A(B, DO, TRAINER, (3, 0)); A(B, DO, TRAINER, (2, 0)); A(B, NEVER, TRAINER, (5, 0), None, 0, [(26, "=", 1)]); A(B, NEVER, TRAINER, (2, 0), None, 0, [(7, "<", [3, 5, 8, 12]), (113, ">", 1)]); A(B, NEVER, TRAINER, (2, 0), None, 0, [(8, "<", [-8, -5, -3]), (7, "<", [10, 15, 20]), (113, ">", 1)])
    A(B, NEVER, TRAINER, None, None, 0, [(112, ">", 1)]); A(B, NEVER, TRAINER, None, None, 0, [(115, "<", -1)]); A(B, DO, POWER, None, None, [113, 110, 115, 117]); A(B, DO, POWER, None, None, 113, [(113, ">", 1)]); A(B, DO, POWER, None, None, 115, [(115, ">", 1)]); A(B, DO, POWER, None, None, 110, [(110, ">", 10)]); A(B, DO, POWER, None, None, 119, [(119, ">", 10)]); A(B, NEVER, POWER, None, None, 0, [(112, ">", 1)]); A(B, DO, POWER, None, None, 111, [(111, ">", 1)]); A(B, DO, STADIUM, None, None, 0, [(113, ">", [0, 1])])
    # -- Retreating
    A(B, DO, RETREAT, None, None, [96, 84], [(97, ">", 1), (16, "<", 0)]); A(B, DO, RETREAT, None, None, [96, 84], [(91, ">", 1), (15, "<", 0)]); A(B, DO, RETREAT, None, None, [84, 96], [(17, ">", 1), (91, ">", 1), (23, "<", [0, 1, 2])]); A(B, DO, RETREAT, None, None, [84, -88], [(17, ">", 1), (49, ">", 2)]); A(B, NEVER, RETREAT, None, None, 0, [(23, ">", [1, 2, 3])]); A(B, NEVER, RETREAT, None, None, 0, [(91, "<", 0)]); A(B, DO, RETREAT, None, None, 96, [(24, ">", 1), (91, ">", 1)]); A(B, DO, RETREAT, None, None, -88, [(12, "<", [20, 30, 40]), (23, "<", [0, 1])])
    # -- Choices
    A(B, DO, SEND, None, None, [96, 84, 83, 80]); A(B, DO, SEND, None, None, 84, [(97, ">", 1)]); A(B, DO, SEND, None, None, [84, 96], [(91, ">", 1)]); A(B, DO, SEND, None, None, -88, [(91, "<", 0)]); A(B, DO, SEND, None, None, 98, [(98, "<", [0, 1])])
    A(B, DO, HIT, None, None, [88, 80, 87], [(93, ">", 1)]); A(B, DO, HIT, None, None, [-84, 80, 87, 88, 85, 83]); A(B, DO, HIT, None, None, 80, [(97, ">", 1)]); A(B, DO, HIT, (9, 0), None, -84); A(B, DO, HIT, (12, 0), None, -84, [(84, "<", [30, 50, 70])])
    A(B, DO, HELP, None, None, [83, 85, 80, 89]); A(B, DO, HELP, None, None, 83, [(81, ">", 1)]); A(B, DO, HELP, None, None, 85, [(85, ">", 20)])
    A(B, DO, TAKE, (16, 0), None, [63, 64], [(67, ">", 1), (61, "<", 0)]); A(B, DO, TAKE, (11, 0), None, [63, 69], [(9, "<", [0, 1, 2])]); A(B, DO, TAKE, (14, 0), None, 66, [(66, ">", 1), (37, "<", [0, 1])]); A(B, DO, TAKE, (2, 0), None, 69, [(36, "<", 0), (32, "<", 0)]); A(B, DO, TAKE, (13, 0), None, 63); A(B, DO, TAKE, (7, 0), None, 69, [(37, "<", 0)])
    A(B, DO, DISCARD, None, None, 61, [(61, ">", [2, 3])]); A(B, DO, DISCARD, (6, 0), None, 61, [(37, ">", [2, 3, 4])]); A(B, DO, DISCARD, (5, 0)); A(B, DO, DISCARD, (16, 0), None, 0, [(67, "<", 0), (60, ">", 1)]); A(B, DO, DISCARD, (2, 0), None, 61, [(36, ">", [2, 3])]); A(B, NEVER, DISCARD, None, None, 0, [(67, ">", 1)]); A(B, DO, OPENING, None, None, [62, 63, -68, -65, 61])
    # -- Odd ideas
    for t in range(10): A(O, NEVER, ATTACK, (8, t), None, 0, [(87, "<", 0)]); A(O, DO, ATTACH, (8, t), (8, t), 83); A(O, DO, HIT, (8, t), None, -84); A(O, DO, SEND, (8, t), None, 84, [(46, ">", 1, t)])
    A(O, DO, END, None, None, 0, [(7, "<", [2, 3, 4]), (8, "<", [-4, -2])]); A(O, NEVER, ATTACK, None, None, 0, [(1, "<", [1, 2])]); A(O, DO, RETREAT, None, (11, 0), 98, [(17, ">", 1), (91, "<", 0)]); A(O, NEVER, EVOLVE, None, None, 0, [(89, ">", 1), (91, ">", 1)]); A(O, NEVER, EVOLVE, None, None, 0, [(80, "<", 0), (28, ">", [1, 2])]); A(O, NEVER, ATTACH, None, None, 0, [(37, "<", 1), (81, "<", [0, 1])]); A(O, NEVER, TRAINER, (2, 0), None, 0, [(5, ">", [5, 6, 7])])
    A(O, DO, TRAINER, None, None, -114, [(114, "<", [-4, -3, -2]), (4, ">", 1)]); A(O, NEVER, ATTACK, None, None, 0, [(16, "<", 0), (17, "<", 0), (18, "<", 0), ][:3]); A(O, DO, ATTACK, None, None, 102, [(25, "<", 0), (17, ">", 1), (102, ">", 1)]); A(O, DO, BENCH, None, None, -62, [(17, ">", 1), (9, "<", 0)]); A(O, NEVER, BENCH, (9, 0), None, 0, [(4, "<", [-2, -1, 0])]); A(O, DO, ATTACH, None, None, -84, [(49, ">", 2), (89, "<", 0)])
    A(O, DO, RETREAT, None, None, 85, [(97, ">", 1), (3, "<", 2)]); A(O, DO, ATTACH, None, None, -80, [(80, "<", 0)]); A(O, NEVER, ATTACH, None, (9, 0), 0, [(3, "<", 2)]); A(O, NEVER, ATTACK, None, None, 0, [(110, "<", 0), (113, "<", 0), (102, "<", 0)])
library()
GROUPS = ["Bread and butter", "Staple cards", "Pokemon", "Odd ideas", "Invented", "Changed"]

# ---- Rules nobody wrote, and changes ----
def number(m, rng, near=None):
    x = M[m]
    if len(x) == 2: return rng.choice([0, 1])
    s = x[4] if len(x) > 4 else 1
    if near is None: return rng.randrange(x[2], x[3] + 1, s)
    return max(x[2], min(x[3], near + rng.choice([-2, -1, -1, 1, 1, 2]) * s))
def condition(kind, rng):
    own = FOR.get(kind, []); m = rng.choice(own if own and rng.random() < .55 else BOARD); a = CARD[pick_name(rng)] if m in NAMED else rng.randrange(10) if m in TYPED else 0; two = len(M[m]) == 2 or m in YESNO; op = rng.choice([1, 2]); n = number(m, rng); st = M[m][4] if len(M[m]) > 4 else 1
    if not two: n = max(n, M[m][2] + st) if op == 1 else min(n, M[m][3] - st)
    return [m, op, n, a] if not two else [m, op, (M[m][2] if len(M[m]) > 2 else 1) - (op == 2), a]
_names = list(IN_DECKS); _weight = [len(IN_DECKS[n]) for n in _names]
def pick_name(rng, among=None):
    if among is None: return rng.choices(_names, _weight)[0]
    return rng.choices(among, [len(IN_DECKS[n]) for n in among])[0]
def invent(rng):
    kind = rng.choice([BENCH, EVOLVE, ATTACH, ATTACH, TRAINER, TRAINER, TRAINER, RETREAT, POWER, ATTACK, ATTACK, TAKE, TAKE, DISCARD, SEND, HIT, HELP, OPENING]); r = [NEVER if rng.random() < .3 else DO, kind, 0, 0, 0, 0, 0, 1]; q = rng.random()
    def what(ks): w = rng.choice(ks); return [w, rng.randrange(10) if w == 8 else rng.randrange(3) if w == 11 else 0]
    if q < .35: r[2:4] = [1, CARD[pick_name(rng, NAMES_FOR[kind])]]
    elif q < .7: r[2:4] = what(CARDS_FIT[kind])
    if kind in (ATTACH, EVOLVE) and rng.random() < .4: r[4:6] = [1, CARD[pick_name(rng, POKEMON)]] if rng.random() < .5 else what([9, 10, 11, 12, 16, 8])
    if r[0] == DO and FOR[kind] and rng.random() < .8: r[6:8] = [rng.choice(FOR[kind]), rng.choice([1, 1, -1])]
    for _ in range(max(r[0] == NEVER and r[2] == 0, rng.choice([0, 1, 1, 2, 2, 3]))): r += condition(kind, rng)
    return r + [0] * (20 - len(r))
def tweak(r, rng):
    r = list(r); ks = [k for k in range(8, 20, 4) if r[k]]; q = rng.random()
    nums = [k for k in ks if len(M[r[k]]) > 2 and r[k] not in YESNO]
    if q < .5 and nums: k = rng.choice(nums); r[k + 2] = number(r[k], rng, r[k + 2])
    elif q < .62 and FOR.get(r[1]) and r[0] == DO: r[6:8] = [rng.choice(FOR[r[1]]), rng.choice([1, 1, -1])]
    elif q < .82 and len(ks) < 3: k = 8 + 4 * len(ks); r[k:k + 4] = condition(r[1], rng)
    elif q < .92 and ks: k = rng.choice(ks); rest = [r[j:j + 4] for j in ks if j != k]; r[8:] = sum(rest, []) + [0] * (12 - 4 * len(rest))
    elif ks: k = rng.choice(ks); r[k:k + 4] = condition(r[1], rng)
    return r

# ---- Chains to start from ----
START = {
 "Basic": [make(DO, BENCH, pick=63), make(DO, ATTACH, pick=83), make(DO, ATTACK, pick=100)],
 "Handmade": [
    make(DO, ATTACK, conds=[(118, ">", 1)]), make(DO, OPENING, "Jirachi"), make(DO, OPENING, pick=62),
    make(DO, POWER, "Pidgeot"), make(DO, TRAINER, "Rare Candy"), make(DO, EVOLVE, pick=80), make(NEVER, BENCH, conds=[(9, ">", 4)]), make(DO, BENCH, pick=63, conds=[(60, "<", 1)]), make(DO, BENCH, pick=63, conds=[(9, "<", 2)]),
    make(DO, TRAINER, (5, 0), conds=[(26, "!", 1)]), make(DO, TRAINER, "Windstorm", conds=[(27, ">", 1)]), make(NEVER, TRAINER, "Windstorm"), make(NEVER, TRAINER, conds=[(112, ">", 1)]), make(DO, TRAINER, pick=117, conds=[(117, ">", 1)]), make(DO, TRAINER, pick=116, conds=[(116, ">", 1), (9, "<", 3)]),
    make(DO, ATTACH, pick=96, conds=[(94, ">", 1), (89, ">", 1)]), make(DO, ATTACH, pick=83, conds=[(94, ">", 1)]), make(NEVER, ATTACH, conds=[(17, ">", 1), (89, ">", 1)]), make(DO, ATTACH, pick=83, conds=[(81, ">", 1), (95, ">", 1)]), make(DO, ATTACH, pick=83, conds=[(81, ">", 1)]),
    make(DO, TRAINER, "Rocket's Admin.", conds=[(4, ">", 3)]), make(NEVER, TRAINER, (2, 0), conds=[(8, "<", -4), (113, ">", 1), (7, "<", 15)]), make(DO, TRAINER, (3, 0), pick=113, conds=[(113, ">", 0)]), make(DO, TRAINER, (2, 0), pick=113, conds=[(113, ">", 1)]), make(DO, TRAINER, (4, 0), pick=83, conds=[(90, "<", 0)]),
    make(DO, POWER, pick=113, conds=[(112, "<", 0)]), make(DO, TRAINER, "Energy Removal 2"),
    make(DO, RETREAT, pick=84, conds=[(97, ">", 1), (16, "<", 0)]), make(DO, RETREAT, pick=96, conds=[(91, ">", 1), (15, "<", 0)]),
    make(DO, ATTACK, pick=-101, conds=[(111, ">", 1)]), make(NEVER, ATTACK, conds=[(112, ">", 1)]), make(DO, ATTACK, pick=110, conds=[(110, ">", 10)]), make(DO, ATTACK, pick=102),
    make(DO, SEND, pick=84, conds=[(97, ">", 1)]), make(DO, SEND, pick=84, conds=[(91, ">", 1)]), make(DO, SEND, pick=80), make(DO, HIT, pick=88, conds=[(93, ">", 1)]), make(DO, HIT, pick=80),
    make(DO, TAKE, (16, 0), pick=63, conds=[(67, ">", 1), (61, "<", 0)]), make(DO, TAKE, (11, 0), pick=63, conds=[(9, "<", 2)]), make(DO, TAKE, (14, 0), conds=[(66, ">", 1), (37, "<", 0)]), make(DO, DISCARD, pick=61, conds=[(61, ">", 2)]), make(DO, DISCARD, (6, 0), conds=[(37, ">", 2)])]}
