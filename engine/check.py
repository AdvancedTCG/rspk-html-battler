#!/usr/bin/env python3
"""Plays the same duels in the PC engine and in the GBA build under a processor emulator, and compares every action.

    python3 engine/check.py ENGINE ELF DUELS [LEVEL]      needs pip install unicorn
"""
import multiprocessing, random, struct, sys
import duels
from unicorn import *
from unicorn.arm_const import *

DUEL, STUB, STOP, TOP = 0x30040E4, 0xA000000, 0xA000F00, 0x3007E00
ARGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]


class Gba:
    def __init__(s, game, elf):
        from build import elf as read
        s.sym = read(elf)[2]
        u = s.u = Uc(UC_ARCH_ARM, UC_MODE_ARM); u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x8000000, 0x2000000); u.mem_write(0x8000000, game.rom)
        for a, n in ((0x2000000, 0x40000), (0x3000000, 0x8000), (STUB, 0x1000), (0x4000000, 0x1000), (0x5000000, 0x1000), (0x6000000, 0x20000), (0x7000000, 0x1000)): u.mem_map(a, n)
        u.hook_add(UC_HOOK_INTR, s.swi)
        u.reg_write(UC_ARM_REG_CPSR, 0xDF)
        u.emu_start(0x80000C0, s.sym["agb_main"] & ~1, count=5000000)
        s.start = [bytes(u.mem_read(0x2000000, 0x40000)), bytes(u.mem_read(0x3000000, 0x8000))]

    def swi(s, u, n, _):
        no = u.mem_read(u.reg_read(UC_ARM_REG_PC) - 2, 1)[0]; r = [u.reg_read(x) for x in ARGS]
        sg = lambda x: x - (x >> 31 << 32)
        if no in (6, 7):
            a, b = (sg(r[0]), sg(r[1])) if no == 6 else (sg(r[1]), sg(r[0]))
            q = abs(a) // abs(b) * (-1 if (a < 0) != (b < 0) else 1)
            for x, v in zip((0, 1, 3), (q, a - q * b, abs(q))): u.reg_write(ARGS[x], v & 0xFFFFFFFF)
        else: raise SystemExit("unexpected BIOS call %d" % no)

    def call(s, name, *a):
        for r, v in zip(ARGS, list(a) + [0] * (4 - len(a))): s.u.reg_write(r, v & 0xFFFFFFFF)
        s.u.reg_write(UC_ARM_REG_SP, TOP); s.u.reg_write(UC_ARM_REG_LR, STOP | 1); s.u.reg_write(UC_ARM_REG_CPSR, 0xFF)
        s.u.emu_start(s.sym[name] | 1, STOP)
        return s.u.reg_read(UC_ARM_REG_R0)

    def word(s, a): return struct.unpack("<i", s.u.mem_read(a, 4))[0]

    def sum(s):
        d = s.u.mem_read(DUEL, 0xAB4); h = 2166136261
        for i, b in enumerate(d):
            if 0xA68 <= i < 0xA70 or 0xA90 <= i < 0xA98: continue
            h = (h ^ b) * 16777619 & 0xFFFFFFFF
        return h

    def play(s, a, b, seed, level):
        s.u.mem_write(0x2000000, s.start[0]); s.u.mem_write(0x3000000, s.start[1])
        s.u.mem_write(0x203E000, struct.pack("<120H", *a, *b))
        s.u.mem_write(DUEL + 0xAB4, struct.pack("<III", s.sym["Ai_ChooseForEffect"] | 1, 0, 0))
        s.call("Duel_InitWithDecks", DUEL, 0x203E000, 0x203E078, seed); s.call("Duel_SetUp", DUEL)
        s.u.mem_write(0x30031D4, struct.pack("<i", level))
        steps, turn, n = [], -1, 0
        while s.word(DUEL + 0xA30) < 0:
            t = s.word(DUEL + 0xA24); n = n + 1 if t == turn else 1; turn = t
            act = 9 if n > 80 else s.call("Ai_PickAction", DUEL) & 0xFFFFFF
            s.call("Duel_DoAction", DUEL, act); steps.append((act, s.sum()))
        return s.word(DUEL + 0xA30), steps


def job(seed):
    global S
    if "S" not in globals():
        g = duels.Game(sys.argv[1]); S = g, Gba(g, sys.argv[2]), duels.Runner(sys.argv[1])
    g, gba, pc = S; r = random.Random(seed); a, b = (r.choice(g.decks) for _ in "ab"); level = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    n = r.randrange(1, 1 << 32)
    res, mine = pc.play(duels.pack(a["cards"], b["cards"], n, levels=(level, level), trace=1), True)
    try: win, real = gba.play(a["cards"], b["cards"], n, level)
    except UcError as e: return seed, a["name"], b["name"], "emulator: %s" % e, 0
    for i, (x, y) in enumerate(zip(real, mine)):
        if x != y: return seed, a["name"], b["name"], "action %d of %d: GBA %06x %08x, PC %06x %08x" % (i, len(real), *x, *y), len(real)
    if len(real) != len(mine) or not res or res[0] != win: return seed, a["name"], b["name"], "ends differently: %d and %d actions, %s" % (len(real), len(mine), res), len(real)
    return seed, "", "", "", len(real)


if __name__ == "__main__":
    with multiprocessing.Pool() as pool: out = pool.map(job, range(int(sys.argv[3])), 1)
    bad = [x for x in out if x[3]]
    for x in bad[:12]: print(*x[:4], sep=" | ")
    print("%d duels, %d actions, %d duels differ" % (len(out), sum(x[4] for x in out), len(bad)))
    sys.exit(bool(bad))
