/* What an AI is made of. arena.py and duels.py use the same order.
 *   0-26  the 27 numbers of mods/ai.inc
 *  27     0: judge positions like the original game. 1: use the judge below.
 *         More: add that many percent (less 1) of the original game's points to it
 *  28     0: make the choices inside card effects like the original game. Not 0: use the choice numbers
 *  29...  the judge: for each phase (early, middle, late) MINE facts about its own side, then THEIRS about the other
 *  then   the choice numbers, and how it plans */
enum {
    OLD_NUMBERS = 27, USE_JUDGE = OLD_NUMBERS, USE_CHOICES, JUDGE,
    /* facts about one side of the table */
    PRIZES = 0, LAST_PRIZE, ACTIVE_HP, ACTIVE_ENERGY, SPARE_ENERGY, ACTIVE_READY, ACTIVE_DAMAGE, THREATENS_KO, KO_PRIZES, HITS_TO_KO,
    BENCH, EMPTY_BENCH, BENCH_HP, BENCH_ENERGY, BENCH_READY, BENCH_DAMAGE, ENERGY_MISSING, EVOLUTIONS, EX_IN_PLAY, EX_HURT,
    HAND, LOW_DECK, ASLEEP_PARALYZED, HURT_CONDITION, CONFUSED_FACT, TOOLS, POWERS, CAN_RETREAT, WEAK_TO_RIVAL, OWN_STADIUM, NEARLY_OUT, DECK_LEFT, DECK_RACE,
    PUBLIC_FACTS,
    /* only about its own side: what it holds and what is left in its deck */
    BASICS_HELD = PUBLIC_FACTS, FITS_HELD, ENERGY_HELD, SUPPORTERS_HELD, ITEMS_HELD, FITS_LEFT, ATTACKERS_LEFT, ENERGY_LEFT,
    MY_FACTS,
    FACTS = MY_FACTS + PUBLIC_FACTS, PHASES = 3, CHOICE = JUDGE + FACTS * PHASES,
    /* which Benched Pokemon becomes Active */
    UP_HP = 0, UP_ENERGY, UP_READY, UP_DAMAGE, UP_KO, UP_SURVIVES, UP_EX, UP_RETREAT,
    /* which of the rival's Pokemon to hit or drag out */
    AT_HP_LEFT, AT_DAMAGED, AT_ENERGY, AT_EX, AT_STAGE, AT_ACTIVE, AT_READY,
    /* how much it wants a card */
    GET_BASIC_NEEDED, GET_BASIC, GET_FITS, GET_NO_FIT, GET_ENERGY_NEEDED, GET_ENERGY, GET_SUPPORTER, GET_ITEM, GET_TOOL, GET_STADIUM,
    GET_AGAIN, GET_DAMAGE, GET_EX, DROP_ENERGY,
    CHOICES,
    /* how it plans a turn. WIDTH 0: search like the original game */
    THINK = CHOICE + CHOICES, WIDTH = THINK, DEPTH, BUDGET, GUESSES,
    FINALISTS, PLAYOUTS, TRUST, CHANCE,
    CHAIN,                 /* a decision chain: the first rule that fits decides. CHAIN 0: no chain */
            /* the best few lines are played on: the rival's turn and its own next one. TRUST: how much that counts, in %
                                                 CHANCE: tries a card that draws or flips this many times, and doesn't plan on with what it happened to get */
    RICH = CHAIN + 1 + 24,         /* CHAIN 2: the rules of chain.c */
    CHAIN_RULES = 160, RULE_SIZE = 20, BRAIN_SIZE = RICH + CHAIN_RULES * RULE_SIZE
};
enum { RULES = 24 };
/* what the viewer shows */
enum { STEPS = 14, WHYS = 81 };
typedef struct { unsigned char kind, a, b, zero; unsigned short card, on; } Step;     /* an action, with the cards it was about */
typedef struct {
    int total, first, guesses, ends, steps;     /* ends: 1 wins, 2 loses, 3 a draw */
    Step step[STEPS];                           /* the line it thought best after this first action */
    int worth[FACTS + 1];                       /* what each fact is worth at the end of that line. Last: the original game's points */
} Why;
extern int gFired[CHAIN_RULES];      /* how often each rule decided in this duel */
extern int gWatch, gWhyCount, gRule, gChoiceCount, gChoiceScore[128];
extern Why gWhys[WHYS];
extern const int *gBrain, *gBrains[2];
extern void Plan_Meet(const unsigned short *deck);      /* the same */
extern void Chain_Meet(const unsigned short *deck);     /* both decks, after gBrains is set */
extern void Brain_Meet(const unsigned short *deck);     /* both decks, before the duel */
extern void Brain_Facts(struct Duel *d, int p, short *facts);
extern int Brain_Phase(struct Duel *d);                 /* 0 early ... 64 middle ... 128 late */
