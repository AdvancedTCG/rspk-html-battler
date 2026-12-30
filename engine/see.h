#pragma once
/* What the network sees of a table. All shorts; net.py knows the same order */
enum { SEE_ENERGY = 8, SEE_HAND = 24, SEE_UNSEEN = 64, SEE_DISCARD = 64, REAL = 6 };
typedef struct { short card, tool, stages, hp, damage, energies, conditions, energy[SEE_ENERGY]; } SeeSlot;       /* 15 */
typedef struct {
    short who, turn, stadium, owner, phase, pad[3];
    SeeSlot slot[2][6];                 /* its own side first */
    short hand[SEE_HAND], unseen[SEE_UNSEEN], discard[2][SEE_DISCARD];
    short facts[74], real[2][REAL];
} See;
extern void Net_See(struct Duel *d, int p, See *s);
extern int Net_Value(int net, const See *s);        /* 1000 times the logit of winning */
extern void Net_Load(int net, const float *w);
extern int Net_Chance(int points), Net_Points(int chance);
extern int gNets;
