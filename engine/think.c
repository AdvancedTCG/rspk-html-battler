/* ---- How the true champion plans ----
 * Like plan(), but it also tries out the choices inside cards: which card to search for, to discard, whom to send out.
 * Every choice that differs is its own plan. The choices of the best plan are remembered and made when the card is really played. */
enum { PICKS = 8, MOST_WAYS = 24 };
typedef struct { short n, kind[PICKS], id[PICKS]; } Script;
static int gScripting, gPicks, gWay[PICKS], gWays[PICKS];       /* the way to take for each pick, and how many there were */
static Script gScript, gFollow, gEndScript;
static int gFollowing, gFollowAt;
static int ways_most(void) { int n = gBrain[TRUST]; return n > MOST_WAYS ? MOST_WAYS : n; }     /* TRUST: how many other ways to try for a pick */

static int pick_id(Duel *d, int p, int kind, int v)
{
    const Player *q = &d->player[p ^ (*(int *)(d->padA48 + 12) != 0)];
    return kind == ASK_DECK ? q->deck[v] : kind == ASK_DISCARD ? q->discard[v] : kind == ASK_HAND ? q->hand[v] : v;
}

static int rough(Duel *d, int p, int kind, int id)      /* a rough order of the ways, because only the first few are tried */
{
    if (kind == ASK_DECK || kind == ASK_DISCARD) return wants(d, p, id);
    if (kind == ASK_HAND) return -wants(d, p, id);
    if (kind == ASK_MY_BENCH || kind == ASK_MY_POKEMON) return d->player[p].field[id].energyCount * 10 + d->player[p].field[id].cardCount;
    return 0;
}

/* The usual choice, with the picks changed that gWay says */
static int script_choose(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    int got = choose(d, p, kind, list, n, fewest, most, out), t, i, k;
    if (most > n) most = n;
    if (got > most || got < 0 || n > 128) return got;
    for (t = 0; t < most && gPicks < PICKS; t++) {
        int at = gPicks++, way = gWay[at], usual = t < got ? pick_id(d, p, kind, out[t]) : -1, ids[MOST_WAYS], from[MOST_WAYS], worths[MOST_WAYS], m = 0;
        for (i = 0; i < n; i++) {
            int id = pick_id(d, p, kind, list[i]), w;
            if (id == usual) continue;
            for (k = 0; k < t; k++) if (out[k] == list[i]) break;
            if (k < t) continue;
            for (k = 0; k < m; k++) if (ids[k] == id) break;
            if (k < m) continue;
            w = rough(d, p, kind, id);
            if (m < MOST_WAYS) m++;
            else if (w <= worths[m - 1]) continue;
            for (k = m - 1; k > 0 && worths[k - 1] < w; k--) ids[k] = ids[k - 1], from[k] = from[k - 1], worths[k] = worths[k - 1];
            ids[k] = id, from[k] = list[i], worths[k] = w;
        }
        gWays[at] = m + (t >= fewest && t < got);          /* the last way: no more picks */
        gScript.kind[at] = kind;
        if (way > 0 && way <= m) {
            int v = from[way - 1];
            for (k = t + 1; k < got; k++) if (out[k] == v) out[k] = out[t];
            out[t] = v;
            if (t >= got) got = t + 1;
        } else if (way == m + 1 && t >= fewest) got = t;
        gScript.id[at] = t < got ? pick_id(d, p, kind, out[t]) : -1;
        gScript.n = at + 1;
        if (t >= got) break;
    }
    return got;
}

/* In the real duel: what the plan chose */
static int follow_choose(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    int got = 0, i, k, usual = choose(d, p, kind, list, n, fewest, most, out);
    s16 mine[128];
    if (most > n) most = n;
    if (n > 128) return usual;
    while (got < most && gFollowAt < gFollow.n && gFollow.kind[gFollowAt] == kind) {
        int id = gFollow.id[gFollowAt++];
        if (id < 0) break;
        for (i = 0; i < n; i++) {
            if (pick_id(d, p, kind, list[i]) != id) continue;
            for (k = 0; k < got; k++) if (mine[k] == list[i]) break;
            if (k == got) break;
        }
        if (i == n) { gFollowing = 0; return usual; }           /* the duel went another way than the plan */
        mine[got++] = list[i];
    }
    if (got < fewest || (!got && (gFollowAt == 0 || gFollow.kind[gFollowAt - 1] != kind))) { gFollowing = 0; return usual; }
    for (i = 0; i < got; i++) out[i] = mine[i];
    return got;
}

/* Who comes in after a Knock Out in the rival's turn: the table that is best for it */
static int send_out(Duel *d, int p, int kind, const s16 *list, int n, s16 *out)
{
    static Duel t;
    static See s;
    int i, best = 0, high = 0;
    for (i = 0; i < n; i++) {
        InPlay x;
        int v;
        if (list[i] < 1 || list[i] >= SLOTS || !d->player[p].field[list[i]].cardCount) return 0;
        copy(&t, d, sizeof(Duel));
        x = t.player[p].field[0], t.player[p].field[0] = t.player[p].field[list[i]], t.player[p].field[list[i]] = x;
        t.turnPlayer = p, t.turn = d->turnPlayer == p ? d->turn : d->turn + 1;
        Net_See(&t, p ^ 1, &s);
        v = -Net_Value(-1 - gBrain[USE_JUDGE], &s);
        if (!i || v > high) best = i, high = v;
    }
    out[0] = list[best];
    return 1;
}

static int net_choose(Duel *d, int p, int kind, const s16 *list, int n, int fewest, int most, s16 *out)
{
    if (d == (Duel *)0x030040E4) {
        if (gFollowing && d->turnPlayer == p) return follow_choose(d, p, kind, list, n, fewest, most, out);
        if (gBrain[TRUST] && d->turnPlayer != p && kind == ASK_SWITCH && fewest == 1 && most == 1 && n > 1 && n < 6 && send_out(d, p, kind, list, n, out)) return 1;
    } else if (gScripting && d->turnPlayer == p) return script_choose(d, p, kind, list, n, fewest, most, out);
    return choose(d, p, kind, list, n, fewest, most, out);
}

static void script_start(void) { gPicks = 0, gScript.n = 0; }
static void script_clear(void) { int i; for (i = 0; i < PICKS; i++) gWay[i] = 0, gWays[i] = 0; script_start(); }

static int gCoins;
static void count_coins(Duel *d, int event, int a, int b, int c) { if (event == 11) gCoins++; Ai_LimitCoinFlips(d, event, a, b, c); }

static Duel gFirstTable;
static int attack_value(Duel *d, int p, u32 seed, const u8 *a, Script *script)
{
    static Duel t;
    int k, sum = 0, tries = 1;
    for (k = 0; k < tries; k++) {
        copy(&t, d, sizeof(Duel));
        ready_copy(&t, seed + k * 7919 + 1);
        t.show = (void *)count_coins, gCoins = 0;
        script_start();
        Duel_DoAction(&t, a[0] | a[1] << 8 | a[2] << 16);
        if (!k) { if (script) *script = gScript; if (gCoins) tries = 3; if (gBrain[FINALISTS]) copy(&gFirstTable, &t, sizeof(Duel)); }
        sum += t.winner >= 0 ? (t.winner == p ? 30000 : -30000) : __wrap_Ai_ScorePosition(&t, p);
    }
    return sum / tries + (a[0] == 6);
}

/* ---- Playing on: the rival's turn, the next own turn, and so on ----
 * FINALISTS: how many of the best first actions are played on, + 100 for each 10% that it counts (0 = all of it)
 * PLAYOUTS: how often each, + 100 for each turn (0 = two turns) */
static Duel gTable;                 /* the table after the end of the turn that gTableNext is about */
static Duel roll, step_try, step_best;

static int end_value(Duel *d, int q)          /* the table if q ends the turn now */
{
    static Duel t;
    copy(&t, d, sizeof(Duel));
    Duel_DoAction(&t, 9);
    return t.winner >= 0 ? (t.winner == q ? 30000 : -30000) : __wrap_Ai_ScorePosition(&t, q);
}

/* Can q win this turn with an attack, if need be after an Energy and a retreat? Then that is what happens. Only looked at when 1 or 2 Prizes are left */
static Duel win_try[3];
static int win_with(Duel *d, int q, int deep)
{
    u8 list[484];
    int n = Duel_ListActions(d, list), i, k;
    Duel *t = &win_try[deep];
    for (i = n - 1; i >= 0; i--) {
        const u8 *a = list + i * 3;
        if (a[0] != 6 && a[0] != 4 && (a[0] != 2 || deep)) continue;
        if (a[0] == 4 && deep > 1) continue;
        for (k = 0; k < i; k++) if (same(&d->player[q], a, list + k * 3)) break;
        if (k < i) continue;
        copy(t, d, sizeof(Duel));
        Duel_DoAction(t, a[0] | a[1] << 8 | a[2] << 16);
        if (t->winner == q) return 1;
        if (a[0] != 6 && t->winner < 0 && t->turnPlayer == q && win_with(t, q, a[0] == 4 ? 2 : 1)) return 1;
    }
    return 0;
}

static void net_turn(Duel *d)       /* a quick but sensible turn: takes whatever improves its table most, then the best attack */
{
    int q = d->turnPlayer, n, i, k, high, now, step;
    u8 list[484], act[4] = {9};
    if (d->winner >= 0) return;
    if (gBrain[CHAIN + 6] > 1 && d->player[q].prizesLeft <= 2 && win_with(d, q, 0)) { d->winner = q; return; }
    now = end_value(d, q);
    for (step = 0; step < 14; step++) {
        int found = 0;
        high = now + 15;
        n = Duel_ListActions(d, list);
        for (i = 0; i < n; i++) {
            const u8 *a = list + i * 3;
            int v;
            if (a[0] == 6 || a[0] == 7 || a[0] == 9) continue;
            for (k = 0; k < i; k++) if (same(&d->player[q], a, list + k * 3)) break;
            if (k < i) continue;
            copy(&step_try, d, sizeof(Duel));
            Duel_DoAction(&step_try, a[0] | a[1] << 8 | a[2] << 16);
            if (step_try.winner >= 0) { if (step_try.winner == q) { copy(d, &step_try, sizeof(Duel)); return; } continue; }
            if (step_try.turnPlayer != q) continue;
            v = end_value(&step_try, q);
            if (v > high) high = v, found = 1, copy(&step_best, &step_try, sizeof(Duel));
        }
        if (!found) break;
        copy(d, &step_best, sizeof(Duel)), now = high;
    }
    n = Duel_ListActions(d, list), high = now - 1;
    for (i = 0; i < n; i++) {
        const u8 *a = list + i * 3;
        int v;
        if (a[0] != 6) continue;
        copy(&step_try, d, sizeof(Duel));
        Duel_DoAction(&step_try, a[0] | a[1] << 8 | a[2] << 16);
        v = step_try.winner >= 0 ? (step_try.winner == q ? 30000 : -30000) : __wrap_Ai_ScorePosition(&step_try, q);
        if (v > high) high = v, act[0] = a[0], act[1] = a[1], act[2] = a[2];
    }
    Duel_DoAction(d, act[0] | act[1] << 8 | act[2] << 16);
}

static void mix_hidden(Duel *d, int p, u32 seed)        /* another guess at what p can't see */
{
    Player *q = &d->player[p ^ 1];
    int n = q->deckCount, h = q->handCount, i;
    static u16 pool[140];
    static Player x;
    for (i = 0; i < n; i++) pool[i] = q->deck[i];
    for (i = 0; i < h; i++) pool[n + i] = q->hand[i];
    for (i = n + h - 1; i > 0; i--) {
        int k; u16 c;
        seed = seed * 1103515245u + 12345, k = (seed >> 12) % (i + 1);
        c = pool[i], pool[i] = pool[k], pool[k] = c;
    }
    for (i = 0; i < n; i++) q->deck[i] = pool[i];
    for (i = 0; i < h; i++) q->hand[i] = pool[n + i];
    shuffle(&d->player[p], seed ^ 0x5bd1e995);
}

/* The best whole turns found so far, each with the table that it leads to */
enum { POOL = 24 };
typedef struct { int score, one; Script script; } Line;
static Line pool[POOL];
static Duel pool_table[POOL];
static u32 pool_hash[POOL];
static int pooled;
static Script best_script[FIRSTS + 1];
static u32 table(const Duel *d);

static void keep_line(int score, int one, const Script *script, const Duel *t)
{
    int most = least(gBrain[FINALISTS] % 100, POOL), i;
    u32 h = table(t);
    for (i = 0; i < pooled; i++) if (pool_hash[i] == h) { if (score <= pool[i].score) return; break; }
    if (i == pooled) {
        if (pooled < most) pooled++;
        else { int k; for (i = 0, k = 1; k < pooled; k++) if (pool[k].score < pool[i].score) i = k; if (pool[i].score >= score) return; }
    }
    pool[i].score = score, pool[i].one = one, pool[i].script = *script, pool_hash[i] = h;
    copy(&pool_table[i], t, sizeof(Duel));
}

static void look_ahead(int p, u32 seed, int *best, int firsts)
{
    int part = gBrain[FINALISTS] / 100 * 10, tries = gBrain[PLAYOUTS] % 100, turns = gBrain[PLAYOUTS] / 100 % 100, alone = gBrain[PLAYOUTS] / 10000, i, k, n = 0, t, top = -3000000, high = -3000000, good = -1;
    if (!part) part = 100;
    if (!turns) turns = 2;
    for (i = 0; i < pooled; i++) if (pool[i].score > top) top = pool[i].score;
    if (top >= 29000) return;
    for (i = 0; i < pooled; i++) n += pool[i].score > top - 1000;
    if (n < 2) return;
    for (i = 0; i < pooled; i++) {
        int sum = 0, still, change;
        if (pool[i].score <= top - 1000) continue;
        if (pool_table[i].winner >= 0) { if (pool[i].score > high) high = pool[i].score, good = i; continue; }
        still = __wrap_Ai_ScorePosition(&pool_table[i], p);
        for (k = 0; k < tries; k++) {
            copy(&roll, &pool_table[i], sizeof(Duel));
            ready_copy(&roll, seed + 7919 * k + 1);
            mix_hidden(&roll, p, seed + 104729 * k + 1);        /* the same guesses for every line */
            for (t = 0; t < turns && roll.winner < 0; t++)
                if (alone && roll.turnPlayer != p) Duel_DoAction(&roll, 9);         /* only its own turns: what does this table grow into? */
                else net_turn(&roll);
            sum += roll.winner >= 0 ? (roll.winner == p ? 1000000 : roll.winner == (p ^ 1) ? 0 : 500000) : Net_Chance(roll.turnPlayer == p ? -__wrap_Ai_ScorePosition(&roll, p ^ 1) : __wrap_Ai_ScorePosition(&roll, p));
        }
        change = Net_Points(sum / tries) - still;       /* what playing on adds to the first look at the same table */
        if (change > 5000) change = 5000;
        if (change < -5000) change = -5000;
        pool[i].score += change * part / 100;
        if (pool[i].score > high) high = pool[i].score, good = i;
    }
    for (i = 0; i <= firsts; i++) if (best[i] >= high) best[i] = high - 5;
    best[pool[good].one] = high;
    best_script[pool[good].one] = pool[good].script;
}

/* How good the best end of this turn is: every attack is really played, more often if it flips coins */
static int turn_end(Duel *d, int p, u32 seed, u8 *act)
{
    u8 list[484];
    int n, i, k, way, best = -2000000, was = gScripting;
    if (gBrain[USE_JUDGE] >= 0) return Ai_BestTurnEnd(d, p, seed, act);
    n = Duel_ListActions(d, list);
    gScripting = ways_most() > 0;
    for (i = 0; i < n; i++) {
        const u8 *a = list + i * 3;
        Script s;
        int v;
        if (a[0] != 6 && a[0] != 9) continue;
        script_clear();
        v = attack_value(d, p, seed, a, &s);
        if (v > best) { if (gBrain[FINALISTS]) copy(&gTable, &gFirstTable, sizeof(Duel)); best = v; gEndScript = s; if (act) act[0] = a[0], act[1] = a[1], act[2] = a[2]; }
        if (a[0] == 6 && gScripting) for (k = 0; k < 2 && k < gPicks; k++) {
            int most = least(gWays[k], ways_most()), good = 0;
            for (way = 1; way <= most; way++) {
                int u;
                gWay[k] = way;
                u = attack_value(d, p, seed, a, &s);
                if (u > v) v = u, good = way;
                if (u > best) { if (gBrain[FINALISTS]) copy(&gTable, &gFirstTable, sizeof(Duel)); best = u; gEndScript = s; if (act) act[0] = a[0], act[1] = a[1], act[2] = a[2]; }
            }
            gWay[k] = good;
        }
    }
    script_clear();
    gScripting = was;
    return best;
}

/* For the viewer: the attack that ends each line, and what the network thinks of the table then */
static void explain_net(int p, const int *best, int firsts)
{
    int i;
    for (i = 0; i <= firsts; i++) {
        Why *y = &gWhys[i];
        if (best[i] < -2000000) continue;
        if (last[i][0] != 255 && y->steps < STEPS) y->step[y->steps++] = step_of(&ends[i], last[i]);
        y->ends = best[i] >= 29000 ? 1 : best[i] <= -29000 ? 2 : 0;
        y->guesses++;
    }
}

/* An Energy for the Active Pokemon can look useless when it is only there to pay for the retreat, and an Energy on the Bench when that Pokemon then
 * comes in and attacks. So the plan is ranked by the best table after the retreat too. The sixth number after CHAIN turns this on */
static int behind(int p, u32 seed, const u8 *act, int value)
{
    static Duel t;
    u8 list[484];
    int n, i, was = value;
    if (!gBrain[CHAIN + 6] || gBrain[CHAIN] || act[0] != 2) return value;
    n = Duel_ListActions(&trial, list);
    for (i = 0; i < n; i++) {
        const u8 *a = list + i * 3;
        int v;
        if (a[0] != 4 || (act[2] && a[1] != act[2])) continue;
        copy(&t, &trial, sizeof(Duel));
        Duel_DoAction(&t, a[0] | a[1] << 8 | a[2] << 16);
        if (t.winner >= 0 || t.turnPlayer != p) continue;
        v = turn_end(&t, p, seed, 0);
        if (v > value) value = v;
    }
    return value > was ? value - 1 : was;
}

static Script first_script[2][WIDEST];

/* One guess at the hidden cards. Adds the value of every first action to total */
static void think(const Duel *now, int p, u32 seed, const u8 *first, int firsts, int *total)
{
    int width = least(gBrain[WIDTH], WIDEST), left = gBrain[BUDGET], depth, n = 1, i, j, k, a, from = 0, best[FIRSTS + 1], most = ways_most();
    u8 list[484];

    copy(HIDDEN, now, sizeof(Duel));
    ready_copy(HIDDEN, 1);
    Ai_ShuffleHidden(seed * 0x85EBCA77u + 1);
    copy(&plans[0][0], HIDDEN, sizeof(Duel));
    for (i = 0; i < SEEN; i++) seen[i] = 0;
    about[0][0].first = -1, about[0][0].steps = 0;
    if (gWatch) for (i = 0; i <= firsts; i++) gWhys[i].steps = 0;
    for (i = 0; i <= firsts; i++) best[i] = -3000000;
    best[firsts] = turn_end(&plans[0][0], p, seed, last[firsts]);
    best_script[firsts] = gEndScript;
    copy(&ends[firsts], &plans[0][0], sizeof(Duel));
    pooled = 0;
    if (gBrain[FINALISTS]) keep_line(best[firsts], firsts, &gEndScript, &gTable);
    for (depth = 0; depth < gBrain[DEPTH] && n && left > 0; depth++, from ^= 1) {
        int next = 0;
        for (i = 0; i < n && left > 0; i++) {
            Duel *d = &plans[from][i];
            int count = Duel_ListActions(d, list);
            for (a = 0; a < count && left > 0; a++) {
                const u8 *act = list + a * 3;
                int one, way = 0, pick = 0, high = -3000000, good = 0, ways[PICKS] = {0}, picks = 0;
                if (act[0] == 6 || act[0] == 7 || act[0] == 9) continue;
                for (k = 0; k < a; k++) if (same(&d->player[p], act, list + k * 3)) break;
                if (k < a) continue;
                if (depth) one = about[from][i].first;
                else {
                    for (one = 0; one < firsts; one++) if (act[0] == first[one * 3] && act[1] == first[one * 3 + 1] && act[2] == first[one * 3 + 2]) break;
                    if (one == firsts) continue;
                }
                for (;;) {          /* the usual choices first, then every other way for the first pick, then for the next with the best first, ... */
                    int value, go = 0;
                    u8 end[4] = {9};
                    u32 h;
                    Script script;
                    copy(&trial, d, sizeof(Duel));
                    ready_copy(&trial, seed);
                    script_clear();
                    for (k = 0; k < PICKS; k++) gWay[k] = ways[k];
                    gScripting = most > 0;
                    Duel_DoAction(&trial, act[0] | act[1] << 8 | act[2] << 16);
                    gScripting = 0;
                    script = gScript;
                    if (!way) for (picks = gPicks, k = 0; k < PICKS; k++) if (k >= pick) gWays[k] = least(gWays[k], most);
                    { static int kept_ways[PICKS]; if (!way) for (k = 0; k < PICKS; k++) kept_ways[k] = gWays[k];
                    if (trial.winner >= 0 || trial.turnPlayer != p) value = trial.winner >= 0 ? (trial.winner == p ? 1000000 : -1000000) : __wrap_Ai_ScorePosition(&trial, p);
                    else {
                        h = table(&trial);
                        for (k = h % SEEN; seen[k] && seen[k] != h; k = (k + 1) % SEEN);
                        if (seen[k] && (depth || way)) goto another;
                        if (left < SEEN - 100) seen[k] = h;
                        value = turn_end(&trial, p, seed, end), go = 1;
                    }
                    if (way) left -= left > 1; else left--;
                    if (value > high) high = value, good = way;
                    if (gBrain[FINALISTS]) keep_line(value, one, depth ? &first_script[from][i] : &script, go ? &gTable : &trial);
                    if (value > best[one]) {
                        best[one] = value;
                        best_script[one] = depth ? first_script[from][i] : script;
                        if (gWatch) {
                            Why *y = &gWhys[one];
                            copy(&ends[one], &trial, sizeof(Duel)), last[one][0] = go ? end[0] : 255, last[one][1] = end[1], last[one][2] = end[2];
                            for (k = 0; k < about[from][i].steps; k++) y->step[k] = about[from][i].step[k];
                            y->steps = k;
                            if (k < STEPS) y->step[y->steps++] = step_of(d, act);
                        }
                    }
                    if (go) {
                        value = behind(p, seed, act, value);
                        for (k = next; k > 0 && about[from ^ 1][k - 1].score < value; k--);
                        if (k < width) {
                            if (next < width) next++;
                            for (j = next - 1; j > k; j--) copy(&plans[from ^ 1][j], &plans[from ^ 1][j - 1], sizeof(Duel)), about[from ^ 1][j] = about[from ^ 1][j - 1], first_script[from ^ 1][j] = first_script[from ^ 1][j - 1];
                            copy(&plans[from ^ 1][k], &trial, sizeof(Duel));
                            about[from ^ 1][k].score = value, about[from ^ 1][k].first = one;
                            first_script[from ^ 1][k] = depth ? first_script[from][i] : script;
                            if (gWatch) {
                                Plan *q = &about[from ^ 1][k];
                                for (j = 0; j < about[from][i].steps; j++) q->step[j] = about[from][i].step[j];
                                q->steps = j;
                                if (j < STEPS) q->step[q->steps++] = step_of(d, act);
                            }
                        }
                    }
                another:
                    if (!most) break;
                    way++;
                    while (pick < picks && pick < 3 && way > kept_ways[pick]) ways[pick] = good, pick++, way = 1, good = 0;
                    if (pick >= picks || pick >= 3) break;
                    ways[pick] = way;
                    }
                }
            }
        }
        n = next;
    }
    if (gBrain[FINALISTS]) look_ahead(p, seed, best, firsts);
    if (gWatch) explain_net(p, best, firsts);
    for (i = 0; i <= firsts; i++) total[i] += best[i] / gBrain[GUESSES];
}

static int decide(int best, int firsts)        /* remember the choices that go with the action */
{
    gFollow = best_script[best], gFollowAt = 0, gFollowing = ways_most() > 0;
    return best;
}
