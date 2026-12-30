/* ---- Decision chains, the rich kind ---- (part of brain.c. rules.py has the same lists in words)
 * A chain is a list of rules. For every decision the rules are tried from the top, and the first one that fits a possible
 * action decides. A NEVER rule takes the actions it fits away from all rules below it.
 *
 * A rule is 20 numbers: mode (0 empty, 1 do, 2 never), decision, which card, its detail, which Pokemon, its detail,
 * what to pick by if several fit, highest or lowest, then three conditions of: what to measure, how to compare, number, detail. */
enum { DO = 1, NEVER = 2 };
enum { D_TAKE = 10, D_DISCARD, D_SEND_OUT, D_HIT, D_HELP, D_OPENING };
typedef struct { u8 kind, idx, act2, tried; s16 card; signed char side, slot; short got[12]; } Cand;

int gFired[CHAIN_RULES];
static u32 names[4096];
static Duel probe;

static u32 name_of(int card)
{
    const char *s; u32 h;
    if (card < 0 || card >= 4096) return 0;
    if (names[card]) return names[card];
    for (h = 2166136261u, s = gCards[card].name; s && *s; s++) h = (h ^ (u8)*s) * 16777619u;
    return names[card] = h | 1;
}
static int count_name(const u16 *pile, int n, int card)
{
    u32 h = name_of(card); int c = 0;
    while (n--) c += name_of(pile[n]) == h;
    return c;
}
static int in_play(const Player *q, int card)
{
    u32 h = name_of(card); int i, c = 0;
    for (i = 0; i < SLOTS; i++) if (q->field[i].cardCount) c += name_of(top(&q->field[i])) == h;
    return c;
}
static int left(Duel *d, int p, int slot) { return d->player[p].field[slot].cardCount ? Duel_FullHp(d, p, slot) - d->player[p].field[slot].damage : 0; }
static int hits(Duel *d, int p, int slot)           /* the most damage it can do to the other Active now */
{
    int no, v;
    if (!d->player[p].field[slot].cardCount || !d->player[p ^ 1].field[0].cardCount) return 0;
    v = power(d, p, slot, &no);
    return v > 0 ? against(&gCards[top(&d->player[p].field[slot])], &gCards[top(&d->player[p ^ 1].field[0])], v) : 0;
}
static int dearest(const InPlay *at)
{
    int i, n = Slot_CountAttacks(at), v = 0;
    for (i = 0; i < n; i++) if (Duel_GetAttack(at, i)->costCount > v) v = Duel_GetAttack(at, i)->costCount;
    return v;
}
static int worth(int card) { return card >= 0 && gCards[card].flags & 1 ? 2 : 1; }

static int is(int card, int what, int arg)
{
    const Card *c;
    if (!what) return 1;
    if (card < 0) return 0;
    c = &gCards[card];
    switch (what) {
    case 1: return name_of(card) == name_of(arg);
    case 2: return c->kind == 1 && c->stage == SUPPORTER;
    case 3: return c->kind == 1 && c->stage == ITEM;
    case 4: return c->kind == 1 && c->stage == TOOL;
    case 5: return c->kind == 1 && c->stage == STADIUM;
    case 6: return c->kind == 2 && !c->stage;
    case 7: return c->kind == 2 && c->stage;
    case 8: return c->kind != 1 && c->type == arg;
    case 9: return !c->kind && c->flags & 1;
    case 10: return !c->kind && !(c->flags & 1);
    case 11: return !c->kind && c->stage == arg;
    case 12: return !c->kind && c->abilityCount > 0;
    case 13: return !c->kind;
    case 14: return c->kind == 2 || c->kind == 0 && 0;
    case 15: return name_of(card) != name_of(arg);
    case 16: return !c->kind && c->stage > 0;
    case 17: return c->kind == 1;
    }
    return 0;
}

static int board(Duel *d, int p, int m, int arg)
{
    const Player *me = &d->player[p], *they = &d->player[p ^ 1];
    const InPlay *act = &me->field[0], *foe = &they->field[0];
    int i, n = 0, no;
    switch (m) {
    case 1: return (d->turn + 1) / 2;
    case 2: return me->prizesLeft;
    case 3: return they->prizesLeft;
    case 4: return me->prizesLeft - they->prizesLeft;
    case 5: return me->handCount;
    case 6: return they->handCount;
    case 7: return me->deckCount;
    case 8: return me->deckCount - they->deckCount;
    case 9: for (i = 1; i < SLOTS; i++) n += me->field[i].cardCount != 0; return n;
    case 10: for (i = 1; i < SLOTS; i++) n += they->field[i].cardCount != 0; return n;
    case 11: for (i = 0; i < SLOTS; i++) if (me->field[i].cardCount) n += me->field[i].energyCount; return n;
    case 12: return left(d, p, 0);
    case 13: return act->cardCount ? act->damage : 0;
    case 14: if (!act->cardCount) return 0; power(d, p, 0, &no); return no;
    case 15: return hits(d, p, 0);
    case 16: return foe->cardCount && hits(d, p, 0) >= left(d, p ^ 1, 0);
    case 17: return act->cardCount && hits(d, p ^ 1, 0) >= left(d, p, 0);
    case 18: for (i = 1; i < SLOTS; i++) if (me->field[i].cardCount) n += power(d, p, i, &no) > 0; return n;
    case 19: return left(d, p ^ 1, 0);
    case 20: return foe->cardCount ? foe->energyCount : 0;
    case 21: return foe->cardCount ? worth(top(foe)) : 0;
    case 22: return foe->cardCount ? foe->cardCount - 1 : 0;
    case 23: return act->cardCount ? Duel_RetreatCost(d, p, 0) : 0;
    case 24: return act->conditions != 0;
    case 25: return foe->conditions != 0;
    case 26: return d->stadium == NO_CARD ? 0 : d->stadiumOwner == p ? 1 : 2;
    case 27: n = d->stadium != NO_CARD && d->stadiumOwner != p; for (i = 0; i < SLOTS; i++) if (they->field[i].cardCount) n += they->field[i].tool != NO_CARD; return n;
    case 28: for (i = 0; i < SLOTS; i++) n += me->field[i].cardCount > 1; return n;
    case 29: for (i = 0; i < SLOTS; i++) n += they->field[i].cardCount > 1; return n;
    case 30: for (i = 0; i < SLOTS; i++) if (me->field[i].cardCount) n += gCards[top(&me->field[i])].flags & 1; return n;
    case 31: for (i = 0; i < SLOTS; i++) if (they->field[i].cardCount) n += they->field[i].cardCount && gCards[top(&they->field[i])].flags & 1; return n;
    case 32: return me->playedSupporter;
    case 33: return me->attachedEnergy;
    case 34: for (i = 0; i < me->discardCount; i++) n += gCards[me->discard[i]].kind == 2; return n;
    case 35: for (i = 0; i < me->discardCount; i++) n += gCards[me->discard[i]].kind == 0; return n;
    case 36: for (i = 0; i < me->handCount; i++) n += is(me->hand[i], 2, 0); return n;
    case 37: for (i = 0; i < me->handCount; i++) n += gCards[me->hand[i]].kind == 2; return n;
    case 38: for (i = 0; i < me->handCount; i++) n += is(me->hand[i], 11, 0); return n;
    case 39: { u32 s[4]; see(me, s); for (i = 0; i < me->handCount; i++) n += is(me->hand[i], 16, 0) && fits(me->hand[i], s); return n; }
    case 40: return in_play(me, arg);
    case 41: return count_name(me->hand, me->handCount, arg);
    case 42: return count_name(me->discard, me->discardCount, arg);
    case 43: return count_name(me->deck, me->deckCount, arg);
    case 44: return in_play(they, arg);
    case 45: for (i = 0; i < SLOTS; i++) if (me->field[i].cardCount) n += gCards[top(&me->field[i])].type == arg; return n;
    case 46: return foe->cardCount && gCards[top(foe)].type == arg;
    case 47: for (i = 0; i < SLOTS; i++) if (me->field[i].cardCount) n += me->field[i].damage; return n;
    case 48: return act->cardCount ? act->energyCount : 0;
    case 49: return act->cardCount ? worth(top(act)) : 0;
    case 50: return me->handCount - they->handCount;
    case 51: for (i = 0; i < SLOTS; i++) if (they->field[i].cardCount) n += they->field[i].energyCount; return n;
    }
    return 0;
}

/* What an action really does, tried out on a copy. Coins come from other numbers than in the duel */
enum { G_HP = 0, G_PRIZES, G_LOST_PRIZES, G_HAND, G_THEIR_HAND, G_ENERGY, G_POKEMON, G_READY, G_WIN, G_OWN_HP, G_THEIR_ENERGY, G_EVOLVED };
static void total(Duel *d, int p, int *t)
{
    const Player *me = &d->player[p], *they = &d->player[p ^ 1];
    int i, no;
    for (i = 0; i < 12; i++) t[i] = 0;
    for (i = 0; i < SLOTS; i++) {
        if (me->field[i].cardCount) t[G_OWN_HP] += left(d, p, i), t[G_ENERGY] += me->field[i].energyCount, t[G_POKEMON]++, t[G_READY] += power(d, p, i, &no) > 0, t[G_EVOLVED] += me->field[i].cardCount - 1;
        if (they->field[i].cardCount) t[G_HP] -= left(d, p ^ 1, i), t[G_THEIR_ENERGY] -= they->field[i].energyCount;
    }
    t[G_PRIZES] = -me->prizesLeft, t[G_LOST_PRIZES] = -they->prizesLeft;
    t[G_HAND] = me->handCount, t[G_THEIR_HAND] = they->handCount;
}
static int outcome(Duel *d, int p, Cand *c, int which)
{
    if (c->kind > 8) return 0;
    if (!c->tried) {
        int a[12], b[12], i;
        c->tried = 1;
        total(d, p, a);
        copy(&probe, d, sizeof(Duel));
        ready_copy(&probe, d->seed[1] ^ 0x5bd1e995u);
        Duel_DoAction(&probe, c->kind | c->idx << 8 | c->act2 << 16);
        total(&probe, p, b);
        c->tried = table(&probe) == table(d) ? 2 : 1;
        for (i = 0; i < 12; i++) c->got[i] = b[i] - a[i];
        c->got[G_WIN] = probe.winner == p ? 1 : probe.winner == (p ^ 1) ? -1 : 0;
    }
    return c->got[which];
}

static int trait(Duel *d, int p, Cand *c, int m, int arg)
{
    const Player *me = &d->player[p];
    int no, i, n;
    if (m >= 110) return outcome(d, p, c, m - 110);
    if (m < 80) {
        const Card *k = c->card >= 0 ? &gCards[c->card] : 0;
        if (!k) return 0;
        switch (m) {
        case 60: return in_play(me, c->card);
        case 61: return count_name(me->hand, me->handCount, c->card);
        case 62: return k->hp;
        case 63: for (n = i = 0; i < k->attackCount; i++) if (k->attacks[i].damage > n) n = k->attacks[i].damage; return n;
        case 64: return k->kind ? 0 : k->stage;
        case 65: return k->kind ? 0 : worth(c->card);
        case 66: return k->kind == 2 && needed(me, k->type);
        case 67: { u32 s[4]; if (k->kind || !k->stage) return 0; see(me, s); return fits(c->card, s); }
        case 68: return k->attackCount ? k->attacks[0].costCount : 0;
        case 69: return count_name(me->deck, me->deckCount, c->card);
        }
        return 0;
    }
    if (m >= 100) {
        const Move *a;
        if (c->kind != 6) return 0;
        a = Duel_GetAttack(&me->field[0], c->idx);
        return m == 100 ? a->damage : m == 101 ? a->costCount : m == 102 ? a->effectCount : c->idx;
    }
    {
        int s = c->slot, side = c->side;
        InPlay *at;
        if (s < 0 || !d->player[side].field[s].cardCount) return 0;
        at = &d->player[side].field[s];
        switch (m) {
        case 80: return at->energyCount;
        case 81: power(d, side, s, &no); return no;
        case 82: return dearest(at);
        case 83: return known[number[top(at)]].damage;
        case 84: return left(d, side, s);
        case 85: return at->damage;
        case 86: return Duel_FullHp(d, side, s);
        case 87: return at->cardCount - 1;
        case 88: return worth(top(at));
        case 89: return s == 0;
        case 90: return at->tool != NO_CARD;
        case 91: return power(d, side, s, &no) > 0;
        case 92: return at->conditions != 0;
        case 93: return hits(d, p, 0) >= left(d, side, s);
        case 94:                    /* does this Energy let it use an attack that it can't use now? */
            if (c->kind != 2 || at->energyCount >= 12) return 0;
            for (n = Slot_CountAttacks(at), i = 0, no = 0; i < n; i++) no += Duel_CanPayAttack(d, side, s, Duel_GetAttack(at, i)) != 0;
            at->energy[at->energyCount++] = c->card;
            for (i = 0; i < n; i++) no -= Duel_CanPayAttack(d, side, s, Duel_GetAttack(at, i)) != 0;
            at->energyCount--;
            return no < 0;
        case 95:                    /* does one of its attacks ask for this type? */
            if (c->card < 0 || gCards[c->card].kind != 2) return 0;
            for (n = Slot_CountAttacks(at), i = 0; i < n; i++) { const Move *a = Duel_GetAttack(at, i); for (no = 0; no < a->costCount; no++) if (a->cost[no] == gCards[c->card].type) return 1; }
            return 0;
        case 96: return hits(d, side, s);
        case 97: return hits(d, side, s) >= left(d, side ^ 1, 0);
        case 98: return Duel_RetreatCost(d, side, s);
        case 99: return at->cardCount && gCards[top(at)].abilityCount > 0;
        }
    }
    return 0;
}

static int compare(int v, int op, int n) { return op == 1 ? v >= n : op == 2 ? v <= n : op == 3 ? v == n : v != n; }

/* Rules about a card that neither deck has can't ever fit. Leaving them out keeps long chains fast */
static int used_turn;
static u8 live[2][CHAIN_RULES];
static int lives[2];
void Chain_Meet(const u16 *deck)
{
    int p, r, k;
    used_turn = -1;
    for (p = 0; p < 2; p++)
        for (lives[p] = r = 0; r < CHAIN_RULES && gBrains[p][CHAIN] >= 2; r++) {
            const int *w = gBrains[p] + RICH + r * RULE_SIZE;
            if (!w[0]) break;
            if (w[2] == 1 && !count_name(deck, 120, w[3])) continue;
            if (w[4] == 1 && !count_name(deck, 120, w[5])) continue;
            for (k = 8; k < RULE_SIZE; k += 4) if (w[k] >= 40 && w[k] <= 44 && !count_name(deck, 120, w[k + 3]) && !compare(0, w[k + 1], w[k + 2])) break;
            if (k >= RULE_SIZE) live[p][lives[p]++] = r;
        }
}


/* The place of the action that the chain picks, or -1. *which is the rule */
static u8 barred[176];           /* what the NEVER rules forbade in the last chain that decided nothing */

static int run_chain(Duel *d, int p, Cand *c, int n, int decision, int *which)
{
    u8 banned[176];
    int r, i, k, q, mine = gBrain == gBrains[0] ? 0 : gBrain == gBrains[1] ? 1 : -1, all = mine < 0 ? CHAIN_RULES : lives[mine];
    for (i = 0; i < n; i++) banned[i] = 0;
    for (q = 0; q < all; q++) {
        const int *w = gBrain + RICH + (r = mine < 0 ? q : live[mine][q]) * RULE_SIZE;
        int best = -1, high = 0, fits_board = 1;
        if (!w[0]) break;
        if (decision ? w[1] != decision : w[1] >= D_TAKE) continue;
        for (k = 8; k < RULE_SIZE; k += 4) if (w[k] && w[k] < 60 && !compare(board(d, p, w[k], w[k + 3]), w[k + 1], w[k + 2])) { fits_board = 0; break; }
        if (!fits_board) continue;
        for (i = 0; i < n; i++) {
            int v, target;
            if (banned[i] || c[i].kind != w[1] || !is(c[i].card, w[2], w[3])) continue;
            target = c[i].slot >= 0 && d->player[c[i].side].field[c[i].slot].cardCount ? top(&d->player[c[i].side].field[c[i].slot]) : -1;
            if (!is(target, w[4], w[5])) continue;
            for (k = 8; k < RULE_SIZE; k += 4) if (w[k] >= 60 && !compare(trait(d, p, &c[i], w[k], w[k + 3]), w[k + 1], w[k + 2])) break;
            if (k < RULE_SIZE) continue;
            if (w[0] == NEVER) { banned[i] = 1, best = -2; continue; }
            v = w[6] ? trait(d, p, &c[i], w[6], 0) * (w[7] < 0 ? -1 : 1) : 0;
            if (best < 0 || v > high) best = i, high = v;
        }
        if (best == -2) { if (d == (Duel *)0x030040E4 && gBrain == gBrains[0]) gFired[r]++; continue; }
        if (best >= 0) { if (d == (Duel *)0x030040E4 && gBrain == gBrains[0]) gFired[r]++; *which = r + 1; return best; }
    }
    for (i = 0; i < n; i++) barred[i] = banned[i];
    return -1;
}

/* CHAIN 4: the rules don't decide. Each one adds points to the actions it fits (or takes them away: NEVER), and the planner
 * decides with them. The first number after CHAIN is how many points */
static void rich_points(Duel *d, int p, const u8 *first, int n, int *total)
{
    static Cand c[FIRSTS];
    const Player *me = &d->player[p];
    int i, q, k, mine = gBrain == gBrains[1], points = gBrain[CHAIN + 1];
    u8 had[FIRSTS];
    for (i = 0; i < n; i++) {
        Cand *x = &c[i];
        x->kind = first[i * 3], x->idx = first[i * 3 + 1], x->act2 = first[i * 3 + 2], had[i] = 0;
        x->tried = 0, x->side = p, x->slot = -1, x->card = -1;
        if (x->kind < 4) x->card = me->hand[x->idx];
        if (x->kind == 1 || x->kind == 2 || (x->kind == 3 && gCards[x->card].stage == TOOL)) x->slot = x->act2;
        if (x->kind == 4 || x->kind == 5) x->slot = x->idx, x->card = x->slot < SLOTS && me->field[x->slot].cardCount ? top(&me->field[x->slot]) : -1;
        if (x->kind == 8) x->card = d->stadium;
        if (x->slot >= SLOTS) x->slot = -1;
    }
    for (q = 0; q < lives[mine]; q++) {
        const int *w = gBrain + RICH + live[mine][q] * RULE_SIZE;
        int best = -1, high = 0;
        if (w[1] >= D_TAKE) continue;
        for (k = 8; k < RULE_SIZE; k += 4) if (w[k] && w[k] < 60 && !compare(board(d, p, w[k], w[k + 3]), w[k + 1], w[k + 2])) break;
        if (k < RULE_SIZE) continue;
        for (i = 0; i < n; i++) {
            int v, target;
            if (had[i] >> w[0] & 1 || c[i].kind != w[1] || !is(c[i].card, w[2], w[3])) continue;
            target = c[i].slot >= 0 && me->field[c[i].slot].cardCount ? top(&me->field[c[i].slot]) : -1;
            if (!is(target, w[4], w[5])) continue;
            for (k = 8; k < RULE_SIZE; k += 4) if (w[k] >= 60 && !compare(trait(d, p, &c[i], w[k], w[k + 3]), w[k + 1], w[k + 2])) break;
            if (k < RULE_SIZE) continue;
            if (w[0] == NEVER) { had[i] |= 1 << NEVER, total[i] -= points; continue; }
            v = w[6] ? trait(d, p, &c[i], w[6], 0) * (w[7] < 0 ? -1 : 1) : 0;
            if (best < 0 || v > high) best = i, high = v;
        }
        if (best >= 0) { had[best] |= 1 << DO, total[best] += points; if (gBrain == gBrains[0]) gFired[live[mine][q]]++; }
    }
}

static u8 used[8][4];
static int used_turn;

static int rich_action(Duel *d)
{
    static Cand c[161];
    u8 list[484];
    int p = d->turnPlayer, n = Duel_ListActions(d, list), i, m = 0, r = 0;
    const Player *me = &d->player[p];
    for (i = 0; i <= n; i++) {
        const u8 *a = list + i * 3;
        Cand *x = &c[m];
        if (i == n) x->kind = 9, x->idx = x->act2 = 0; else x->kind = a[0], x->idx = a[1], x->act2 = a[2];
        if (i < n && a[0] == 9) continue;
        x->tried = 0, x->side = p, x->slot = -1, x->card = -1;
        if (x->kind < 4) x->card = me->hand[x->idx];
        if (x->kind == 1 || x->kind == 2 || (x->kind == 3 && gCards[x->card].stage == TOOL)) x->slot = x->act2;
        if (x->kind == 4 || x->kind == 5 || x->kind == 7) x->slot = x->idx;
        if (x->kind == 6) x->slot = 0;
        if (x->kind == 8) x->card = d->stadium;
        if (x->kind > 3 && x->kind < 8) x->card = x->slot < SLOTS && me->field[x->slot].cardCount ? top(&me->field[x->slot]) : -1;
        if (x->slot >= SLOTS) x->slot = -1;
        /* Powers and Stadiums can be used again and again. Not when nothing comes of it, and at most 6 times a turn */
        if ((x->kind == 5 || x->kind == 8) && ((d->turn == used_turn && used[x->kind == 8 ? 0 : x->idx + 1][x->act2 & 3] >= 6) || (outcome(d, p, x, G_HP), x->tried == 2))) continue;
        m++;
    }
    i = run_chain(d, p, c, m, 0, &r);
    gRule = r;
    if (i >= 0 && (c[i].kind == 5 || c[i].kind == 8)) {
        if (used_turn != d->turn) for (used_turn = d->turn, n = 0; n < 32; n++) used[n >> 2][n & 3] = 0;
        used[c[i].kind == 8 ? 0 : c[i].idx + 1][c[i].act2 & 3]++;
    }
    if (i < 0 && gBrain[CHAIN] == 3) {              /* CHAIN 3: the planner decides whatever the rules leave open */
        for (gBarCount = i = 0; i < m; i++) if (barred[i]) gBar[gBarCount][0] = c[i].kind, gBar[gBarCount][1] = c[i].idx, gBar[gBarCount++][2] = c[i].act2;
        i = __real_Ai_PickAction(d);
        gBarCount = 0;
        return i;
    }
    return i < 0 ? 9 : c[i].kind | c[i].idx << 8 | c[i].act2 << 16;
}

/* Choices inside card effects. Returns how many, or -1 to leave it to the original game */
static int rich_choice(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    Cand c[128];
    const Player *me = &d->player[p];
    int decision, i, take, got = 0, r = 0, k, spare;
    s16 fill[130];
    if (n < 2 || n > 128) return -1;
    if (kind == 3 || kind == ASK_SWITCH) decision = D_SEND_OUT, most = fewest ? fewest : 1;
    else if (kind == ASK_THEIR_BENCH || kind == ASK_THEIR_POKEMON || kind == ASK_COUNTER) decision = D_HIT;
    else if (kind == ASK_MY_POKEMON || kind == ASK_MY_BENCH) decision = D_HELP;
    else if ((kind == ASK_DECK || kind == ASK_DISCARD) && !*(int *)(d->padA48 + 12) && !d->padA48[0x1E]) decision = D_TAKE;
    else if (kind == ASK_HAND && !*(int *)(d->padA48 + 12)) decision = D_DISCARD;
    else if (kind == 0) decision = D_OPENING;
    else return -1;
    for (i = 0; i < CHAIN_RULES && gBrain[RICH + i * RULE_SIZE]; i++) if (gBrain[RICH + i * RULE_SIZE + 1] == decision) break;
    if (i == CHAIN_RULES || !gBrain[RICH + i * RULE_SIZE]) return -1;
    for (i = 0; i < n; i++) {
        c[i].kind = decision, c[i].tried = 0, c[i].idx = c[i].act2 = 0, c[i].card = c[i].slot = -1, c[i].side = decision == D_HIT ? p ^ 1 : p;
        if (decision == D_TAKE) c[i].card = kind == ASK_DECK ? me->deck[list[i]] : me->discard[list[i]];
        else if (decision == D_DISCARD || decision == D_OPENING) c[i].card = me->hand[list[i]];
        else if (list[i] >= 0 && list[i] < SLOTS && d->player[(int)c[i].side].field[list[i]].cardCount) c[i].slot = list[i], c[i].card = top(&d->player[(int)c[i].side].field[list[i]]);
        else return -1;
    }
    take = most > fewest ? most : fewest;
    if (take > n) take = n;
    while (got < take) {
        k = run_chain(d, p, c, n, decision, &r);
        if (k < 0) break;
        out[got++] = list[k], c[k].kind = 255;
        if (d == (Duel *)0x030040E4) gRule = r;
    }
    if (!got) return -1;
    if (got < take) {               /* no rule for the rest: as the original game would */
        spare = __real_Ai_ChooseForEffect(d, p, kind, list, n, fewest, most, fill);
        for (i = 0; i < spare && got < take; i++) {
            for (k = 0; k < got; k++) if (out[k] == fill[i]) break;
            if (k == got) out[got++] = fill[i];
        }
        for (i = 0; i < n && got < fewest; i++) {
            for (k = 0; k < got; k++) if (out[k] == list[i]) break;
            if (k == got) out[got++] = list[i];
        }
    }
    return got;
}
