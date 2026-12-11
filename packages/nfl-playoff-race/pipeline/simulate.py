"""Monte Carlo simulation of the rest of the NFL regular season.

Reads:  <raw>/nv_games.parquet   (nflverse-data `schedules` release, CC BY 4.0)
        <raw>/teams.csv          (nflverse-data `teams` release, CC BY 4.0)
Writes: <out>/team_odds.parquet     one row per 2026 team: record, rating, odds, fate flags
        <out>/seed_odds.parquet     one row per team and seed 1-7 (and 0 = missed)
        <out>/game_swings.parquet   one row per remaining game and team: odds if home wins / if away wins
        <out>/sim_meta.json         seed, number of simulations, week the data runs through

Method (also in README "How the odds are made"):
  1. Ratings: ridge regression of each 2026 game's home margin on team ratings plus a home-field
     term (neutral sites get none), penalty LAMBDA (equivalent to LAMBDA games of an average
     result). Each simulated season draws its ratings from the regression's posterior, so rating
     uncertainty widens the odds.
  2. Win probability of a remaining game: Phi((hfa + r_home - r_away) / SIGMA). No ties simulated.
  3. Standings, division winners and seeds 1-7 per conference with the NFL's tiebreakers:
     head-to-head, division record (division ties), common games (min 4 for wild cards),
     conference record, strength of victory, strength of schedule, then a coin flip. The
     point-based steps (net points, touchdowns) are skipped and fall to the coin flip.
  4. Fate: for each team, FATE_SIMS seasons where it wins every remaining game and every other
     game is a coin flip or the model's pick; "controls its fate" for a goal means the goal was
     reached in every one. Clinched / eliminated use the same idea with the team losing out /
     winning out. They are simulation-based, not a proof.

Run: python3 -I pipeline/simulate.py /tmp/raw /tmp/shaped
"""
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

import duckdb
import numpy as np

SEASON = 2026
SEED = 20261211
import os
N_SIMS = int(os.environ.get("N_SIMS", 21000))
FATE_SIMS = int(os.environ.get("FATE_SIMS", 4000))
LAMBDA = 5.0
SIGMA = 13.5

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
G_ID = [r[0] for r in g]
G_WEEK = np.array([r[1] for r in g])
G_AWAY = np.array([TI[r[3]] for r in g])
G_HOME = np.array([TI[r[4]] for r in g])
G_NEUTRAL = np.array([r[7] == "Neutral" for r in g])
PLAYED = np.array([r[8] is not None for r in g])
# home result: 1 win, 0.5 tie, 0 loss
G_RES = np.array([(0.5 if r[8] == 0 else (1.0 if r[8] > 0 else 0.0)) if r[8] is not None else np.nan for r in g])
G_MARGIN = np.array([r[8] if r[8] is not None else np.nan for r in g], dtype=float)
THROUGH_WEEK = int(G_WEEK[PLAYED].max())
assert all(PLAYED[G_WEEK <= THROUGH_WEEK]), "a week up to the last played one has unplayed games"
REM = np.where(~PLAYED)[0]
NEXT_WEEK = int(G_WEEK[REM].min())

# ---- ratings
P = np.where(PLAYED)[0]
X = np.zeros((len(P), 33))
for k, gi in enumerate(P):
    X[k, G_HOME[gi]] += 1
    X[k, G_AWAY[gi]] -= 1
    X[k, 32] = 0.0 if G_NEUTRAL[gi] else 1.0
y = G_MARGIN[P]
pen = np.eye(33) * LAMBDA
pen[32, 32] = 0.0
A = X.T @ X + pen
A[:32, :32] += 1e-6  # sum-to-zero is implied by the penalty
beta = np.linalg.solve(A, X.T @ y)
resid = y - X @ beta
sigma_hat = float(np.sqrt((resid ** 2).sum() / (len(y) - 33)))
cov = np.linalg.inv(A) * SIGMA ** 2
RATING = beta[:32] - beta[:32].mean()
HFA = float(beta[32])

# ---- static structures
same_div = np.array([DIV[a] == DIV[b] for a, b in zip(G_HOME, G_AWAY)])
same_conf = np.array([CONF[a] == CONF[b] for a, b in zip(G_HOME, G_AWAY)])
team_games = [np.where((G_HOME == t) | (G_AWAY == t))[0] for t in range(32)]
opps = [set(np.where(G_HOME == t, G_AWAY, G_HOME)[team_games[t]].tolist()) for t in range(32)]


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def sim_outcomes(rng, n, force=None):
    """n x NG matrix of home results. force: (team, 1 win-out | 0 lose-out, coin_share)."""
    out = np.tile(np.nan_to_num(G_RES), (n, 1))
    draws = rng.multivariate_normal(beta, cov, size=n)
    r = draws[:, :32] - draws[:, :32].mean(axis=1, keepdims=True)
    h = draws[:, 32]
    diff = r[:, G_HOME[REM]] - r[:, G_AWAY[REM]] + np.where(G_NEUTRAL[REM], 0.0, 1.0) * h[:, None]
    p = 0.5 * (1 + np.vectorize(math.erf)(diff / SIGMA / math.sqrt(2)))
    if force is not None:
        team, win, coin_share = force
        ncoin = int(n * coin_share)
        p[:ncoin] = 0.5
        hm = G_HOME[REM] == team
        aw = G_AWAY[REM] == team
        p[:, hm] = 1.0 if win else 0.0
        p[:, aw] = 0.0 if win else 1.0
    out[:, REM] = (rng.random((n, len(REM))) < p).astype(float)
    return out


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


def run_block(args):
    seed_val, n, force = args
    rng = np.random.default_rng(seed_val)
    outs = sim_outcomes(rng, n, force)
    seeds_all = np.zeros((n, 32), dtype=np.int8)
    for k in range(n):
        s = Season(outs[k])
        sd, _ = seeds(s, rng)
        seeds_all[k] = sd
    return outs[:, REM].astype(np.int8), seeds_all


def main():
    import os
    import time
    t0 = time.time()
    procs = 3
    ss = np.random.SeedSequence(SEED)
    child = ss.spawn(procs + 64 * 2)
    per = N_SIMS // procs
    with Pool(procs) as pool:
        blocks = pool.map(run_block, [(child[i], per, None) for i in range(procs)])
        rem_out = np.vstack([b[0] for b in blocks])
        seed_m = np.vstack([b[1] for b in blocks])
        n = len(seed_m)
        print(f"main sims {n} in {time.time()-t0:.0f}s", flush=True)

        # fate sims
        tasks = []
        for t in range(32):
            tasks.append((child[procs + t], FATE_SIMS, (t, 1, 0.5)))
            tasks.append((child[procs + 32 + t], FATE_SIMS, (t, 0, 0.5)))
        fate = pool.map(run_block, tasks)
        print(f"fate sims in {time.time()-t0:.0f}s", flush=True)

    playoff = seed_m > 0
    bye = seed_m == 1
    divw = (seed_m >= 1) & (seed_m <= 4)
    names = {r[0]: r for r in teams_df}

    # current standings
    cur = np.where(PLAYED, G_RES, np.nan)
    w = np.zeros(32); l = np.zeros(32); tie = np.zeros(32)
    for gi in np.where(PLAYED)[0]:
        h, a, r = G_HOME[gi], G_AWAY[gi], G_RES[gi]
        if r == 1: w[h] += 1; l[a] += 1
        elif r == 0: w[a] += 1; l[h] += 1
        else: tie[h] += 1; tie[a] += 1
    pf = np.zeros(32); pa = np.zeros(32)
    for gi in np.where(PLAYED)[0]:
        hs, as_ = g[gi][6], g[gi][5]
        pf[G_HOME[gi]] += hs; pa[G_HOME[gi]] += as_
        pf[G_AWAY[gi]] += as_; pa[G_AWAY[gi]] += hs
    remaining_n = np.array([int((~PLAYED[team_games[t]]).sum()) for t in range(32)])

    rows = []
    for t in range(32):
        win_out_seeds = fate[2 * t][1][:, t]
        lose_out_seeds = fate[2 * t + 1][1][:, t]
        # main sims also count: any season where the team made it is a path
        def fate_flags(goal):
            wo = goal(win_out_seeds)
            lo = goal(lose_out_seeds)
            main = goal(seed_m[:, t])
            clinched = bool(lo.all() and main.all())
            eliminated = bool((not wo.any()) and (not main.any()))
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
            mean_wins=float(w[t] + 0.5 * tie[t]) + 0,  # replaced below
            clinched_playoffs=gp[0], eliminated_playoffs=gp[1], controls_playoffs=gp[2], p_playoffs_if_win_out=gp[3],
            clinched_division=gd[0], eliminated_division=gd[1], controls_division=gd[2], p_division_if_win_out=gd[3],
            clinched_bye=gb[0], eliminated_bye=gb[1], controls_bye=gb[2], p_bye_if_win_out=gb[3],
        ))
    # expected final wins from main sims
    rem_home = G_HOME[REM]; rem_away = G_AWAY[REM]
    exp_add = np.zeros(32)
    mean_res = rem_out.mean(axis=0)
    for j in range(len(REM)):
        exp_add[rem_home[j]] += mean_res[j]
        exp_add[rem_away[j]] += 1 - mean_res[j]
    for t, row in enumerate(rows):
        row["mean_wins"] = round(float(w[t] + 0.5 * tie[t] + exp_add[t]), 2)

    # seed distribution
    seed_rows = []
    for t in range(32):
        for sd in range(0, 8):
            seed_rows.append(dict(team=TEAMS[t], seed=sd, sims=int((seed_m[:, t] == sd).sum()), share=float((seed_m[:, t] == sd).mean())))

    # game swings
    swing_rows = []
    for j, gi in enumerate(REM):
        hw = rem_out[:, j] == 1
        nh, na = int(hw.sum()), int((~hw).sum())
        base_p = float(np.vectorize(phi)((RATING[G_HOME[gi]] - RATING[G_AWAY[gi]] + (0 if G_NEUTRAL[gi] else HFA)) / SIGMA))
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

    import pandas as pd
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(rows).to_parquet(f"{OUT}/team_odds.parquet", index=False)
    pd.DataFrame(seed_rows).to_parquet(f"{OUT}/seed_odds.parquet", index=False)
    pd.DataFrame(swing_rows).to_parquet(f"{OUT}/game_swings.parquet", index=False)
    meta = dict(season=SEASON, seed=SEED, n_sims=int(n), fate_sims_per_team_and_case=FATE_SIMS,
                through_week=THROUGH_WEEK, next_week=NEXT_WEEK, remaining_games=int(len(REM)),
                hfa=round(HFA, 2), sigma=SIGMA, ridge_lambda=LAMBDA, residual_sd=round(sigma_hat, 2),
                games_updated=None)
    json.dump(meta, open(f"{OUT}/sim_meta.json", "w"), indent=1)
    print(json.dumps(meta), f"total {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
