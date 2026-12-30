/* How an AI of the arena judges a position, and how it chooses inside card effects. See brain.h for its numbers. */
#include "duel.h"
#include "brain.h"
#include "see.h"

const int *gBrain, *gBrains[2];

extern int __real_Ai_ScorePosition(Duel *, int);
extern int __real_Ai_ChooseForEffect(Duel *, int, int, const s16 *, int, int, int, s16 *);
extern int Slot_CountAttacks(const InPlay *);
extern const Move *Duel_GetAttack(const InPlay *, int);
extern int Duel_CanPayAttack(Duel *, int, int, const Move *);
extern int Duel_FullHp(Duel *, int, int);
extern int Ai_BestDamageNextTurn(Duel *, int, int);
extern int Card_EvolvesFrom(const Card *, const char *);

/* ---- For the viewer: what the AI weighed. Costs nothing while gWatch is 0 ---- */
int gWatch, gWhyCount, gRule, gChoiceCount, gChoiceScore[128];
Why gWhys[WHYS];

/* ---- What is worth knowing about the cards of both decks, worked out once for each duel ---- */
typedef struct { u16 card, damage; u8 dear, room; u32 from[4]; } Known;     /* from: the known cards that it evolves from. room: the most Energy that it or its evolutions can use */
static Known known[121];
static u8 number[4096];
static int count;

extern int Text_Contains(const char *, const char *);
static int same_text(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

void Brain_Meet(const u16 *deck)
{
    int i, k, n;
    for (i = 1; i <= count; i++) number[known[i].card] = 0;
    for (count = i = 0; i < 120; i++) {
        const Card *c = &gCards[deck[i]];
        Known *n;
        if (number[deck[i]]) continue;
        number[deck[i]] = ++count;
        n = &known[count];
        n->card = deck[i], n->damage = n->dear = 0;
        if (c->kind) continue;
        for (k = 0; k < c->attackCount; k++) {
            if (c->attacks[k].damage > n->damage) n->damage = c->attacks[k].damage;
            if (c->attacks[k].costCount > n->dear) n->dear = c->attacks[k].costCount;
        }
    }
    for (i = 1; i <= count; i++) {
        const Card *c = &gCards[known[i].card];
        for (k = 0; k < 4; k++) known[i].from[k] = 0;
        if (c->kind || !c->stage || !c->evolvesFrom) continue;
        for (k = 1; k <= count; k++)
            if ((!gCards[known[k].card].kind || gCards[known[k].card].kind == 1) && Card_EvolvesFrom(c, gCards[known[k].card].name))      /* fossils are Trainers */ known[i].from[k >> 5] |= 1u << (k & 31);
    }
    for (i = 1; i <= count; i++) {          /* the babies: "you may put Electabuzz from your hand onto Elekid" */
        const Card *b = &gCards[known[i].card];
        if (b->kind || !b->abilityCount || !same_text(b->abilities[0].name, "Baby Evolution")) continue;
        for (k = 1; k <= count; k++) if (!gCards[known[k].card].kind && k != i && Text_Contains(b->abilities[0].text, gCards[known[k].card].name) && !same_text(gCards[known[k].card].name, b->name)) known[k].from[i >> 5] |= 1u << (i & 31);
    }
    for (i = 1; i <= count; i++) known[i].room = known[i].dear;
    for (n = 0; n < 2; n++)             /* two steps: Basic, Stage 1, Stage 2 */
        for (i = 1; i <= count; i++)
            for (k = 1; k <= count; k++)
                if (known[i].from[k >> 5] >> (k & 31) & 1 && known[i].room > known[k].room) known[k].room = known[i].room;
}

static int top(const InPlay *at) { return at->cards[at->cardCount - 1]; }

static int fits(int card, const u32 *in_play)
{
    const u32 *f = known[number[card]].from;
    return ((f[0] & in_play[0]) | (f[1] & in_play[1]) | (f[2] & in_play[2]) | (f[3] & in_play[3])) != 0;
}

static void see(const Player *me, u32 *in_play)
{
    int i, n;
    in_play[0] = in_play[1] = in_play[2] = in_play[3] = 0;
    for (i = 0; i < SLOTS; i++)
        if (me->field[i].cardCount) n = number[top(&me->field[i])], in_play[n >> 5] |= 1u << (n & 31);
}

static int against(const Card *a, const Card *b, int damage)        /* with Weakness and Resistance */
{
    if (!damage) return 0;
    if (b->weakness == a->type) damage *= b->weaknessTimes;
    if (b->resistance == a->type) damage -= b->resistanceAmount;
    return damage < 0 ? 0 : damage;
}

/* The most damage it can do now, or -1 if it can't attack. *missing is the Energy it lacks for its dearest attack */
static int power(Duel *d, int p, int slot, int *missing)
{
    const InPlay *me = &d->player[p].field[slot];
    int n = Slot_CountAttacks(me), i, best = -1, dear = 0;
    for (i = 0; i < n; i++) {
        const Move *m = Duel_GetAttack(me, i);
        if (m->costCount > dear) dear = m->costCount;
        if (m->damage > best && Duel_CanPayAttack(d, p, slot, m)) best = m->damage;
        else if (best < 0 && Duel_CanPayAttack(d, p, slot, m)) best = 0;
    }
    *missing = me->energyCount >= dear ? 0 : dear - me->energyCount;
    return best;
}

static int least(int a, int b) { return a < b ? a : b; }

static void side(Duel *d, int p, int mine, short *f)
{
    const Player *me = &d->player[p], *they = &d->player[p ^ 1];
    const Card *rival = they->field[0].cardCount ? &gCards[top(&they->field[0])] : 0;
    int i, slot, bench = 0, nearest = 4, missing, hit, left, start = me->prizesAtStart ? me->prizesAtStart : 6;

    for (i = 0; i < (mine ? MY_FACTS : PUBLIC_FACTS); i++) f[i] = 0;
    f[PRIZES] = start - me->prizesLeft;
    f[LAST_PRIZE] = me->prizesLeft <= 1 ? 2 : me->prizesLeft == 2;
    for (slot = 0; slot < SLOTS; slot++) {
        const InPlay *at = &me->field[slot];
        const Card *c;
        int ex, dear, room;
        if (!at->cardCount) continue;
        c = &gCards[top(at)], ex = c->flags & 1;
        left = Duel_FullHp(d, p, slot) - at->damage;
        if (left < 0) left = 0;
        hit = power(d, p, slot, &missing);
        dear = known[number[top(at)]].dear, room = known[number[top(at)]].room;
        f[EVOLUTIONS] += at->cardCount - 1;
        f[EX_IN_PLAY] += ex;
        if (ex && at->damage) f[EX_HURT] += at->damage / 10;
        f[TOOLS] += at->tool != NO_CARD;
        f[POWERS] += c->abilityCount != 0;
        f[SPARE_ENERGY] += at->energyCount > room ? at->energyCount - room : 0;
        f[NEARLY_OUT] += left <= 30;
        if (slot == ACTIVE) {
            f[ACTIVE_HP] = left / 10;
            f[ACTIVE_ENERGY] = least(at->energyCount, dear);
            f[ACTIVE_READY] = hit < 0 ? 0 : missing ? 1 : 2;
            f[CAN_RETREAT] = at->energyCount >= c->retreat;
            f[WEAK_TO_RIVAL] = rival && c->weakness == rival->type;
            f[ASLEEP_PARALYZED] = (at->conditions & (ASLEEP | PARALYZED)) != 0;
            f[HURT_CONDITION] = (at->conditions & POISONED) + !!(at->conditions & BURNED);
            f[CONFUSED_FACT] = (at->conditions & CONFUSED) != 0;
            if (rival) {
                int hp = Duel_FullHp(d, p ^ 1, ACTIVE) - they->field[0].damage, next = Ai_BestDamageNextTurn(d, p, 1);
                if (hp < 10) hp = 10;
                f[ACTIVE_DAMAGE] = least(next, hp) / 10;
                f[THREATENS_KO] = next >= hp;
                f[KO_PRIZES] = next >= hp ? 1 + (rival->flags & 1) : 0;
                f[HITS_TO_KO] = next <= 0 ? 5 : least(5, (hp + next - 1) / next);
            }
        } else {
            bench++;
            f[BENCH_HP] += left / 10;
            f[BENCH_ENERGY] += least(at->energyCount, dear);
            if (hit >= 0) {
                f[BENCH_READY]++;
                if (rival) hit = against(c, rival, hit);
                if (hit / 10 > f[BENCH_DAMAGE]) f[BENCH_DAMAGE] = hit / 10;
            }
            if (dear && missing < nearest) nearest = missing;
        }
    }
    f[BENCH] = bench;
    f[EMPTY_BENCH] = !bench;
    f[ENERGY_MISSING] = nearest;
    f[HAND] = least(me->handCount, 10);
    f[LOW_DECK] = me->deckCount < 10 ? 10 - me->deckCount : 0;
    f[DECK_LEFT] = me->deckCount / 4;
    /* a long duel is lost by whoever runs out of cards first */
    f[DECK_RACE] = d->turn > 14 && me->deckCount < they->deckCount ? least(they->deckCount - me->deckCount, 12) : 0;
    f[OWN_STADIUM] = d->stadium != NO_CARD && d->stadiumOwner == p;
    if (mine) {
        u32 in_play[4];
        see(me, in_play);
        for (i = 0; i < me->handCount; i++) {
            const Card *c = &gCards[me->hand[i]];
            if (c->kind == 0) f[c->stage ? FITS_HELD : BASICS_HELD] += c->stage ? fits(me->hand[i], in_play) : 1;
            else if (c->kind == 2) f[ENERGY_HELD]++;
            else f[c->stage == SUPPORTER ? SUPPORTERS_HELD : ITEMS_HELD]++;
        }
        /* it knows its own deck list, but not which of the cards it can't see are Prize cards */
        for (i = 0; i < me->deckCount + me->prizesLeft; i++) {
            int card = i < me->deckCount ? me->deck[i] : me->prizes[i - me->deckCount];
            const Card *c;
            if (card == NO_CARD) continue;
            c = &gCards[card];
            if (c->kind == 2) f[ENERGY_LEFT]++;
            else if (!c->kind) {
                f[ATTACKERS_LEFT] += known[number[card]].damage >= 50;
                if (c->stage) f[FITS_LEFT] += fits(card, in_play);
            }
        }
        f[ENERGY_LEFT] = least(f[ENERGY_LEFT], 10);
    }
}

void Brain_Facts(Duel *d, int p, short *f);
int Brain_Phase(Duel *d);
static void copy(void *to, const void *from, int bytes);
#include "see.c"

void Brain_Facts(Duel *d, int p, short *f)
{
    side(d, p, 1, f);
    side(d, p ^ 1, 0, f + MY_FACTS);
}

int Brain_Phase(Duel *d)
{
    int a = d->player[0].prizesLeft, b = d->player[1].prizesLeft, gone = 12 - a - b;
    gone = gone < 0 ? 0 : gone;
    return gone >= 8 ? 128 : gone * 16;
}

/* An extra taste for setting up. CHANCE: points for each Pokemon on the Bench, up to 3, + 1000 for each 100 points for an evolution in play
 * or half of it for a Pokemon that waits for an evolution it still has */
static int set_up(Duel *d, int p)
{
    const Player *me = &d->player[p];
    int i, k, bench = 0, grown = 0, waits = 0, each = gBrain[CHANCE] / 1000 * 100;
    if (!gBrain[CHANCE]) return 0;
    for (i = 0; i < SLOTS; i++) {
        const InPlay *at = &me->field[i];
        int n, more = 0;
        if (!at->cardCount) continue;
        bench += i > 0, grown += at->cardCount - 1;
        if (!each) continue;
        n = number[top(at)];
        for (k = 0; k < me->handCount + me->deckCount && !more; k++) {
            int c = k < me->handCount ? me->hand[k] : me->deck[k - me->handCount];
            more = known[number[c]].from[n >> 5] >> (n & 31) & 1;
        }
        waits += more;
    }
    return gBrain[CHANCE] % 1000 * least(bench, 3) + each * least(grown, 5) + each / 2 * least(waits, 3);
}

/* ---- Deck plans: what the network misses about a deck ----
 * In the brain from RICH on, for each deck that has one: minus the deck's mark, how many rows, and the rows.
 * A row: a card, then points for the first copy in play, each further copy (2 at most), each Energy on it (4), it being Active,
 * each copy in the hand (2), each copy in the discard pile (4). For a Stadium the first number is for being in play. */
enum { ROW = 7, ROWS = 48, CRYSTAL = 1413, SMOOTH_OVER = 744, CRUSH_DRAW = 1068 };          /* CRYSTAL: the number of ex14-?? Cessation Crystal in this card list */
static const int *plans_for[2][2];           /* [whose brain][whose deck] */
static short plan_rows[2][2];
static u8 plan_row[2][2048];            /* [whose deck][card]: its row + 1. Both brains list a deck's cards in the same order */

void Plan_Meet(const u16 *deck)
{
    int b, p, i, mark;
    for (p = 0; p < 2; p++) {
        for (mark = i = 0; i < 60; i++) mark = (mark + deck[p * 60 + i] * (deck[p * 60 + i] + 7)) & 0x3FFFFFFF;
        for (i = 0; i < 2048; i++) plan_row[p][i] = 0;
        for (b = 0; b < 2; b++) {
            const int *w = gBrains[b] + RICH, *end = gBrains[b] + BRAIN_SIZE;
            plans_for[b][p] = 0;
            if (gBrains[b][USE_JUDGE] >= 0) continue;
            for (; w + 2 < end && w[0] < 0; w += 2 + w[1] * ROW) if (w[0] == -mark) {
                plans_for[b][p] = w + 2, plan_rows[b][p] = w[1];
                for (i = 0; i < w[1]; i++) plan_row[p][w[2 + i * ROW] & 2047] = i + 1;
                break;
            }
        }
    }
}

/* Cessation Crystal turns off every Poke-Power while its Pokemon is Active. The first number after CHAIN: points for having it there, for each
 * Pokemon with a Power that the rival has more in play (3 at most), and a third of that when nobody has more */
static int has_power(const InPlay *at)
{
    int k;
    const Card *c;
    if (!at->cardCount) return 0;
    for (c = &gCards[top(at)], k = 0; k < c->abilityCount; k++) if (c->abilities[k].trigger != 1) return 1;
    return 0;
}

static int crystal(const Duel *d, int p)
{
    int each = gBrain[CHAIN + 1], i, more = 0;
    if (!each || gBrain[CHAIN] || !d->player[p].field[0].cardCount || d->player[p].field[0].tool != CRYSTAL) return 0;
    for (i = 0; i < SLOTS; i++) more += has_power(&d->player[p ^ 1].field[i]) - has_power(&d->player[p].field[i]);
    return more > 0 ? each * least(more, 3) : more ? 0 : each / 3;
}

/* The race of the two decks: whoever has to draw from an empty deck loses. The fifth number after CHAIN: points for each card more than the rival has.
 * It counts more as the smaller deck gets smaller, and double when our own deck would run out first within a few turns */
static int cards_left(const Duel *d, int p, int each)
{
    int mine = d->player[p].deckCount, theirs = d->player[p ^ 1].deckCount, low = least(mine, theirs), more, v;
    if (!each || gBrain[CHAIN] || low > 40) return 0;
    if (d->turnPlayer == p) theirs--; else mine--;          /* who draws next */
    more = mine - theirs;
    if (more > 15) more = 15;
    if (more < -15) more = -15;
    v = each * more * (45 - low) / 30;
    if (mine < 8 && more < 0) v -= each * (8 - mine) * 2;
    if (theirs < 8 && more >= 0) v += each * (8 - theirs) * 2;
    return v;
}

/* Less than 0: the points for a rival that can't do damage in its turn: the Active Pokemon has no paid attack, sleeps or is paralyzed. Double if nothing
 * on the Bench could take over, or the Active can't get away */
static int hold(Duel *d, int p, int each)
{
    const Player *they = &d->player[p ^ 1];
    const InPlay *at = &they->field[0];
    int i, no, ready = 0;
    if (!at->cardCount) return 0;
    if (!(at->conditions & 12) && power(d, p ^ 1, 0, &no) > 0) return 0;
    for (i = 1; i < SLOTS; i++) if (they->field[i].cardCount && power(d, p ^ 1, i, &no) > 0) ready++;
    return !ready || (at->conditions & 12) || at->energyCount < gCards[top(at)].retreat ? 2 * each : each;
}

static int race(Duel *d, int p)
{
    int each = gBrain[CHAIN + 5];
    if (each < 0 && !gBrain[CHAIN]) return hold(d, p, -each);
    return cards_left(d, p, each);
}
/* "As long as Wobbuffet is an Evolved Pokemon": put down as a Basic Pokemon it is half a card. The fourth number after CHAIN: points that this costs
 * for each one, as long as a Pokemon it could be put on (Wynaut) is still in the hand, in the deck or in play */
static int unripe(const Duel *d, int p)
{
    const Player *me = &d->player[p];
    int each = gBrain[CHAIN + 4], i, k, n, v = 0;
    if (!each || gBrain[CHAIN]) return 0;
    for (i = 0; i < SLOTS; i++) {
        const InPlay *at = &me->field[i];
        const Card *c;
        int hope = 0;
        if (at->cardCount != 1 || !(n = number[top(at)])) continue;
        c = &gCards[top(at)];
        if (c->kind || c->stage || !c->abilityCount || !Text_Contains(c->abilities[0].text, "is an Evolved")) continue;
        for (k = 0; k < me->handCount + me->deckCount + SLOTS && !hope; k++) {
            int card = k < SLOTS ? me->field[k].cardCount == 1 ? top(&me->field[k]) : -1 : k < SLOTS + me->handCount ? me->hand[k - SLOTS] : me->deck[k - SLOTS - me->handCount];
            int m = card < 0 ? 0 : number[card];
            hope = m && known[n].from[m >> 5] >> (m & 31) & 1;
        }
        v -= hope * each;
    }
    return v;
}

static int plan_points(const Duel *d, int p)
{
    int b = gBrain == gBrains[1], i, a = 0, r;
    const int *w = plans_for[b][p];
    const Player *me = &d->player[p];
    u8 seen[ROWS] = {0}, held[ROWS] = {0}, gone[ROWS] = {0};
    if (!w) return 0;
    for (i = 0; i < SLOTS; i++) {
        const InPlay *at = &me->field[i];
        const int *q;
        if (!at->cardCount || !(r = plan_row[p][top(at) & 2047])) continue;
        q = w + (r - 1) * ROW;
        a += seen[r - 1] ? seen[r - 1] < 3 ? q[2] : 0 : q[1];
        seen[r - 1]++;
        a += q[3] * least(at->energyCount, 4);
        if (!i) a += q[4];
    }
    for (i = 0; i < me->handCount; i++) if ((r = plan_row[p][me->hand[i] & 2047]) && held[r - 1]++ < 2) a += w[(r - 1) * ROW + 5];
    for (i = 0; i < me->discardCount; i++) if ((r = plan_row[p][me->discard[i] & 2047]) && gone[r - 1]++ < 4) a += w[(r - 1) * ROW + 6];
    if (d->stadium != 0xFFFF && (r = plan_row[p][d->stadium & 2047])) a += w[(r - 1) * ROW + 1];
    return a;
}

int __wrap_Ai_ScorePosition(Duel *d, int p)
{
    short f[FACTS];
    const int *w, *next;
    int phase, i, a = 0, b = 0;

    if (d->winner >= 0 || !gBrain[USE_JUDGE]) return __real_Ai_ScorePosition(d, p);
    if (gBrain[USE_JUDGE] < 0) {
        static See s;
        Net_See(d, p, &s);
        return Net_Value(-1 - gBrain[USE_JUDGE], &s) + set_up(d, p) + plan_points(d, p) + crystal(d, p) + race(d, p) + unripe(d, p);
    }
    Brain_Facts(d, p, f);
    phase = Brain_Phase(d);
    w = gBrain + JUDGE;
    if (phase >= 64) w += FACTS, phase -= 64;
    next = phase ? w + FACTS : w;
    for (i = 0; i < FACTS; i++) a += w[i] * f[i], b += next[i] * f[i];
    a = (a * (64 - phase) + b * phase) / 64;
    if (gBrain[USE_JUDGE] > 1) a += __real_Ai_ScorePosition(d, p) * (gBrain[USE_JUDGE] - 1) / 100;
    return a;
}

/* ---- Choices inside card effects ---- */
static int needed(const Player *me, int type)       /* does one of its Pokemon still need this Energy? */
{
    int slot, i, k;
    for (slot = 0; slot < SLOTS; slot++) {
        const InPlay *at = &me->field[slot];
        const Card *c;
        if (!at->cardCount) continue;
        c = &gCards[top(at)];
        for (i = 0; i < c->attackCount; i++) {
            if (at->energyCount >= c->attacks[i].costCount) continue;
            for (k = 0; k < c->attacks[i].costCount; k++)
                if (c->attacks[i].cost[k] == type || type == COLORLESS) return 1;
        }
    }
    return 0;
}

static int wants(Duel *d, int p, int card)
{
    const Player *me = &d->player[p];
    const Card *c = &gCards[card];
    const int *w = gBrain + CHOICE;
    int i, v, bench = 0, held = 0;

    for (i = 0; i < me->handCount; i++) held += me->hand[i] == card;
    v = w[GET_AGAIN] * least(held, 3);
    if (c->kind == 0) {
        v += w[GET_DAMAGE] * (known[number[card]].damage / 10) + w[GET_EX] * (c->flags & 1);
        if (!c->stage) {
            for (i = 1; i < SLOTS; i++) bench += me->field[i].cardCount != 0;
            return v + w[bench < 2 ? GET_BASIC_NEEDED : GET_BASIC];
        } else {
            u32 in_play[4];
            see(me, in_play);
            return v + w[fits(card, in_play) ? GET_FITS : GET_NO_FIT];
        }
    }
    if (c->kind == 2) return w[needed(me, c->type) ? GET_ENERGY_NEEDED : GET_ENERGY];
    return v + w[c->stage == SUPPORTER ? GET_SUPPORTER : c->stage == TOOL ? GET_TOOL : c->stage == STADIUM ? GET_STADIUM : GET_ITEM];
}

static int promote(Duel *d, int p, int slot)
{
    const InPlay *at = &d->player[p].field[slot], *foe = &d->player[p ^ 1].field[0];
    const int *w = gBrain + CHOICE;
    const Card *c = &gCards[top(at)];
    int missing, hit = power(d, p, slot, &missing), left = Duel_FullHp(d, p, slot) - at->damage, v;

    v = w[UP_HP] * (left / 10) + w[UP_ENERGY] * at->energyCount + w[UP_EX] * (c->flags & 1) + w[UP_RETREAT] * c->retreat;
    if (hit >= 0) v += w[UP_READY];
    if (foe->cardCount) {
        const Card *f = &gCards[top(foe)];
        int back, no;
        hit = hit > 0 ? against(c, f, hit) : 0;
        v += w[UP_DAMAGE] * (hit / 10);
        if (hit >= Duel_FullHp(d, p ^ 1, 0) - foe->damage) v += w[UP_KO];
        back = power(d, p ^ 1, 0, &no);
        if (back <= 0 || against(f, c, back) < left) v += w[UP_SURVIVES];
    }
    return v;
}

static int target(Duel *d, int p, int slot)
{
    const InPlay *at = &d->player[p].field[slot];
    const int *w = gBrain + CHOICE;
    int missing;
    return w[AT_HP_LEFT] * ((Duel_FullHp(d, p, slot) - at->damage) / 10) + w[AT_DAMAGED] * (at->damage / 10) + w[AT_ENERGY] * at->energyCount
         + w[AT_EX] * (gCards[top(at)].flags & 1) + w[AT_STAGE] * (at->cardCount - 1) + w[AT_ACTIVE] * !slot
         + w[AT_READY] * (power(d, p, slot, &missing) >= 0);
}

int __wrap_Ai_ChooseForEffect(Duel *, int, int, const s16 *, int, int, int, s16 *);

static int rich_choice(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out);
extern int Duel_RetreatCost(Duel *, int, int);

static int choose(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    int other = *(int *)(d->padA48 + 12), unwanted = d->padA48[0x1E], got = 0, i, take;
    const Player *me = &d->player[p];
    u8 used[128];

    if (gBrain[CHAIN] >= 2) { got = rich_choice(d, p, kind, list, n, fewest, most, out); if (got >= 0) return got; got = 0; if (gBrain[CHAIN] == 2) goto original; }
    if (!gBrain[USE_CHOICES] || n > 128 || n < 2) goto original;
    if (kind == 3 || kind == ASK_SWITCH) most = fewest ? fewest : 1;
    else if (kind == ASK_THEIR_BENCH || kind == ASK_THEIR_POKEMON || kind == ASK_COUNTER) other = 0;
    else if (kind == ASK_DECK || kind == ASK_DISCARD || kind == ASK_HAND) { if (other) goto original; }
    else goto original;
    take = most > fewest ? most : fewest;
    if (take > n) take = n;
    for (i = 0; i < n; i++) {
        used[i] = 0;
        if (kind <= ASK_SWITCH ? !me->field[list[i]].cardCount : kind <= ASK_THEIR_POKEMON || kind == ASK_COUNTER ? !d->player[p ^ 1].field[list[i]].cardCount : 0) goto original;
    }
    while (got < take) {
        int best = -1, high = 0;
        for (i = 0; i < n; i++) {
            int v;
            if (used[i]) continue;
            if (kind <= ASK_SWITCH) v = promote(d, p, list[i]);
            else if (kind == ASK_DECK) v = wants(d, p, me->deck[list[i]]);
            else if (kind == ASK_DISCARD) v = wants(d, p, me->discard[list[i]]);
            else if (kind == ASK_HAND) v = gBrain[CHOICE + DROP_ENERGY] * (gCards[me->hand[list[i]]].kind == 2) - wants(d, p, me->hand[list[i]]);
            else v = target(d, p ^ 1, list[i]);
            if (unwanted && (kind == ASK_DECK || kind == ASK_DISCARD)) v = -v;
            if (gWatch && !got && d == (Duel *)0x030040E4) gChoiceCount = n, gChoiceScore[i] = v;
            if (best < 0 || v > high) best = i, high = v;
        }
        used[best] = 1;
        out[got++] = list[best];
    }
    return got;
original:
    return __real_Ai_ChooseForEffect(d, p, kind, list, n, fewest, most, out);
}

static int net_choose(Duel *, int, int, const s16 *, int, int, int, s16 *);
int __wrap_Ai_ChooseForEffect(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    const int *mine = gBrain;
    int r;
    if (d == (Duel *)0x030040E4) gBrain = gBrains[p];       /* the real duel: whoever chooses uses its own numbers */
    r = (gBrain[USE_JUDGE] < 0 ? net_choose : choose)(d, p, kind, list, n, fewest, most, out);
    gBrain = mine;
    return r;
}

/* ---- Planning a turn ----
 * Keeps the few most promising ways to begin the turn and goes on from each of them. Two orders of the same actions
 * lead to the same table, which is tried only once. The original search follows one line and tries such orders again and again. */
extern int Duel_ListActions(Duel *, void *);
extern void Duel_DoAction(Duel *, int);
extern int Ai_BestTurnEnd(Duel *, int p, int seed, void *action);
extern void Ai_ShuffleHidden(int seed);
extern void Ai_LimitCoinFlips(Duel *, int, int, int, int);
extern int __real_Ai_PickSmartAction(Duel *);

#define HIDDEN ((Duel *)0x020277F0)          /* where Ai_ShuffleHidden works */
#define LUCK (*(u32 *)0x030031B4)
enum { WIDEST = 12, SEEN = 1024, FIRSTS = 80 };
typedef struct { int score, first, steps; Step step[STEPS]; } Plan;
static Duel plans[2][WIDEST], trial;
static Plan about[2][WIDEST];
static u32 seen[SEEN];
static Duel ends[FIRSTS + 1];            /* the best table that each first action led to, before the attack */
static u8 last[FIRSTS + 1][4];
extern int Ai_PickEasyAction(Duel *);

static void copy(void *to, const void *from, int bytes)
{
    u32 *a = to; const u32 *b = from;
    for (bytes /= 4; bytes--;) *a++ = *b++;
}
static u32 mix(u32 x) { x *= 0x9E3779B1u; return x ^ x >> 15; }

static u32 table(const Duel *d)             /* the same for the same cards in another order */
{
    u32 h = mix(d->stadium + 7), all;
    int p, i, k;
    for (p = 0; p < 2; p++) {
        const Player *q = &d->player[p];
        all = q->deckCount * 1000003u + q->prizesLeft * 7919u + q->playedSupporter + q->attachedEnergy * 3 + q->retreated * 17;
        for (i = 0; i < q->handCount; i++) all += mix(q->hand[i] + 1);
        for (i = 0; i < q->discardCount; i++) all += mix(q->discard[i] + 50000);
        for (i = 0; i < SLOTS; i++) {
            const u16 *w = (const u16 *)&q->field[i];
            u32 s = i ? 5 : 11;
            if (!q->field[i].cardCount) continue;
            for (k = 0; k < sizeof(InPlay) / 2; k++) s = (s ^ w[k]) * 16777619u, s ^= s >> 13;
            all += mix(s);
        }
        h = mix(h + all);
    }
    return h ? h : 1;
}

static void ready_copy(Duel *d, u32 seed)
{
    d->choose = (void *)__wrap_Ai_ChooseForEffect;
    d->show = (void *)Ai_LimitCoinFlips;
    d->padABC = 0;
    d->seed[0] = seed ? seed : 1, d->seed[1] = seed * 0x9E3779B1u | 1, d->seed[2] = seed * 0x85EBCA6Bu | 1;
}

static Step step_of(const Duel *d, const u8 *act)
{
    const Player *me = &d->player[d->turnPlayer];
    Step s = {act[0], act[1], act[2], 0, NO_CARD, NO_CARD};
    if (act[0] < 4) s.card = me->hand[act[1]];
    else if (act[0] == 4 || act[0] == 5) s.card = me->field[act[1]].cardCount ? top(&me->field[act[1]]) : NO_CARD;
    else if (act[0] == 6) s.card = me->field[0].cardCount ? top(&me->field[0]) : NO_CARD;
    if ((act[0] == 1 || act[0] == 2 || (act[0] == 3 && gCards[s.card].stage == TOOL)) && act[2] < SLOTS && me->field[act[2]].cardCount) s.on = top(&me->field[act[2]]);
    return s;
}

static void weigh(const Duel *d, int p, Why *y)     /* adds what each fact is worth in this position */
{
    short f[FACTS];
    int phase, i;
    const int *w = gBrain + JUDGE, *next;
    if (d->winner >= 0) { y->ends = d->winner == p ? 1 : d->winner == 2 ? 3 : 2; return; }
    if (!gBrain[USE_JUDGE]) return;
    Brain_Facts((Duel *)d, p, f);
    phase = Brain_Phase((Duel *)d);
    if (phase >= 64) w += FACTS, phase -= 64;
    next = phase ? w + FACTS : w;
    for (i = 0; i < FACTS; i++) y->worth[i] += (w[i] * f[i] * (64 - phase) + next[i] * f[i] * phase) / 64;
    if (gBrain[USE_JUDGE] > 1) y->worth[FACTS] += __real_Ai_ScorePosition((Duel *)d, p) * (gBrain[USE_JUDGE] - 1) / 100;
}

/* After a guess at the hidden cards: how the best line of every first action ends, with its attack */
static void explain(int p, u32 seed, const int *best, int firsts)
{
    int i;
    for (i = 0; i <= firsts; i++) {
        Why *y = &gWhys[i];
        if (best[i] < -2000000) continue;
        copy(&trial, &ends[i], sizeof(Duel));
        ready_copy(&trial, seed);
        if (last[i][0] != 255) {
            if (y->steps < STEPS) y->step[y->steps++] = step_of(&trial, last[i]);
            Duel_DoAction(&trial, last[i][0] | last[i][1] << 8 | last[i][2] << 16);
        }
        weigh(&trial, p, y);
        y->guesses++;
    }
}

static int same(const Player *me, const u8 *a, const u8 *b)
{
    return a[0] == b[0] && a[2] == b[2] && (a[0] < 4 ? me->hand[a[1]] == me->hand[b[1]] : a[1] == b[1]);
}

static Duel other;

static void shuffle(Player *me, u32 seed)
{
    int n = me->deckCount, k;
    while (n > 1) {
        u16 c;
        seed = seed * 1103515245u + 12345, k = (seed >> 12) % n--;
        c = me->deck[n], me->deck[n] = me->deck[k], me->deck[k] = c;
    }
}

#include "think.c"

static void quick_turn(Duel *d)
{
    int p = d->turnPlayer, n = 0;
    while (d->winner < 0 && d->turnPlayer == p) Duel_DoAction(d, ++n > 30 ? 9 : Ai_PickEasyAction(d) & 0xFFFFFF);
}

/* Plays the best few lines on, and mixes how that ends into their value */
static void play_on(int p, u32 seed, int *best, int firsts)
{
    int done[FIRSTS + 1], i, k, n, first = 1, high = 0;
    for (i = 0; i <= firsts; i++) done[i] = 0;
    for (n = 0; n < gBrain[FINALISTS]; n++) {
        int at = -1, sum = 0;
        for (i = 0; i <= firsts; i++) if (!done[i] && best[i] > -1000000 && (at < 0 || best[i] > best[at])) at = i;
        if (at < 0 || best[at] > 900000) break;
        done[at] = 1;
        for (k = 0; k < gBrain[PLAYOUTS]; k++) {
            int v;
            copy(&trial, &ends[at], sizeof(Duel));
            ready_copy(&trial, seed + 77 * k + 1);
            if (last[at][0] != 255) Duel_DoAction(&trial, last[at][0] | last[at][1] << 8 | last[at][2] << 16);
            quick_turn(&trial);
            quick_turn(&trial);
            v = trial.winner >= 0 ? (trial.winner == p ? 6000 : -6000) : __wrap_Ai_ScorePosition(&trial, p);
            sum += v > 6000 ? 6000 : v < -6000 ? -6000 : v;
        }
        best[at] = (best[at] * (100 - gBrain[TRUST]) + sum / gBrain[PLAYOUTS] * gBrain[TRUST]) / 100;
        if (first || best[at] > high) high = best[at];
        first = 0;
    }
    for (i = 0; i <= firsts; i++) if (!done[i] && best[i] < 900000 && best[i] >= high) best[i] = high - 1;    /* only finalists can win */
}

/* One guess at the hidden cards. Adds the value of every first action to total. */
static void plan(const Duel *now, int p, u32 seed, const u8 *first, int firsts, int *total)
{
    int width = gBrain[WIDTH] > WIDEST ? WIDEST : gBrain[WIDTH], left = gBrain[BUDGET], depth, n = 1, i, k, a, from = 0;
    u8 list[484];

    copy(HIDDEN, now, sizeof(Duel));
    ready_copy(HIDDEN, 1);
    Ai_ShuffleHidden(seed * 0x85EBCA77u + 1);
    copy(&plans[0][0], HIDDEN, sizeof(Duel));
    for (i = 0; i < SEEN; i++) seen[i] = 0;
    about[0][0].first = -1, about[0][0].steps = 0;
    if (gWatch) for (i = 0; i <= firsts; i++) gWhys[i].steps = 0;
    int best[FIRSTS + 1];
    for (i = 0; i <= firsts; i++) best[i] = -3000000;
    best[firsts] = turn_end(&plans[0][0], p, seed, last[firsts]);
    copy(&ends[firsts], &plans[0][0], sizeof(Duel));         /* stop here: attack or end the turn */
    for (depth = 0; depth < gBrain[DEPTH] && n && left > 0; depth++, from ^= 1) {
        int next = 0;
        for (i = 0; i < n && left > 0; i++) {
            Duel *d = &plans[from][i];
            int count = Duel_ListActions(d, list);
            for (a = 0; a < count && left > 0; a++) {
                const u8 *act = list + a * 3;
                int one, value, go = 0;
                u8 end[4] = {9};
                u32 h;
                if (act[0] == 6 || act[0] == 7 || act[0] == 9) continue;
                for (k = 0; k < a; k++) if (same(&d->player[p], act, list + k * 3)) break;
                if (k < a) continue;
                if (depth) one = about[from][i].first;
                else {
                    for (one = 0; one < firsts; one++) if (act[0] == first[one * 3] && act[1] == first[one * 3 + 1] && act[2] == first[one * 3 + 2]) break;
                    if (one == firsts) continue;
                }
                copy(&trial, d, sizeof(Duel));
                ready_copy(&trial, seed);
                Duel_DoAction(&trial, act[0] | act[1] << 8 | act[2] << 16);
                if (trial.winner >= 0 || trial.turnPlayer != p) value = __wrap_Ai_ScorePosition(&trial, p);
                else {
                    h = table(&trial);
                    for (k = h % SEEN; seen[k] && seen[k] != h; k = (k + 1) % SEEN);
                    if (seen[k] && depth) continue;
                    if (left < SEEN - 100) seen[k] = h;
                    value = turn_end(&trial, p, seed, end), go = 1;
                    if (gBrain[CHANCE] && (act[0] == 3 || act[0] == 5 || act[0] == 8)) {
                        int t, sum = value, n = 1, luck = 0;
                        for (t = 1; t < gBrain[CHANCE]; t++) {
                            copy(&other, d, sizeof(Duel));
                            shuffle(&other.player[p], seed * 31 + t * 101);
                            ready_copy(&other, seed + t * 977);
                            Duel_DoAction(&other, act[0] | act[1] << 8 | act[2] << 16);
                            if (table(&other) == h) break;           /* the same every time: no luck in it */
                            luck = 1, n++;
                            sum += other.winner >= 0 || other.turnPlayer != p ? least(6000, __wrap_Ai_ScorePosition(&other, p)) : least(20000, turn_end(&other, p, seed, 0));
                        }
                        if (luck) value = sum / n, go = 0;
                    }
                }
                left--;
                if (act[0] == 2) value += ((int *)0x03003170)[21];
                if (value > best[one]) {
                    best[one] = value;
                    if (gBrain[FINALISTS] || gWatch) copy(&ends[one], &trial, sizeof(Duel)), last[one][0] = go ? end[0] : 255, last[one][1] = end[1], last[one][2] = end[2];
                    if (gWatch) {
                        Why *y = &gWhys[one];
                        for (k = 0; k < about[from][i].steps; k++) y->step[k] = about[from][i].step[k];
                        y->steps = k;
                        if (k < STEPS) y->step[y->steps++] = step_of(d, act);
                    }
                }
                if (!go) continue;
                for (k = next; k > 0 && about[from ^ 1][k - 1].score < value; k--);
                if (k >= width) continue;
                if (next < width) next++;
                /* put it in order. The last place is the one that falls out */
                {
                    int j;
                    for (j = next - 1; j > k; j--) copy(&plans[from ^ 1][j], &plans[from ^ 1][j - 1], sizeof(Duel)), about[from ^ 1][j] = about[from ^ 1][j - 1];
                    copy(&plans[from ^ 1][k], &trial, sizeof(Duel));
                    about[from ^ 1][k].score = value, about[from ^ 1][k].first = one;
                    if (gWatch) {
                        Plan *q = &about[from ^ 1][k];
                        for (j = 0; j < about[from][i].steps; j++) q->step[j] = about[from][i].step[j];
                        q->steps = j;
                        if (j < STEPS) q->step[q->steps++] = step_of(d, act);
                    }
                }
            }
        }
        n = next;
    }
    if (gWatch) explain(p, seed, best, firsts);
    if (gBrain[FINALISTS]) play_on(p, seed, best, firsts);
    for (i = 0; i <= firsts; i++) total[i] += best[i] / gBrain[GUESSES];
}

static u8 gBar[176][3];           /* actions that a NEVER rule forbids */
static int gBarCount;

static void rich_points(Duel *d, int p, const u8 *first, int n, int *total);

int __wrap_Ai_PickSmartAction(Duel *now)
{
    int p = now->turnPlayer, count, i, k, firsts = 0, total[FIRSTS + 1], best;
    u8 list[484], first[FIRSTS * 3], end[4] = {9};

    if (gBrain[WIDTH] <= 0) return __real_Ai_PickSmartAction(now);
    LUCK = LUCK * 0x41C64E6D + 0x3039;
    count = Duel_ListActions(now, list);
    for (i = 0; i < count && firsts < FIRSTS; i++) {
        const u8 *act = list + i * 3;
        if (act[0] == 6 || act[0] == 7 || act[0] == 9) continue;
        for (k = 0; k < gBarCount; k++) if (gBar[k][0] == act[0] && gBar[k][1] == act[1] && gBar[k][2] == act[2]) break;
        if (k < gBarCount) continue;
        for (k = 0; k < i; k++) if (same(&now->player[p], act, list + k * 3)) break;
        if (k == i) first[firsts * 3] = act[0], first[firsts * 3 + 1] = act[1], first[firsts * 3 + 2] = act[2], firsts++;
    }
    for (i = 0; i <= firsts; i++) total[i] = 0;
    if (gWatch) {
        u32 *z = (u32 *)gWhys;
        for (i = 0; i < sizeof gWhys / 4; i++) z[i] = 0;
    }
    if (firsts)
        for (k = 0; k < gBrain[GUESSES]; k++) (gBrain[USE_JUDGE] < 0 ? think : plan)(now, p, LUCK + k * 7919, first, firsts, total);
    best = firsts;
    if (gWatch && firsts) {
        gWhyCount = firsts + 1;
        for (i = 0; i <= firsts; i++) {
            Why *y = &gWhys[i];
            y->total = total[i];
            y->first = i < firsts ? first[i * 3] | first[i * 3 + 1] << 8 | first[i * 3 + 2] << 16 : last[firsts][0] | last[firsts][1] << 8 | last[firsts][2] << 16;
            for (k = 0; k <= FACTS; k++) if (y->guesses) y->worth[k] /= y->guesses;
        }
    }
    if (gBrain[CHAIN] == 4 && firsts) rich_points(now, p, first, firsts, total);
    for (i = 0; i < firsts; i++)
        if (total[i] > total[best] + (best == firsts ? 2 : 0)) best = i;
    /* Free Powers that only change the deck's top card. The network can't see that card, so it never finds them worth it: use them before the end.
     * The second number after CHAIN turns this on. wants() picks the card */
    if (best == firsts && gBrain[CHAIN + 2] && !gBrain[CHAIN])
        for (i = 0; i < firsts; i++) {
            const InPlay *at = &now->player[p].field[first[i * 3 + 1]];
            if (first[i * 3] == 5 && at->cardCount && (top(at) == SMOOTH_OVER || top(at) == CRUSH_DRAW)) {
                gFollowing = 0;
                return first[i * 3] | first[i * 3 + 1] << 8 | first[i * 3 + 2] << 16;
            }
        }
    if (gBrain[USE_JUDGE] < 0 && firsts) decide(best, firsts);
    if (best < firsts) return first[best * 3] | first[best * 3 + 1] << 8 | first[best * 3 + 2] << 16;
    copy(HIDDEN, now, sizeof(Duel));
    ready_copy(HIDDEN, 1);
    Ai_ShuffleHidden(LUCK * 0x85EBCA77u + 1);
    turn_end(HIDDEN, p, LUCK, end);
    if (gBrain[USE_JUDGE] < 0) best_script[0] = gEndScript, decide(0, 0);
    return end[0] | end[1] << 8 | end[2] << 16;
}

/* ---- Decision chains ----
 * A rule is kind + 16 * condition + 1024 * second condition + 65536 * which one to pick. 0-9 are the kinds of action of the game.
 * lab.py has the same lists in words. */
static int holds(Duel *d, int p, const u8 *a, int what)
{
    const Player *me = &d->player[p], *they = &d->player[p ^ 1];
    const Card *c = a[0] < 4 ? &gCards[me->hand[a[1]]] : 0;
    int slot = a[0] == 1 || a[0] == 2 || (a[0] == 3 && c->stage == TOOL) ? a[2] : a[0] == 4 || a[0] == 5 ? a[1] : 0, bench = 0, i, no;
    const InPlay *at = &me->field[slot], *foe = &they->field[0];

    for (i = 1; i < SLOTS; i++) bench += me->field[i].cardCount != 0;
    switch (what) {
    case 0: return 1;
    case 1: return bench < 2;
    case 2: return bench < 4;
    case 3: return me->handCount < 4;
    case 4: return me->handCount < 7;
    case 5: if (!at->cardCount) return 0; power(d, p, slot, &no); return no > 0;
    case 6: return slot == 0;
    case 7: return slot != 0;
    case 8: return foe->cardCount && Ai_BestDamageNextTurn(d, p, 0) >= Duel_FullHp(d, p ^ 1, 0) - foe->damage;
    case 9: return power(d, p, 0, &no) < 0;
    case 10: return Ai_BestDamageNextTurn(d, p ^ 1, 1) >= Duel_FullHp(d, p, 0) - me->field[0].damage;
    case 11: return c && c->kind == 1 && c->stage == SUPPORTER;
    case 12: return c && c->kind == 1 && c->stage == ITEM;
    case 13: return c && c->kind == 1 && c->stage == TOOL;
    case 14: return c && c->kind == 1 && c->stage == STADIUM && d->stadium == NO_CARD;
    case 15: return me->deckCount > 12;
    case 16: return me->deckCount >= they->deckCount;
    case 17: for (i = 1; i < SLOTS; i++) if (me->field[i].cardCount && power(d, p, i, &no) > 0) return 1; return 0;
    case 18: return me->field[0].damage * 2 >= Duel_FullHp(d, p, 0);
    case 19: return c && c->kind == 2 ? needed(me, c->type) : 1;
    case 20: return at->cardCount && at->energyCount > 0;
    case 21: return at->cardCount && (at->cardCount > 1 || gCards[top(at)].hp >= 80);
    case 22: return at->cardCount && power(d, p, slot, &no) > 0;
    case 23: return a[0] == 4 && me->field[0].energyCount < 2;
    }
    return 0;
}

static int prefer(Duel *d, int p, const u8 *a, int how)
{
    const Player *me = &d->player[p];
    const Card *c = a[0] < 4 ? &gCards[me->hand[a[1]]] : 0;
    int slot = a[0] == 1 || a[0] == 2 || a[0] == 3 ? a[2] : a[0] == 4 || a[0] == 5 ? a[1] : 0, no = 0, v;
    const InPlay *at = &me->field[slot < SLOTS ? slot : 0];

    if (a[0] == 6) { const Move *m = Duel_GetAttack(&me->field[0], a[1]); return how == 1 ? m->effectCount * 100 + m->damage : m->damage * 10 + m->effectCount; }
    if (a[0] == 0) return how == 1 ? known[number[me->hand[a[1]]]].damage : how == 2 ? -c->hp : c->hp;
    if (a[0] == 3 && c->stage != TOOL) return how == 1 ? -c->effectCount : c->effectCount;
    if (!at->cardCount) return 0;
    v = Duel_FullHp(d, p, slot) - at->damage;
    if (how == 1) return known[number[top(at)]].damage;
    if (how == 2) return at->energyCount * 100 + v;
    if (how == 3) return power(d, p, slot, &no), no ? 1000 - no * 100 + v / 10 : -at->energyCount;
    return v;
}

static int follow(Duel *d)
{
    u8 list[484];
    int p = d->turnPlayer, n = Duel_ListActions(d, list), r, i;
    for (r = 1; r <= RULES; r++) {
        int rule = gBrain[CHAIN + r], best = -1, high = 0;
        if (rule < 0) continue;
        for (i = 0; i < n; i++) {
            const u8 *a = list + i * 3;
            int v;
            if (a[0] != (rule & 15) || !holds(d, p, a, rule >> 4 & 63) || !holds(d, p, a, rule >> 10 & 63)) continue;
            v = prefer(d, p, a, rule >> 16 & 3);
            if (best < 0 || v > high) best = i, high = v;
        }
        if (best >= 0) return gRule = r, list[best * 3] | list[best * 3 + 1] << 8 | list[best * 3 + 2] << 16;
    }
    return gRule = 0, 9;
}

extern int __real_Ai_PickAction(Duel *);
#include "chain.c"

int __wrap_Ai_PickAction(Duel *d) { return gBrain[CHAIN] == 4 ? __real_Ai_PickAction(d) : gBrain[CHAIN] >= 2 ? rich_action(d) : gBrain[CHAIN] ? follow(d) : __real_Ai_PickAction(d); }


/* ---- A head start, for practice ----
 * Puts up to `lines` finished Pokemon with Energy from the deck into play before the first turn, so that the AI sees what a deck does once it is set up. */
static u32 toss(u32 *r, int n) { *r = *r * 1103515245u + 12345; return (*r >> 12) % n; }
static int pull(Player *me, int at) { int c = me->deck[at]; for (me->deckCount--; at < me->deckCount; at++) me->deck[at] = me->deck[at + 1]; return c; }
enum { B_ONLY_FOR = 56, B_ENDS = 57 };      /* as in ex/src/ops.h */
static int goes(const Card *c) { int i; for (i = 0; i < c->effectCount; i++) if (c->effects[i].op == 68 && (c->effects[i].arg0 == B_ENDS || c->effects[i].arg0 == B_ONLY_FOR)) return 1; return 0; }

void Head_Start(Duel *d, int p, int lines, u32 r)
{
    Player *me = &d->player[p];
    int slot, i, k;
    r ^= r >> 9;
    if (!me->field[0].cardCount) return;
    for (lines = toss(&r, lines + 1); lines > 0; lines--) {
        u16 line[3];
        int n = 0, total = 0, pick, no, was, want;
        InPlay *at;
        for (slot = 1; slot < SLOTS && me->field[slot].cardCount; slot++);
        if (slot == SLOTS || me->deckCount < 25) return;
        for (i = 0; i < me->deckCount; i++) {
            const Card *c = &gCards[me->deck[i]];
            total += c->kind ? 0 : 1 + 2 * c->stage + 2 * (c->flags & 1) + known[number[me->deck[i]]].damage / 25;
        }
        if (!total) return;
        pick = toss(&r, total);
        for (i = 0; i < me->deckCount; i++) {
            const Card *c = &gCards[me->deck[i]];
            pick -= c->kind ? 0 : 1 + 2 * c->stage + 2 * (c->flags & 1) + known[number[me->deck[i]]].damage / 25;
            if (pick < 0) break;
        }
        line[n++] = pull(me, i);
        while (n < 3) {                             /* what lies under it */
            int from = -1;
            for (i = 0; i < me->deckCount; i++) {
                int q = number[me->deck[i]];
                if (known[number[line[n - 1]]].from[q >> 5] >> (q & 31) & 1) { from = i; break; }
            }
            if (from < 0) break;
            line[n++] = pull(me, from);
        }
        if (!gCards[line[n - 1]].kind && gCards[line[n - 1]].stage) {      /* no Basic: back into the deck */
            while (n > 0) me->deck[me->deckCount++] = line[--n];
            shuffle(me, r);
            continue;
        }
        at = &me->field[slot];
        copy(at, &me->field[0], sizeof(InPlay));
        at->energyCount = 0, at->damage = 0, at->tool = NO_CARD, at->conditions = 0;
        for (i = 0; i < n; i++) at->cards[i] = line[n - 1 - i];
        at->cardCount = n;
        power(d, p, slot, &want);
        for (k = toss(&r, want + 2); k > 0 && at->energyCount < 6; k--) {
            int best = -1, high = -100000;
            was = power(d, p, slot, &no);
            for (i = 0; i < me->deckCount; i++) {
                const Card *c = &gCards[me->deck[i]];
                int v;
                if (c->kind != 2 || (c->stage && goes(c))) continue;
                at->energy[at->energyCount++] = me->deck[i];
                v = (power(d, p, slot, &no) - was) * 10 + toss(&r, 8) + 4 * (c->type == gCards[top(at)].type);
                at->energyCount--;
                if (v > high) high = v, best = i;
            }
            if (best < 0) break;
            i = pull(me, best), at->energy[at->energyCount++] = i;
        }
        if (toss(&r, 3) == 0) { static InPlay t; copy(&t, at, sizeof t), copy(at, &me->field[0], sizeof t), copy(&me->field[0], &t, sizeof t); }
        shuffle(me, r);
    }
}
