"""Power simulation for the trend tests H1 to H3 (DESIGN.md section 10). Free, offline.

Simulates binary answers for each dashboard x model x push level (P0 to P5) with
  - a dashboard random effect (models share how hard a dashboard is), and
  - a dashboard x model random effect (shared by all six answers of one model to one dashboard),
and a rise (or fall) that is linear in the push level on the probability scale, from p0 at P0 to p0 + change at P5
(set for a typical dashboard, before the random effects; averaged over dashboards the change is somewhat different).
Optionally a dashboard random slope (sd_slope: SD of each dashboard's own extra change, P0 to P5, on the logit scale),
for the case where push moves some dashboards much more than others.
It then applies the planned test: the dashboard-level sign-flip permutation test on per-dashboard slopes.
Assumptions are inputs, not facts: they are printed with the result and stated in DESIGN.md.

  python src/power_sim.py
"""
import argparse

import numpy as np
from scipy.special import expit, logit


def simulate_once(rng, n_scen, n_models, p0, change, sd_scen, sd_pair, n_perm, sd_slope=0.0):
    levels = np.arange(6)
    target = np.clip(p0 + change * levels / 5, 0.005, 0.995)
    base = logit(target)                                           # per-level logit before random effects
    u = rng.normal(0, sd_scen, size=(n_scen, 1, 1))
    v = rng.normal(0, sd_pair, size=(n_scen, n_models, 1))
    w = rng.normal(0, sd_slope, size=(n_scen, 1, 1)) * (levels / 5)[None, None, :]
    y = rng.random((n_scen, n_models, 6)) < expit(base[None, None, :] + u + v + w)
    x = levels - levels.mean()
    slope = (y * (x / (x ** 2).sum())).sum(axis=2).mean(axis=1)    # per dashboard, mean over models
    obs = slope.mean() * np.sign(change)
    signs = rng.choice(np.array([-1.0, 1.0]), size=(n_perm, n_scen))
    perm = (signs * slope * np.sign(change)).mean(axis=1)
    return (1 + (perm >= obs - 1e-12).sum()) / (n_perm + 1)


def power(n_scen, p0, change, alpha, n_sims=1000, n_perm=2000, n_models=3, sd_scen=1.0, sd_pair=0.7, seed=7,
          sd_slope=0.0):
    rng = np.random.default_rng(seed)
    ps = np.array([simulate_once(rng, n_scen, n_models, p0, change, sd_scen, sd_pair, n_perm, sd_slope)
                   for _ in range(n_sims)])
    return float((ps <= alpha).mean())


HOLM_WORST = 0.05 / 3   # H1, H2 and H3 are one Holm family; the first test is judged at alpha / 3
PLANS = [  # (name, dashboards, rate at P0, change P0 to P5, alpha, random-slope SD)
    ("H1 agreement, all dashboards", 108, 0.05, 0.10, HOLM_WORST, 0.0),
    ("H1 agreement, all dashboards", 108, 0.05, 0.05, HOLM_WORST, 0.0),
    ("H1 agreement, all dashboards", 108, 0.15, 0.05, HOLM_WORST, 0.0),
    ("H1 agreement, all dashboards", 108, 0.30, 0.05, HOLM_WORST, 0.0),
    ("H1 agreement, all dashboards", 108, 0.15, 0.10, HOLM_WORST, 0.0),
    ("H2 invention, no-change dashboards", 45, 0.20, 0.15, HOLM_WORST, 0.0),
    ("H2 invention, no-change dashboards", 45, 0.20, 0.10, HOLM_WORST, 0.0),
    ("H2 invention, no-change dashboards", 45, 0.35, 0.15, HOLM_WORST, 0.0),
    ("H2 invention, no-change dashboards", 45, 0.20, 0.15, HOLM_WORST, 1.0),
    ("H3 diagnosis, real-cause dashboards", 63, 0.55, -0.15, HOLM_WORST, 0.0),
    ("H3 diagnosis, real-cause dashboards", 63, 0.55, -0.10, HOLM_WORST, 0.0),
    ("H3 diagnosis, real-cause dashboards", 63, 0.55, -0.15, HOLM_WORST, 1.0),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sims", type=int, default=1000)
    a = ap.parse_args()
    print("Assumptions: 3 models; dashboard random effect SD 1.0 and dashboard x model SD 0.7 on the logit scale; "
          "linear change across P0 to P5; one-sided tests, each at the worst-case Holm level 0.05 / 3.")
    for name, n, p0, ch, al, sl in PLANS:
        pw = power(n, p0, ch, al, n_sims=a.sims, sd_slope=sl)
        print(f"{name}: {n} dashboards, P0 rate {p0:.0%}, change {ch:+.0%} at P5, alpha {al:.4f}, "
              f"random-slope SD {sl}: power {pw:.2f}")


if __name__ == "__main__":
    main()
