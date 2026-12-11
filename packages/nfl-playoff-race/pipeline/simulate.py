"""Monte Carlo simulation of the rest of the NFL season, through the playoff bracket and the draft order.

Reads:  <raw>/nv_games.parquet   (nflverse-data `schedules` release, CC BY 4.0)
        <raw>/teams.csv          (nflverse-data `teams` release, CC BY 4.0)
Writes, every row stamped with built_at ($BUILT_AT, the run's start in UTC):
        <out>/team_odds.parquet     one row per team: record, rating, odds (playoffs, division, #1 seed, conference,
                                    Super Bowl, first pick, top-five pick), fate flags
        <out>/seed_odds.parquet     one row per team and seed 1-7 (and 0 = missed)
        <out>/game_swings.parquet   one row per remaining game and team: odds if home wins / if away wins
        <out>/week_games.parquet    one row per unplayed game of the next week (slot 1-16), the games sim_picks holds
        <out>/sim_picks.parquet     one row per simulated season: the next week's results g01..g16 (1 home won, 0 away
                                    won, null past the week's games) and per team o_<TEAM> = stage*8 + seed and
                                    d_<TEAM> = draft position, so a reader's picks filter the stored seasons
        <out>/team_history.parquet  one row per team and completed week: the odds as they stood after that week
        <out>/sim_meta.json         seed, number of simulations, week the data runs through

Method (also in README "How the odds are made"):
  1. Ratings: ridge regression of each game's home margin on team ratings plus a home-field term (neutral sites get
     none), penalty LAMBDA. Each simulated season draws its ratings from the regression's posterior.
  2. Win probability of a game: Phi((hfa + r_home - r_away) / SIGMA). No ties simulated.
  3. Standings, division winners and seeds 1-7 per conference with the NFL's tiebreakers (head-to-head, division
     record, common games, conference record, strength of victory, strength of schedule, then a coin flip; the
     point-based steps are skipped).
  4. Playoffs: wild card 2v7, 3v6, 4v5 at the higher seed; the 1 seed has the bye; the divisional round reseeds, the
     1 seed hosting the lowest seed left; the conference final at the higher seed; the Super Bowl on a neutral field.
     Every game uses that season's drawn ratings. Stage: 0 missed, 1 lost wild card, 2 lost divisional, 3 lost
     conference final, 4 lost Super Bowl, 5 champion.
  5. Draft order: the 18 non-playoff teams pick 1-18, worst record first, ties by lower strength of schedule, then a
     coin flip (the division and conference draft tiebreaks are not modelled); playoff teams pick 19-32 by the round
     they went out in, then record and strength of schedule.
  6. Fate: FATE_SIMS seasons per team where it wins (or loses) every remaining game; simulation-based, not a proof.
  7. History: for each completed week, the ratings are refitted on the games through it and HIST_SIMS seasons are
     played from there.

Run: python3 -I pipeline/simulate.py /tmp/raw /tmp/shaped
"""
import json
import math
import os
import sys
import time
from multiprocessing import Pool

import duckdb
import numpy as np
import pandas as pd

SEASON = 2026
SEED = 20261211
N_SIMS = int(os.environ.get("N_SIMS", 100000))
FATE_SIMS = int(os.environ.get("FATE_SIMS", 4000))
HIST_SIMS = int(os.environ.get("HIST_SIMS", 20000))
SLOTS = 16  # most games in one week
LAMBDA = 5.0
SIGMA = 13.5
BUILT_AT = pd.Timestamp(os.environ.get("BUILT_AT") or pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))

RAW, OUT = sys.argv[1], sys.argv[2]

con = duckdb.connect()
teams_df = con.execute(f"""
  select t.team_abbr, t.team_name, t.team_nick, t.team_conf, t.team_division, t.team_color, t.team_color2
  from read_csv('{RAW}/teams.csv') t
  where t.team_abbr in (select home_team from '{RAW}/nv_games.parquet' where season = {SEASON})
  order by 1""").fetchall()
TEAMS = [r[0] for r in teams_df]
assert len(TEAMS) == 32, len(TEAMS)
TI = {t: i for i, t in enumerate(TEAMS)}
CONF = [r[3] for r in teams_df]
DIV = [r[4] for r in teams_df]
DIVS = sorted(set(DIV))

g = con.execute(f"""
  select game_id, week, gameday, away_team, home_team, away_score, home_score, location, result
  from '{RAW}/nv_games.parquet' where season = {SEASON} and game_type = 'REG' order by gameday, game_id""").fetchall()
NG = len(g)
assert 250 <= NG <= 300, NG
G_ID = [r[0] for r in g]
G_WEEK = np.array([r[1] for r in g])
G_AWAY = np.array([TI[r[3]] for r in g])
G_HOME = np.array([TI[r[4]] for r in g])
G_NEUTRAL = np.array([r[7] == "Neutral" for r in g])
PLAYED = np.array([r[8] is not None for r in g])
# home result: 1 win, 0.5 tie, 0 loss
G_RES = np.array([(0.5 if r[8] == 0 else (1.0 if r[8] > 0 else 0.0)) if r[8] is not None else np.nan for r in g])
G_MARGIN = np.array([r[8] if r[8] is not None else np.nan for r in g], dtype=float)
assert PLAYED.any(), "no 2026 result yet"
REM = np.where(~PLAYED)[0]
assert len(REM) > 0, "the regular season is over: nothing left to simulate"
NEXT_WEEK = int(G_WEEK[REM].min())
THROUGH_WEEK = NEXT_WEEK - 1  # the last week with every game played
EXTRA_PLAYED = int((PLAYED & (G_WEEK == NEXT_WEEK)).sum())  # e.g. Thursday's game of the next week
WEEK_REM = [gi for gi in REM if G_WEEK[gi] == NEXT_WEEK]  # in gameday, game_id order
assert 1 <= len(WEEK_REM) <= SLOTS, len(WEEK_REM)

same_div = np.array([DIV[a] == DIV[b] for a, b in zip(G_HOME, G_AWAY)])
same_conf = np.array([CONF[a] == CONF[b] for a, b in zip(G_HOME, G_AWAY)])
team_games = [np.where((G_HOME == t) | (G_AWAY == t))[0] for t in range(32)]
opps = [set(np.where(G_HOME == t, G_AWAY, G_HOME)[team_games[t]].tolist()) for t in range(32)]


def fit(known):
    """Ridge ratings from the games in `known`: (beta[33], cov)."""
    P = np.where(known)[0]
    X = np.zeros((len(P), 33))
    for k, gi in enumerate(P):
        X[k, G_HOME[gi]] += 1
        X[k, G_AWAY[gi]] -= 1
        X[k, 32] = 0.0 if G_NEUTRAL[gi] else 1.0
    pen = np.eye(33) * LAMBDA
    pen[32, 32] = 1e-3 if len(P) < 40 else 0.0  # a week or two of games barely pins the home edge
    A = X.T @ X + pen
    A[:32, :32] += 1e-6
    beta = np.linalg.solve(A, X.T @ G_MARGIN[P])
    return beta, np.linalg.inv(A) * SIGMA ** 2


def ncdf(x):
    """Standard normal CDF, vectorised (Abramowitz-Stegun 7.1.26, error under 2e-7)."""
    x = np.asarray(x, dtype=float)
    z = np.abs(x) / math.sqrt(2)
    t = 1 / (1 + 0.3275911 * z)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-z * z)
    return 0.5 * (1 + np.sign(x) * y)


def pct(w, n):
    return w / n if n else 0.0


class Season:
    def __init__(self, res):
        self.res = res
        hw = res
        aw = 1 - res
        self.w = np.bincount(G_HOME, hw, 32) + np.bincount(G_AWAY, aw, 32)
        self.n = np.bincount(G_HOME, None, 32) + np.bincount(G_AWAY, None, 32)
        self.pct = self.w / self.n
        dm = same_div
        self.dw = np.bincount(G_HOME[dm], hw[dm], 32) + np.bincount(G_AWAY[dm], aw[dm], 32)
        self.dn = np.bincount(G_HOME[dm], None, 32) + np.bincount(G_AWAY[dm], None, 32)
        cm = same_conf
        self.cw = np.bincount(G_HOME[cm], hw[cm], 32) + np.bincount(G_AWAY[cm], aw[cm], 32)
        self.cn = np.bincount(G_HOME[cm], None, 32) + np.bincount(G_AWAY[cm], None, 32)
        self._sov = None

    def rec_vs(self, t, others):
        w = n = 0.0
        for gi in team_games[t]:
            h, a = G_HOME[gi], G_AWAY[gi]
            o = a if h == t else h
            if o in others:
                n += 1
                w += self.res[gi] if h == t else 1 - self.res[gi]
        return w, n

    def sov_sos(self, t):
        if self._sov is None:
            self._sov = {}
        if t not in self._sov:
            beat = []
            played = []
            for gi in team_games[t]:
                h, a = G_HOME[gi], G_AWAY[gi]
                o = a if h == t else h
                r = self.res[gi] if h == t else 1 - self.res[gi]
                played.append(o)
                if r > 0:
                    beat.append((o, r))
            bw = sum(self.w[o] * r for o, r in beat)
            bn = sum(self.n[o] * r for o, r in beat)
            sw = sum(self.w[o] for o in played)
            sn = sum(self.n[o] for o in played)
            self._sov[t] = (pct(bw, bn), pct(sw, sn))
        return self._sov[t]


def pick_best(s, tied, division, rng):
    """Return the team that wins the tiebreak among `tied` (all equal win pct)."""
    tied = list(tied)
    if len(tied) == 1:
        return tied[0]
    steps = []
    if division:
        steps = ["h2h", "div", "common", "conf", "sov", "sos"]
    else:
        steps = ["h2h", "conf", "common", "sov", "sos"]
    for step in steps:
        if step == "h2h":
            if division or len(tied) == 2:
                vals = {}
                for t in tied:
                    w, n = s.rec_vs(t, set(tied) - {t})
                    vals[t] = pct(w, n) if n else None
                if len(tied) == 2 and any(v is None for v in vals.values()):
                    continue
                if division and len(tied) > 2:
                    # combined head-to-head among all tied clubs
                    vals = {t: (v if v is not None else 0.5) for t, v in vals.items()}
            else:
                # 3+ wild-card clubs: only a sweep counts
                best = None
                for t in tied:
                    beat_all = all(_beat(s, t, o) == "swept" for o in tied if o != t)
                    if beat_all:
                        best = t
                if best is not None:
                    return best
                losers = [t for t in tied if all(_beat(s, o, t) == "swept" for o in tied if o != t)]
                if losers and len(losers) < len(tied):
                    return pick_best(s, [t for t in tied if t not in losers], division, rng)
                continue
        elif step == "div":
            vals = {t: pct(s.dw[t], s.dn[t]) for t in tied}
        elif step == "conf":
            vals = {t: pct(s.cw[t], s.cn[t]) for t in tied}
        elif step == "common":
            common = set.intersection(*[opps[t] for t in tied]) - set(tied)
            recs = {t: s.rec_vs(t, common) for t in tied}
            if not division and any(n < 4 for _, n in recs.values()):
                continue
            if not common:
                continue
            vals = {t: pct(*recs[t]) for t in tied}
        elif step == "sov":
            vals = {t: s.sov_sos(t)[0] for t in tied}
        elif step == "sos":
            vals = {t: s.sov_sos(t)[1] for t in tied}
        top = max(vals.values())
        keep = [t for t in tied if abs(vals[t] - top) < 1e-9]
        if len(keep) == 1:
            return keep[0]
        if len(keep) < len(tied):
            return pick_best(s, keep, division, rng)
    return tied[rng.integers(len(tied))]


def _beat(s, t, o):
    w, n = s.rec_vs(t, {o})
    if n == 0:
        return "none"
    return "swept" if w == n else "no"


def order(s, teams, division, rng, wildcard_div_reduce=False):
    """Order teams best to worst by win pct then tiebreakers."""
    remaining = list(teams)
    out = []
    while remaining:
        top = max(s.pct[t] for t in remaining)
        tied = [t for t in remaining if abs(s.pct[t] - top) < 1e-9]
        if wildcard_div_reduce and len(tied) > 1:
            # only the best club of each division takes part
            reps = []
            for d in set(DIV[t] for t in tied):
                dt = [t for t in tied if DIV[t] == d]
                reps.append(pick_best(s, dt, True, rng) if len(dt) > 1 else dt[0])
            best = pick_best(s, reps, False, rng) if len(reps) > 1 else reps[0]
        else:
            best = pick_best(s, tied, division, rng)
        out.append(best)
        remaining.remove(best)
    return out


def seeds(s, rng):
    """Return array seed[team] in 1..7, 0 = out; and div winner flags."""
    seed = np.zeros(32, dtype=int)
    divwin = np.zeros(32, dtype=bool)
    for conf in ("AFC", "NFC"):
        winners = []
        for d in DIVS:
            if not d.startswith(conf):
                continue
            dt = [t for t in range(32) if DIV[t] == d]
            w = order(s, dt, True, rng)[0]
            winners.append(w)
            divwin[w] = True
        ow = order(s, winners, False, rng, wildcard_div_reduce=False)
        for i, t in enumerate(ow):
            seed[t] = i + 1
        rest = [t for t in range(32) if CONF[t] == conf and not divwin[t]]
        # the best remaining club in each division must be ranked before its division-mates
        wc = order(s, rest, False, rng, wildcard_div_reduce=True)
        for i, t in enumerate(wc[:3]):
            seed[t] = 5 + i
    return seed, divwin




def sim_outcomes(rng, n, known, beta, cov, force=None):
    """n x NG matrix of home results, and each season's drawn ratings (n x 32) and home edge (n)."""
    rem = np.where(~known)[0]
    out = np.tile(np.where(known, np.nan_to_num(G_RES), 0.0), (n, 1))
    draws = rng.multivariate_normal(beta, cov, size=n)
    r = draws[:, :32] - draws[:, :32].mean(axis=1, keepdims=True)
    h = draws[:, 32]
    diff = r[:, G_HOME[rem]] - r[:, G_AWAY[rem]] + np.where(G_NEUTRAL[rem], 0.0, 1.0) * h[:, None]
    p = ncdf(diff / SIGMA)
    if force is not None:
        team, win, coin_share = force
        p[: int(n * coin_share)] = 0.5
        hm = G_HOME[rem] == team
        aw = G_AWAY[rem] == team
        p[:, hm] = 1.0 if win else 0.0
        p[:, aw] = 0.0 if win else 1.0
    out[:, rem] = (rng.random((n, len(rem))) < p).astype(float)
    return out, r, h


def play(rng, r, h, home, away, neutral=False):
    p = ncdf((r[home] - r[away] + (0.0 if neutral else h)) / SIGMA)
    return home if rng.random() < p else away


def bracket(seed, r, h, rng):
    """Stage per team: 0 missed, 1 lost wild card, 2 lost divisional, 3 lost conference, 4 lost Super Bowl, 5 won."""
    stage = (seed > 0).astype(np.int8)
    champ = {}
    for conf in ("AFC", "NFC"):
        by = {int(seed[t]): t for t in range(32) if CONF[t] == conf and seed[t] > 0}
        stage[by[1]] = 2
        alive = [1]
        for a, b in ((2, 7), (3, 6), (4, 5)):
            w = play(rng, r, h, by[a], by[b])
            stage[w] = 2
            alive.append(a if w == by[a] else b)
        alive.sort()
        nxt = []
        for a, b in ((alive[0], alive[3]), (alive[1], alive[2])):
            w = play(rng, r, h, by[a], by[b])
            stage[w] = 3
            nxt.append(a if w == by[a] else b)
        a, b = sorted(nxt)
        w = play(rng, r, h, by[a], by[b])
        stage[w] = 4
        champ[conf] = w
    w = play(rng, r, h, champ["AFC"], champ["NFC"], neutral=True)
    stage[w] = 5
    return stage


def draft(s, seed, stage, rng):
    """Draft position 1-32 per team."""
    opp_w = np.bincount(G_HOME, s.w[G_AWAY], 32) + np.bincount(G_AWAY, s.w[G_HOME], 32)
    opp_n = np.bincount(G_HOME, s.n[G_AWAY], 32) + np.bincount(G_AWAY, s.n[G_HOME], 32)
    sos = opp_w / opp_n
    coin = rng.random(32)
    # playoff teams after non-playoff teams; within each, by round reached, then record, then schedule, then a coin
    order_ = np.lexsort((coin, sos, s.pct, stage, seed > 0))
    pos = np.empty(32, dtype=np.int8)
    pos[order_] = np.arange(1, 33)
    return pos


def run_block(args):
    seed_val, n, known, beta, cov, force, full = args
    rng = np.random.default_rng(seed_val)
    outs, r, h = sim_outcomes(rng, n, known, beta, cov, force)
    seeds_all = np.zeros((n, 32), dtype=np.int8)
    stage_all = np.zeros((n, 32), dtype=np.int8)
    draft_all = np.zeros((n, 32), dtype=np.int8)
    for k in range(n):
        s = Season(outs[k])
        sd, _ = seeds(s, rng)
        seeds_all[k] = sd
        if full:
            st = bracket(sd, r[k], h[k], rng)
            stage_all[k] = st
            draft_all[k] = draft(s, sd, st, rng)
    rem = np.where(~known)[0]
    return outs[:, rem].astype(np.int8), seeds_all, stage_all, draft_all


def blocks(pool, seqs, n, known, beta, cov, force=None, full=True):
    per = -(-n // len(seqs))
    res = pool.map(run_block, [(sq, per, known, beta, cov, force, full) for sq in seqs])
    return [np.vstack([b[i] for b in res])[:n] for i in range(4)]


def record(known):
    w = np.zeros(32); l = np.zeros(32); tie = np.zeros(32)
    for gi in np.where(known)[0]:
        hm, aw, r = G_HOME[gi], G_AWAY[gi], G_RES[gi]
        if r == 1: w[hm] += 1; l[aw] += 1
        elif r == 0: w[aw] += 1; l[hm] += 1
        else: tie[hm] += 1; tie[aw] += 1
    return w, l, tie


def stamp(df):
    df["built_at"] = BUILT_AT
    return df


def main():
    t0 = time.time()
    procs = 3
    ss = np.random.SeedSequence(SEED)
    child = ss.spawn(procs + 64 + 18 * procs)
    beta, cov = fit(PLAYED)
    RATING = beta[:32] - beta[:32].mean()
    HFA = float(beta[32])
    with Pool(procs) as pool:
        rem_out, seed_m, stage_m, draft_m = blocks(pool, child[:procs], N_SIMS, PLAYED, beta, cov)
        n = len(seed_m)
        print(f"main sims {n} in {time.time()-t0:.0f}s", flush=True)

        tasks = []
        for t in range(32):
            tasks.append((child[procs + t], FATE_SIMS, PLAYED, beta, cov, (t, 1, 0.5), False))
            tasks.append((child[procs + 32 + t], FATE_SIMS, PLAYED, beta, cov, (t, 0, 0.5), False))
        fate = pool.map(run_block, tasks)
        print(f"fate sims in {time.time()-t0:.0f}s", flush=True)

        hist_rows = []
        for wk in range(1, THROUGH_WEEK + 1):
            known = PLAYED & (G_WEEK <= wk)
            b, c = fit(known)
            seqs = child[procs + 64 + (wk - 1) * procs: procs + 64 + wk * procs]
            _, hs, hst, hd = blocks(pool, seqs, HIST_SIMS, known, b, c)
            w, l, tie = record(known)
            for t in range(32):
                hist_rows.append(dict(
                    as_of_week=wk, team=TEAMS[t], wins=int(w[t]), losses=int(l[t]), ties=int(tie[t]),
                    p_playoffs=float((hs[:, t] > 0).mean()), p_division=float(((hs[:, t] >= 1) & (hs[:, t] <= 4)).mean()),
                    p_bye=float((hs[:, t] == 1).mean()), p_conference=float((hst[:, t] >= 4).mean()),
                    p_super_bowl=float((hst[:, t] == 5).mean()), p_first_pick=float((hd[:, t] == 1).mean()),
                    p_top5_pick=float((hd[:, t] <= 5).mean()), sims=int(len(hs))))
        print(f"history through week {THROUGH_WEEK} in {time.time()-t0:.0f}s", flush=True)

    playoff = seed_m > 0
    bye = seed_m == 1
    divw = (seed_m >= 1) & (seed_m <= 4)
    names = {r[0]: r for r in teams_df}
    w, l, tie = record(PLAYED)
    pf = np.zeros(32); pa = np.zeros(32)
    for gi in np.where(PLAYED)[0]:
        hs_, as_ = g[gi][6], g[gi][5]
        pf[G_HOME[gi]] += hs_; pa[G_HOME[gi]] += as_
        pf[G_AWAY[gi]] += as_; pa[G_AWAY[gi]] += hs_
    remaining_n = np.array([int((~PLAYED[team_games[t]]).sum()) for t in range(32)])
    rem_home = G_HOME[REM]; rem_away = G_AWAY[REM]
    mean_res = rem_out.mean(axis=0)
    exp_add = np.bincount(rem_home, mean_res, 32) + np.bincount(rem_away, 1 - mean_res, 32)

    rows = []
    for t in range(32):
        win_out_seeds = fate[2 * t][1][:, t]
        lose_out_seeds = fate[2 * t + 1][1][:, t]

        def fate_flags(goal):
            wo = goal(win_out_seeds)
            lo = goal(lose_out_seeds)
            main_ = goal(seed_m[:, t])
            clinched = bool(lo.all() and main_.all())
            eliminated = bool((not wo.any()) and (not main_.any()))
            controls = bool(wo.all()) and not clinched
            return clinched, eliminated, controls, float(wo.mean())
        gp = fate_flags(lambda x: x > 0)
        gd = fate_flags(lambda x: (x >= 1) & (x <= 4))
        gb = fate_flags(lambda x: x == 1)
        r = names[TEAMS[t]]
        rows.append(dict(
            team=TEAMS[t], team_name=r[1], team_nick=r[2], conference=r[3], division=r[4],
            team_color=r[5], team_color2=r[6],
            wins=int(w[t]), losses=int(l[t]), ties=int(tie[t]),
            points_for=int(pf[t]), points_against=int(pa[t]),
            games_left=int(remaining_n[t]),
            rating=round(float(RATING[t]), 2),
            p_playoffs=float(playoff[:, t].mean()), p_division=float(divw[:, t].mean()),
            p_bye=float(bye[:, t].mean()),
            p_conference=float((stage_m[:, t] >= 4).mean()), p_super_bowl=float((stage_m[:, t] == 5).mean()),
            p_first_pick=float((draft_m[:, t] == 1).mean()), p_top5_pick=float((draft_m[:, t] <= 5).mean()),
            mean_draft_pick=round(float(draft_m[:, t].mean()), 2),
            mean_wins=round(float(w[t] + 0.5 * tie[t] + exp_add[t]), 2),
            clinched_playoffs=gp[0], eliminated_playoffs=gp[1], controls_playoffs=gp[2], p_playoffs_if_win_out=gp[3],
            clinched_division=gd[0], eliminated_division=gd[1], controls_division=gd[2], p_division_if_win_out=gd[3],
            clinched_bye=gb[0], eliminated_bye=gb[1], controls_bye=gb[2], p_bye_if_win_out=gb[3],
        ))

    seed_rows = [dict(team=TEAMS[t], seed=sd, sims=int((seed_m[:, t] == sd).sum()), share=float((seed_m[:, t] == sd).mean()))
                 for t in range(32) for sd in range(0, 8)]

    swing_rows = []
    for j, gi in enumerate(REM):
        hw = rem_out[:, j] == 1
        nh, na = int(hw.sum()), int((~hw).sum())
        base_p = float(ncdf((RATING[G_HOME[gi]] - RATING[G_AWAY[gi]] + (0 if G_NEUTRAL[gi] else HFA)) / SIGMA))
        for t in range(32):
            def cond(m):
                a = m[hw, t].mean() if nh else np.nan
                b = m[~hw, t].mean() if na else np.nan
                return float(a), float(b)
            ph, pa_ = cond(playoff)
            dh, da = cond(divw)
            bh, ba = cond(bye)
            swing_rows.append(dict(
                game_id=G_ID[gi], week=int(G_WEEK[gi]), gameday=g[gi][2], home_team=TEAMS[G_HOME[gi]], away_team=TEAMS[G_AWAY[gi]],
                p_home_win=round(base_p, 4), team=TEAMS[t], plays_in_game=bool(t in (G_HOME[gi], G_AWAY[gi])),
                p_playoffs_if_home_wins=ph, p_playoffs_if_away_wins=pa_,
                p_division_if_home_wins=dh, p_division_if_away_wins=da,
                p_bye_if_home_wins=bh, p_bye_if_away_wins=ba,
            ))

    # The next week's games, and every season's results in them beside each team's seed, round and draft position.
    rem_pos = {gi: j for j, gi in enumerate(REM)}
    week_rows = []
    picks = {"sim": np.arange(1, n + 1, dtype=np.int32)}
    for s_ in range(SLOTS):
        col = f"g{s_ + 1:02d}"
        if s_ < len(WEEK_REM):
            gi = WEEK_REM[s_]
            picks[col] = pd.array(rem_out[:, rem_pos[gi]], dtype="Int8")
            week_rows.append(dict(slot=s_ + 1, slot_col=col, game_id=G_ID[gi], week=int(G_WEEK[gi]), gameday=g[gi][2],
                                  away_team=TEAMS[G_AWAY[gi]], home_team=TEAMS[G_HOME[gi]],
                                  p_home_win=float(rem_out[:, rem_pos[gi]].mean())))
        else:
            picks[col] = pd.array([None] * n, dtype="Int8")
    for t in range(32):
        picks[f"o_{TEAMS[t]}"] = (stage_m[:, t] * 8 + seed_m[:, t]).astype(np.int8)
        picks[f"d_{TEAMS[t]}"] = draft_m[:, t].astype(np.int8)

    os.makedirs(OUT, exist_ok=True)
    stamp(pd.DataFrame(rows)).to_parquet(f"{OUT}/team_odds.parquet", index=False)
    stamp(pd.DataFrame(seed_rows)).to_parquet(f"{OUT}/seed_odds.parquet", index=False)
    stamp(pd.DataFrame(swing_rows)).to_parquet(f"{OUT}/game_swings.parquet", index=False)
    stamp(pd.DataFrame(week_rows)).to_parquet(f"{OUT}/week_games.parquet", index=False)
    stamp(pd.DataFrame(picks)).to_parquet(f"{OUT}/sim_picks.parquet", index=False)
    stamp(pd.DataFrame(hist_rows)).to_parquet(f"{OUT}/team_history.parquet", index=False)
    through = f"week {THROUGH_WEEK}" + (f", plus {EXTRA_PLAYED} game{'s' if EXTRA_PLAYED > 1 else ''} of week {NEXT_WEEK}" if EXTRA_PLAYED else "")
    meta = dict(season=SEASON, seed=SEED, n_sims=int(n), fate_sims_per_team_and_case=FATE_SIMS, hist_sims_per_week=HIST_SIMS,
                through_week=THROUGH_WEEK, next_week=NEXT_WEEK, extra_played=EXTRA_PLAYED, data_through=through,
                remaining_games=int(len(REM)), week_games=len(WEEK_REM), hfa=round(HFA, 2), sigma=SIGMA,
                ridge_lambda=LAMBDA, built_at=str(BUILT_AT))
    json.dump(meta, open(f"{OUT}/sim_meta.json", "w"), indent=1)
    print(json.dumps(meta), f"total {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
