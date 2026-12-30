/* Turns a table into the numbers of see.h, with the damage that attacks really do */
#include "see.h"
extern int Ai_TryAttack(Duel *, int attack, int coin, int, int seed);
extern void Duel_CopyWithoutPiles(Duel *);
#define FLIPS (*(u8 *)0x020277DD)
static Duel look;

static void real_damage(Duel *d, int q, short *f)
{
    const InPlay *at = &d->player[q].field[0], *foe = &d->player[q ^ 1].field[0];
    int n, i, k, hp;
    for (i = 0; i < REAL; i++) f[i] = 0;
    if (!at->cardCount || !foe->cardCount) return;
    hp = Duel_FullHp(d, q ^ 1, 0) - foe->damage;
    copy(&look, d, sizeof(Duel));
    if (look.turnPlayer != q) look.turnPlayer = q, look.turn++;
    look.winner = -1;
    Duel_CopyWithoutPiles(&look);           /* Ai_TryAttack guesses hidden cards from what this leaves */
    n = Slot_CountAttacks(at);
    for (i = 0; i < n && i < 4; i++) {
        const Move *m = Duel_GetAttack(at, i);
        int now, sum = 0, max = 0, ko = 0, tries = 1;
        if (m->costCount > at->energyCount + 1) continue;
        now = Duel_CanPayAttack(d, q, 0, m);
        for (k = 0; k < tries; k++) {
            int v = Ai_TryAttack(&look, i, -1, 1, k * 7 + 5);
            if (!k && FLIPS) tries = 4;
            if (v < 0) v = 0;
            sum += v, ko += v >= hp;
            if (v > max) max = v;
        }
        if (tries == 1) sum *= 4, ko *= 4;
        sum /= 40, max /= 10;
        if (sum > 40) sum = 40;
        if (max > 40) max = 40;
        if (sum > f[2]) f[2] = sum;
        if (max > f[3]) f[3] = max;
        if (ko > f[5]) f[5] = ko;
        if (!now) continue;
        if (sum > f[0]) f[0] = sum;
        if (max > f[1]) f[1] = max;
        if (ko > f[4]) f[4] = ko;
    }
}

static short seen_card(int c) { return c == NO_CARD ? 0 : c + 1; }

void Net_See(Duel *d, int p, See *s)
{
    int k, i, e;
    for (i = 0; i < sizeof(See) / 2; i++) ((short *)s)[i] = 0;
    s->who = p, s->turn = d->turn, s->phase = Brain_Phase(d);
    s->stadium = seen_card(d->stadium), s->owner = d->stadium != NO_CARD && d->stadiumOwner == p;
    for (k = 0; k < 2; k++) {
        const Player *q = &d->player[p ^ k];
        for (i = 0; i < SLOTS; i++) {
            const InPlay *at = &q->field[i];
            SeeSlot *o = &s->slot[k][i];
            if (!at->cardCount) continue;
            o->card = seen_card(top(at)), o->tool = seen_card(at->tool), o->stages = at->cardCount;
            o->hp = (Duel_FullHp(d, p ^ k, i) - at->damage) / 10, o->damage = at->damage / 10;
            o->energies = at->energyCount, o->conditions = at->conditions;
            for (e = 0; e < at->energyCount && e < SEE_ENERGY; e++) o->energy[e] = seen_card(at->energy[e]);
        }
        for (i = 0; i < q->discardCount && i < SEE_DISCARD; i++) s->discard[k][i] = seen_card(q->discard[i]);
        if (k) continue;
        for (i = 0; i < q->handCount && i < SEE_HAND; i++) s->hand[i] = seen_card(q->hand[i]);
        for (i = 0; i < q->deckCount; i++) s->unseen[i] = seen_card(q->deck[i]);
        for (e = 0; e < q->prizesLeft && i < SEE_UNSEEN; e++) if (seen_card(q->prizes[e])) s->unseen[i++] = seen_card(q->prizes[e]);
    }
    Brain_Facts(d, p, s->facts);
    real_damage(d, p, s->real[0]);
    real_damage(d, p ^ 1, s->real[1]);
}
