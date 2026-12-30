/* Plays duels with the game's own duel code, compiled for the PC.
 *
 * The cartridge file and the GBA's memory are put at the same addresses as in a GBA, so the game's C code
 * runs unchanged. There is no C library: this file talks to Linux itself, so no 32-bit packages are needed.
 * One process plays one duel at a time. arena.py starts one process per processor thread.
 *
 * runner ROM RAM     reads jobs from standard input, writes results to standard output
 */
#include "duel.h"
#include "brain.h"
#include "see.h"
extern int gNetSize;


typedef unsigned long long u64;

extern void Duel_InitWithDecks(Duel *, const u16 *, const u16 *, u32);
extern void Duel_SetUp(Duel *);
extern int Ai_PickAction(Duel *);
extern void Duel_DoAction(Duel *, int);
extern int Ai_ChooseForEffect();

typedef struct {
    u32 seed;
    u8 level[2], trace, wild;        /* wild: now and then an action by chance, out of 256. For learning */
    int brain[2][BRAIN_SIZE];
    u16 deck[2][60];
} Job;

extern int __real_Ai_ScorePosition(Duel *, int);
extern int Duel_ListActions(Duel *, void *);

extern void Head_Start(Duel *, int, int, u32);
typedef struct { int winner, turns, actions, first, positions, prizes[2]; } Result;

#define DUEL ((Duel *)0x030040E4)
#define WEIGHTS ((int *)0x03003170)         /* the numbers of mods/ai.inc */
#define LEVEL 25
#define RANDOM 17                            /* the AI's own random numbers live between the settings */

#ifdef __wasm__
/* In a web page: page.js reads and writes for us, and has put the game's data, the start memory and the network in place */
__attribute__((import_name("io"))) extern int io(int call, int fd, void *p, int n);
__attribute__((import_name("stopped"))) extern void stopped(void);
static int sys(int n, int a, int b, int c) { if (n == 1) stopped(); return 0; }
static int all(int call, int fd, void *p, int n) { return io(call, fd, p, n); }
#else
static int sys(int n, int a, int b, int c)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
    return r;
}
static void stop(const char *why)
{
    int n = 0;
    while (why[n]) n++;
    sys(4, 2, (int)why, n);
    sys(1, 1, 0, 0);
}
static int all(int call, int fd, void *p, int n)
{
    int done = 0, r;
    while (done < n) {
        r = sys(call, fd, (int)p + done, n - done);
        if (r == -4) continue;
        if (r <= 0) return 0;
        done += r;
    }
    return 1;
}
static void map(u32 at, u32 size, int fd)
{
    u32 a[6] = {at, size, 7, 0x02 | 0x10 | (fd < 0 ? 0x20 : 0), fd, 0};     /* private, at exactly this address */
    if (sys(90, (int)a, 0, 0) != (int)at) stop("runner: cannot place the game's memory\n");
}

#endif

static u32 duel_sum(const u8 *d)
{
    /* FNV-1a of the duel without the words that hold addresses */
    u32 h = 2166136261u;
    int i;
    for (i = 0; i < 0xAB4; i++) {
        if (i >= 0xA68 && i < 0xA70) continue;
        if (i >= 0xA90 && i < 0xA98) continue;
        h = (h ^ d[i]) * 16777619u;
    }
    return h;
}

static u8 start[0x8000];
static Job job;
static Result out;

/* What a GBA has in each of the two lots of memory when the duel begins */
static void fresh(void)
{
    u32 *p = (u32 *)0x02000000, *end = (u32 *)0x02040000, *s = (u32 *)start;
    while (p < end) *p++ = 0;
    for (p = (u32 *)0x03000000, end = (u32 *)0x03008000; p < end;) *p++ = *s++;
}

unsigned char gKinds[256];

unsigned long long gHas[2048];      /* per card: a bit for every kind & 63, so that cards without the wanted kind are passed over */

static void note(const Effect *e, int n)
{
    for (; n-- > 0; e++)
        if (e->op == 68) gKinds[e->arg0] = 1;         /* OP_BODY */
}

static unsigned long long bits(const Effect *e, int n)
{
    unsigned long long b = 0;
    for (; n-- > 0; e++)
        if (e->op == 68) b |= 1ULL << (e->arg0 & 63);
    return b;
}

/* Which kinds of Poke-Body the cards of this duel have. Only used by the RSPK rules, see fixed() in build.py */
static void find_kinds(void)
{
    int i, k;
    for (i = 0; i < 256; i++) gKinds[i] = 0;
    for (i = 0; i < 2048; i++) gHas[i] = ~0ULL;
    for (i = 0; i < 120; i++) {
        const Card *c = &gCards[job.deck[i / 60][i % 60]];
        note(c->effects, c->effectCount);
        for (k = 0; k < c->attackCount; k++) note(c->attacks[k].effects, c->attacks[k].effectCount);
        for (k = 0; k < c->abilityCount; k++) note(c->abilities[k].effects, c->abilities[k].effectCount);
        gHas[c - gCards] = bits(c->effects, c->effectCount);
        for (k = 0; k < c->abilityCount; k++) gHas[c - gCards] |= bits(c->abilities[k].effects, c->abilities[k].effectCount);
    }
}

/* ---- The viewer: trace 3 ----
 * Sends everything that happens as messages (kind, size, contents), and asks for the decisions of a person.
 * The first `forced` decisions of the duel are asked for as well, so that a duel can be played again up to any point. */
enum { SEE_TABLE = 1, SEE_EVENT, ASK_ACTION, ASK_CHOICE, SEE_WHY, SEE_ACTION, SEE_CHOICE, SEE_END, SEE_WORDS };
static struct { int human[2], forced, coach_on, coach[BRAIN_SIZE]; } view;
static int decisions, answer[130];
static u32 kept[0x48000 / 4];

static void tell(int kind, const void *p, int n, const void *q, int m)
{
    int h[2] = {kind, n + m};
    all(4, 1, h, 8);
    if (n) all(4, 1, (void *)p, n);
    if (m) all(4, 1, (void *)q, m);
}
extern int Duel_FullHp(Duel *, int, int);
extern int Ex_Provides(Duel *, int, int, int, unsigned *);
extern int Duel_AbilityIsBlocked(Duel *, int, int);
extern const int gCardCount;
static void tell_table(Duel *d)
{
    int hp[168], i, k;
    for (i = 0; i < 12; i++) hp[i] = d->player[i / 6].field[i % 6].cardCount ? Duel_FullHp(d, i / 6, i % 6) : 0;
    for (i = 0; i < 12; i++)        /* what each attached Energy gives now: how many, and which types */
        for (k = 0; k < 12; k++) {
            unsigned types = 0; InPlay *at = &d->player[i / 6].field[i % 6];
            hp[12 + i * 12 + k] = at->cardCount && k < at->energyCount ? Ex_Provides(d, i / 6, i % 6, at->energy[k], &types) : 0;
            hp[12 + i * 12 + k] |= types << 8;
        }
    for (i = 0; i < 12; i++) {      /* what turns its Powers off: 1 + the card, or -1 for something else, such as an attack */
        const char *by = d->player[i / 6].field[i % 6].cardCount ? (const char *)Duel_AbilityIsBlocked(d, i / 6, i % 6) : 0;
        hp[156 + i] = by ? -1 : 0;
        for (k = 0; by && k < gCardCount; k++) if (gCards[k].name == by) { hp[156 + i] = k + 1; break; }
    }
    tell(SEE_TABLE, d, sizeof(Duel), hp, sizeof hp);
}
static int hear(void)
{
    if (!all(3, 0, answer, 4) || answer[0] < 0 || answer[0] > 128 || !all(3, 0, answer + 1, answer[0] * 4)) sys(1, 0, 0, 0);
    return answer[0];
}
static int asked(int p) { return decisions++ < view.forced ? 2 : view.human[p]; }

static void think_as(const int *brain, int p, int level)
{
    int i;
    for (i = 0; i < 27; i++) if (i != RANDOM) WEIGHTS[i] = brain[i];
    WEIGHTS[LEVEL] = level;
    gBrain = brain;
    *(int *)0x03004CC4 = 0;
}

/* What the coach would do here. Leaves no trace in the duel or in the AI's memory */
static int coach(Duel *d, int p, int kind, const s16 *list, int n, int least, int most, s16 *out)
{
    u32 *k = kept, *m;
    const int *was = gBrain, *mine = gBrains[p];
    int r;
    for (m = (u32 *)0x02000000; m < (u32 *)0x02040000;) *k++ = *m++;
    for (m = (u32 *)0x03000000; m < (u32 *)0x03008000;) *k++ = *m++;
    gWhyCount = gChoiceCount = 0;
    gBrains[p] = view.coach;
    think_as(view.coach, p, 1);
    r = out ? Ai_ChooseForEffect(d, p, kind, list, n, least, most, out) : Ai_PickAction(d) & 0xFFFFFF;
    k = kept;
    for (m = (u32 *)0x02000000; m < (u32 *)0x02040000;) *m++ = *k++;
    for (m = (u32 *)0x03000000; m < (u32 *)0x03008000;) *m++ = *k++;
    gBrain = was, gBrains[p] = mine;
    return r;
}

static void tell_why(int who, int act, int rule)      /* who: 0 the AI itself, 1 the coach */
{
    int h[4] = {who, act, rule, gWhyCount};
    tell(SEE_WHY, h, 16, gWhys, gWhyCount * sizeof(Why));
}

static void words(char *to, u32 at)
{
    int i = 0;
    if (at >= 0x08000000) for (; i < 95 && ((char *)at)[i]; i++) to[i] = ((char *)at)[i];
    for (; i < 96; i++) to[i] = 0;
}

static int view_choose(Duel *d, int p, int kind, const s16 *list, int n, int least, int most, s16 *out)
{
    int h[14] = {p, kind, n, least, most, *(int *)(d->padA48 + 12), (int)d->question, *(int *)0x03005A58, d->user, *(int *)d->padA48, *(int *)(d->padA48 + 4), *(u16 *)(d->padA48 + 8), 0, 0}, got, i, who;
    s16 idea[130];
    char about[192];
    if (d != DUEL) return Ai_ChooseForEffect(d, p, kind, list, n, least, most, out);
    tell_table(d);
    words(about, h[6]), words(about + 96, h[7]);
    tell(SEE_WORDS, about, 192, 0, 0);
    who = asked(p);
    gChoiceCount = 0;
    if (who) {
        h[12] = who;
        if (who == 1 && view.coach_on && n <= 128) h[13] = coach(d, p, kind, list, n, least, most, idea);
        tell(ASK_CHOICE, h, sizeof h, list, n * 2);
        tell(SEE_CHOICE, gChoiceScore, gChoiceCount * 4, idea, h[13] * 2);
        got = hear();
        for (i = 0; i < got; i++) out[i] = answer[i + 1];
        return got;
    }
    got = Ai_ChooseForEffect(d, p, kind, list, n, least, most, out);
    h[13] = got;
    tell(ASK_CHOICE, h, sizeof h, list, n * 2);
    tell(SEE_CHOICE, gChoiceScore, gChoiceCount * 4, out, got * 2);
    return got;
}

static void view_show(Duel *d, int event, int p, int a, int b)
{
    int h[4] = {event, p, a, b};
    if (d == DUEL) tell(SEE_EVENT, h, 16, 0, 0);
}

static int view_action(Duel *d, int p, int count)
{
    u8 list[484];
    int n = Duel_ListActions(d, list), who, act, h[3];
    tell_table(d);
    who = asked(p);
    gWhyCount = gRule = 0;
    if (who) {
        if (who == 1 && view.coach_on) act = coach(d, p, 0, 0, 0, 0, 0, 0), tell_why(1, act, 0);
        h[0] = p, h[1] = who, h[2] = n;
        tell(ASK_ACTION, h, 12, list, n * 3);
        act = hear() ? answer[1] : 9;
    } else {
        act = count > 80 ? 9 : Ai_PickAction(d) & 0xFFFFFF;
        if (gWhyCount || gRule || !view.coach_on) tell_why(0, act, gRule);
        else tell_why(1, coach(d, p, 0, 0, 0, 0, 0, 0), 0);
    }
    h[0] = p, h[1] = act;
    tell(SEE_ACTION, h, 8, 0, 0);
    return act;
}

static void play(void)
{
    Duel *d = DUEL;
    int turn = -1, count = 0, i, p, act;
    u32 luck = job.seed;

    fresh();
    find_kinds();
    Brain_Meet(job.deck[0]);
    d->choose = (void *)Ai_ChooseForEffect;
    d->show = 0;
    gWatch = job.trace == 3, decisions = 0;
    if (gWatch) d->choose = (void *)view_choose, d->show = view_show;
    d->padABC = 0;
    gBrain = gBrains[0] = job.brain[0], gBrains[1] = job.brain[1];
    Chain_Meet(job.deck[0]);
    Plan_Meet(job.deck[0]);
    for (i = 0; i < CHAIN_RULES; i++) gFired[i] = 0;
    Duel_InitWithDecks(d, job.deck[0], job.deck[1], job.seed);
    Duel_SetUp(d);
    for (i = 0; i < 2; i++) if (job.brain[i][CHAIN + 3] && !job.brain[i][CHAIN]) Head_Start(d, i, job.brain[i][CHAIN + 3], job.seed * 2654435761u + i * 977);
    out.actions = 0;
    while (d->winner < 0) {
        if (d->turn != turn) turn = d->turn, count = 0;
        p = d->turnPlayer;
        for (i = 0; i < 27; i++)
            if (i != RANDOM) WEIGHTS[i] = job.brain[p][i];
        WEIGHTS[LEVEL] = job.level[p];
        gBrain = job.brain[p];
        *(int *)0x03004CC4 = 0;             /* the AI keeps a copy of its numbers. This makes it take a new one */
        act = gWatch ? view_action(d, p, ++count) : ++count > 80 ? 9 : Ai_PickAction(d) & 0xFFFFFF;       /* the game also ends a turn after 80 actions */
        if (job.wild) {
            luck = luck * 1103515245u + 12345;
            if ((luck >> 16 & 255) < job.wild) {
                u8 list[484];
                int n = Duel_ListActions(d, list);
                if (n > 0) n = (luck >> 8) % n * 3, act = list[n] | list[n + 1] << 8 | list[n + 2] << 16;
            }
        }
        Duel_DoAction(d, act);
        out.actions++;
        if (job.trace == 2 && d->winner < 0 && d->turnPlayer != p) {
            /* What the judge would see here, for learning. The same moment as at the end of each line the AI thinks through */
            struct { u32 mark; short who, phase, turn, zero, facts[FACTS]; } r;
            r.mark = 1, r.zero = ({ int o = __real_Ai_ScorePosition(d, p) / 4; o > 30000 ? 30000 : o < -30000 ? -30000 : o; }), r.who = p, r.phase = Brain_Phase(d), r.turn = d->turn;
            Brain_Facts(d, p, r.facts);
            all(4, 1, &r, sizeof r);
        }
        if (job.trace == 5 && d->winner < 0 && d->turnPlayer != p) {      /* the same moment, as the network sees it */
            static See s;
            int mark = 1;
            Net_See(d, p, &s);
            all(4, 1, &mark, 4), all(4, 1, &s, sizeof s);
        }
        if (job.trace == 1) {
            u32 t[2] = {act, duel_sum((u8 *)d)};
            all(4, 1, t, 8);
        }
    }
    if (gWatch) tell_table(d), tell(SEE_END, 0, 0, 0, 0);
    out.winner = d->winner;
    out.turns = d->turn;
    out.first = d->firstPlayer;
    out.positions = 0;
    out.prizes[0] = d->player[0].prizesLeft;
    out.prizes[1] = d->player[1].prizesLeft;
}

#ifdef __wasm__
static void serve(void);
__attribute__((export_name("start"))) void web_start(int nets)
{
    int i;
    for (i = 0; i < sizeof start; i++) start[i] = ((u8 *)0x02F00000)[i];
    gNets = nets;
    serve();
}
#else
static void serve(void);
__attribute__((used)) void begin(int *sp)
{
    char **argv = (char **)(sp + 1);
    int fd, size;

    if (sp[0] < 3) stop("runner ROM RAM\n");
    fd = sys(5, (int)argv[1], 0, 0);
    if (fd < 0) stop("runner: cannot open the game\n");
    size = sys(19, fd, 0, 2);
    map(0x08000000, (size + 4095) & ~4095, fd);
    fd = sys(5, (int)argv[2], 0, 0);
    if (fd < 0 || !all(3, fd, start, sizeof start)) stop("runner: cannot read the start memory\n");
    map(0x02000000, 0x40000, -1);
    map(0x03000000, 0x8000, -1);
    map(0x04000000, 0x1000, -1);
    for (gNets = 0; gNets < sp[0] - 3; gNets++) {      /* networks */
        fd = sys(5, (int)argv[3 + gNets], 0, 0);
        map(0x50000000 + gNets * 0x100000, 0x100000, -1);
        if (fd < 0 || !all(3, fd, (void *)(0x50000000 + gNets * 0x100000), gNetSize)) stop("runner: cannot read the network\n");
        sys(6, fd, 0, 0);
    }
    serve();
}
__asm__(".globl _start\n_start: xor %ebp,%ebp\n mov %esp,%eax\n and $-16,%esp\n sub $12,%esp\n push %eax\n call begin\n");
#endif

static void serve(void)
{
    int t[4] = {0, 0, 0, 0};
    while (all(3, 0, &job, sizeof job)) {
        t[2] = 900;
        if (job.trace == 3) { t[2] = 7200; if (!all(3, 0, &view, sizeof view)) break; }
        sys(104, 1, (int)t, 0);             /* a duel that takes 15 minutes of processor time is stuck: stop the process */
        play();
        if (job.trace && (job.trace < 3 || job.trace == 5)) {
            u32 e[2] = {0xFFFFFFFF, 0};
            all(4, 1, e, 8);
        }
        if (!all(4, 1, &out, sizeof out)) break;
        if (job.trace == 4 && !all(4, 1, gFired, sizeof gFired)) break;
    }
    sys(1, 0, 0, 0);
}
