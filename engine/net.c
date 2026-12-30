/* The network of net.py. Compiled with vector instructions, unlike the game's code. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef signed short s16;
struct Duel;
#include "see.h"
enum { V = 1700, P = 24, T = 8, N = 8, H = 16, SEEN_ = P + T + N + 8, SLOT = SEEN_ + 2 * H, OUT = 32, DENSE = 88, WIDE = 4 * OUT + 4 * H + 8 + DENSE, A = 128, B = 32 };        /* SEEN_: what is on the Pokemon. After it, for the own side: the hand and the cards still to come */
typedef struct {
    float P_[V][P], T_[V][T], E_[V][N], H_[V][H], U_[V][H], D_[V][H], R_[V][H], S_[V][8];
    float slot[4][SLOT][OUT], slotb[4][OUT], a[WIDE][A], ab[A], b[A][B], bb[B], c[B], skip[DENSE], mean[DENSE], scale[DENSE], bias[1];
} Net;
int gNets, gNetSize = sizeof(Net);
#define NET(n) ((const Net *)(NET_AT + (n) * 0x100000))        /* host.c puts them there */
#ifdef __wasm__
#define NET_AT 0x0C000000        /* a web page has less room. See web.py */
#else
#define NET_AT 0x50000000
#endif
typedef char fits_in_the_gap[sizeof(Net) <= 0x100000 ? 1 : -1];

static void add(float *to, const float *from, int n, float by) { for (int i = 0; i < n; i++) to[i] += from[i] * by; }

int Net_Value(int which, const See *s)
{
    const Net *w = NET(which);
    float x[WIDE] __attribute__((aligned(32))) = {0}, h[A] __attribute__((aligned(32))), g[B] __attribute__((aligned(32))), v = w->bias[0], *f = x + WIDE - DENSE;
    int side, i, k, e;
    for (i = 0; i < SEE_HAND && s->hand[i]; i++) add(x + 4 * OUT, w->H_[s->hand[i]], H, 1);
    for (i = 0; i < SEE_UNSEEN; i++) if (s->unseen[i]) add(x + 4 * OUT + H, w->U_[s->unseen[i]], H, .125f);
    for (side = 0; side < 2; side++)
        for (i = 0; i < 6; i++) {
            const SeeSlot *o = &s->slot[side][i];
            int role = side * 2 + !!i, c = o->conditions;
            float y[SLOT] __attribute__((aligned(32))) = {0}, z[OUT] __attribute__((aligned(32)));
            if (!o->card) continue;
            add(y, w->P_[o->card], P, 1);
            if (o->tool) add(y + P, w->T_[o->tool], T, 1);
            for (e = 0; e < SEE_ENERGY && o->energy[e]; e++) add(y + P + T, w->E_[o->energy[e]], N, 1);
            y[P + T + N] = o->hp / 10.f, y[P + T + N + 1] = o->damage / 10.f, y[P + T + N + 2] = o->energies / 3.f, y[P + T + N + 3] = o->stages / 2.f;
            y[P + T + N + 4] = (c & 12) != 0, y[P + T + N + 5] = (c & 3) != 0, y[P + T + N + 6] = (c & 16) != 0, y[P + T + N + 7] = 1;
            if (!side) for (k = 0; k < 2 * H; k++) y[SEEN_ + k] = x[4 * OUT + k];
            for (k = 0; k < OUT; k++) z[k] = w->slotb[role][k];
            for (k = 0; k < (side ? SEEN_ : SLOT); k++) if (y[k] != 0) add(z, w->slot[role][k], OUT, y[k]);
            for (k = 0; k < OUT; k++) x[role * OUT + k] += z[k] > 0 ? z[k] : 0;
        }
    for (i = 0; i < SEE_DISCARD && s->discard[0][i]; i++) add(x + 4 * OUT + 2 * H, w->D_[s->discard[0][i]], H, .25f);
    for (i = 0; i < SEE_DISCARD && s->discard[1][i]; i++) add(x + 4 * OUT + 3 * H, w->R_[s->discard[1][i]], H, .25f);
    if (s->stadium) add(x + 4 * OUT + 4 * H, w->S_[s->stadium], 8, 1);
    for (i = 0; i < 86; i++) f[i] = ((const short *)s)[404 + i];            /* the facts and then the real damage */
    f[86] = s->turn < 60 ? s->turn : 60, f[87] = s->owner;
    for (i = 0; i < DENSE; i++) f[i] = (f[i] - w->mean[i]) * w->scale[i], v += f[i] * w->skip[i];
    for (k = 0; k < A; k++) h[k] = w->ab[k];
    for (i = 0; i < WIDE; i++) if (x[i] != 0) add(h, w->a[i], A, x[i]);
    for (k = 0; k < B; k++) g[k] = w->bb[k];
    for (i = 0; i < A; i++) if (h[i] > 0) add(g, w->b[i], B, h[i]);
    for (k = 0; k < B; k++) if (g[k] > 0) v += g[k] * w->c[k];
    v *= 1000;
    return v > 30000 ? 30000 : v < -30000 ? -30000 : (int)v;
}

/* Between the network's points and the chance to win, in millionths. No C library here */
static float exp_(float x)
{
    float r = 1, t = 1; int n = 0, i;
    while (x > .5f || x < -.5f) x *= .5f, n++;
    for (i = 1; i < 8; i++) t *= x / i, r += t;
    while (n--) r *= r;
    return r;
}
int Net_Chance(int v) { if (v > 12000) v = 12000; if (v < -12000) v = -12000; return (int)(1e6f / (1 + exp_(-v / 1000.f))); }
int Net_Points(int chance)
{
    int low = -8000, high = 8000;
    while (high - low > 4) { int m = (low + high) / 2; if (Net_Chance(m) < chance) low = m; else high = m; }
    return (low + high) / 2;
}
