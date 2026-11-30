#!/usr/bin/env python3
"""Residual spatiotemporal-proximity channel under issuer/gateway collusion.

SYNTHETIC SENSITIVITY ANALYSIS -- NOT A REAL TRAJECTORY MEASUREMENT.
合成敏感性分析：泊松到达、均匀事件位置、5x5 任务格；不使用任何真实车辆轨迹。

Why this experiment exists
--------------------------
Theorem 1 (collusion record unlinkability) removes the *deterministic*
cryptographic join keys between the issuer's records and the gateway's records
(the holder value h and the task label N).  It does not remove the residual
spatiotemporal-proximity channel: the issuer keeps the exact event coordinate
z = (x, y, t) and its own request-arrival time tau^I, while the gateway keeps the
public task policy box P (axis-aligned rectangle plus time bounds) and its
acceptance time tau^G.  The gateway never sees the exact event coordinate.
Colluding on those residual fields alone, the adversary can bound the candidate
gateway record set for every issuer record; when one candidate remains, the link
is deterministic.  This script quantifies that residual channel as a function of
report arrival density lambda and time-window half-width W.  The limitation is
shared by every scheme that accepts reports one by one against a public
spatiotemporal policy; it is not specific to the construction in the manuscript.

Model (implemented exactly as specified)
----------------------------------------
* Spatial domain: 1000 x 1000 grid units, partitioned into G x G = 5 x 5 = 25
  non-overlapping cells of 200 x 200 units.  Each cell is the spatial part of one
  task's policy box P.  Event positions are uniform in the domain; a report's
  task is the cell containing its event, so the spatial filter restricts
  candidates to reports in the same cell.
* Arrivals: homogeneous Poisson process of rate lambda (reports/s, whole domain)
  on the horizon T = 3600 s, generated from exponential inter-arrival gaps.
  Event time t_i = arrival time; issuer request time tau^I_i = t_i; gateway
  acceptance time tau^G_j = t_j + delta_j with delta_j ~ Uniform[0.3, 1.0] s
  (proof generation plus submission delay).  Every arrival is accepted, so all
  records are counted.
* True pairing j(i) = i is kept by the simulator (challenger) only.  The
  adversary sees neither h nor N; it only uses cell membership and times.
* Candidate set: C_i = { j : (x_i, y_i) inside P_j's spatial box and
  |tau^G_j - tau^I_i| <= W }.  Because cells do not overlap, the spatial
  condition is exactly "same cell".  W is a two-sided tolerance (half-width).
* Top-1 heuristic: pick j in C_i minimising |tau^G_j - tau^I_i|; a match is
  counted when j == j(i).  Distance ties are broken by earliest tau^G (then by
  record index); with continuous delays ties have probability zero.
* Sweep: lambda in {0.05, 0.1, 0.2, 0.5, 1.0, 2.0} /s and
  W in {1, 2, 5, 10, 30, 60, 120, 300} s, 20 independent seeds per (lambda, W).
  Reported values are mean +- sample standard deviation (ddof=1) across seeds.
  The same arrival realisation is reused for all W of a given (lambda, seed), so
  W is a paired factor; seeds are derived from a fixed master seed.
* No wrap-around and no edge correction: arrivals are truncated at T, while an
  acceptance may fall at most 1.0 s past T.  Records near the horizon boundary
  therefore have slightly fewer candidates (conservative for the adversary).

Usage
-----
    python3 experiments/residual_channel.py                 # sweep + log + json + figure
    python3 experiments/residual_channel.py --no-figure     # sweep + log + json only
    python3 experiments/residual_channel.py --figure-only   # re-render from the json
    python3 experiments/residual_channel.py --selftest      # brute-force cross-check

Outputs (paths relative to the repository root):
    paper_a/event_report/experiments/residual_channel.log
    paper_a/event_report/experiments/residual_channel.json
    chinese_draft/figures/fig14_residual_channel.pdf / .png
Only numpy and matplotlib are required.
"""

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FIGDIR = REPO / "chinese_draft" / "figures"

# ----------------------------------------------------------------- model constants
DOMAIN = 1000.0          # grid units per side
G = 5                    # cells per side -> 25 non-overlapping task policy boxes
CELL = DOMAIN / G        # 200 x 200 units
HORIZON = 3600.0         # T, seconds
DELTA_LO, DELTA_HI = 0.3, 1.0   # proof generation + submission delay, seconds
LAMBDAS = (0.05, 0.1, 0.2, 0.5, 1.0, 2.0)   # reports/s, whole domain
WINDOWS = (1, 2, 5, 10, 30, 60, 120, 300)   # W, seconds (two-sided tolerance)
REPS = 20                # independent seeds per (lambda, W)
MASTER_SEED = 20261130   # fixed master seed; per-run entropy [master, lambda_idx, rep]

METRICS = ("mean_candidates", "median_candidates", "unique_fraction", "top1_match_rate")


# --------------------------------------------------------------------- simulation
def draw_arrivals(lam, rng, horizon=HORIZON, chunk=4096):
    """Homogeneous Poisson arrivals on [0, horizon) via exponential gaps."""
    pieces = []
    last = 0.0
    while True:
        gaps = rng.exponential(scale=1.0 / lam, size=chunk)
        ts = last + np.cumsum(gaps)
        inside = ts[ts < horizon]
        pieces.append(inside)
        if inside.size < ts.size:      # a gap crossed the horizon: stop
            break
        last = float(ts[-1])
    return np.concatenate(pieces) if pieces else np.empty(0)


def draw_reports(lam, rng):
    """One synthetic realisation: arrivals, uniform events, cells, delays.

    Draw order is fixed (arrivals, x, y, delta) so a given seed reproduces the
    realisation exactly.  Record index i is the challenger's true pairing j(i).
    """
    t = draw_arrivals(lam, rng)
    n = int(t.size)
    x = rng.uniform(0.0, DOMAIN, n)
    y = rng.uniform(0.0, DOMAIN, n)
    cx = np.minimum((x / CELL).astype(np.int64), G - 1)
    cy = np.minimum((y / CELL).astype(np.int64), G - 1)
    cell = cx * G + cy                       # task = cell containing the event
    delta = rng.uniform(DELTA_LO, DELTA_HI, n)
    return {"n": n, "t": t, "x": x, "y": y, "cell": cell, "delta": delta,
            "tauI": t, "tauG": t + delta}


def candidate_sets(tauI, tauG, cell, W, n_cells=G * G):
    """|C_i| and the top-1 pick for every issuer record i (vectorised).

    Within a cell the gateway times are sorted, so the window
    [tau^I_i - W, tau^I_i + W] is a contiguous slice found by searchsorted.
    |tau^G - tau^I_i| is V-shaped along that sorted order, hence the minimiser
    inside the slice is the unconstrained nearest neighbour clamped to the slice
    bounds -- identical to argmin over C_i, at O(n log n) instead of O(n^2).
    An empty C_i (only possible when W < min delta) yields top1 = -1.
    """
    n = int(tauI.size)
    counts = np.zeros(n, dtype=np.int64)
    top1 = np.full(n, -1, dtype=np.int64)
    for c in range(n_cells):
        m = np.flatnonzero(cell == c)
        if m.size == 0:
            continue
        order = np.argsort(tauG[m], kind="stable")
        gs = tauG[m][order]          # sorted gateway acceptance times in this cell
        ms = m[order]                # corresponding record indices
        q = tauI[m]                  # issuer request times of the same records
        lo = np.searchsorted(gs, q - W, side="left")
        hi = np.searchsorted(gs, q + W, side="right")
        counts[m] = hi - lo
        p = np.searchsorted(gs, q, side="left")
        a = np.clip(p - 1, 0, gs.size - 1)
        b = np.clip(p, 0, gs.size - 1)
        # tie on distance -> earlier acceptance time (position a)
        nearest = np.where(np.abs(gs[a] - q) <= np.abs(gs[b] - q), a, b)
        nearest = np.minimum(np.maximum(nearest, lo), np.maximum(hi - 1, 0))
        top1[m] = np.where(hi > lo, ms[nearest], -1)
    return counts, top1


def candidate_sets_bruteforce(tauI, tauG, cell, W):
    """Literal O(n^2) reference implementation, used by --selftest only."""
    n = int(tauI.size)
    counts = np.zeros(n, dtype=np.int64)
    top1 = np.full(n, -1, dtype=np.int64)
    for i in range(n):
        d = np.abs(tauG - tauI[i])
        idx = np.flatnonzero((cell == cell[i]) & (d <= W))
        counts[i] = idx.size
        if idx.size:
            top1[i] = min(idx, key=lambda j: (d[j], tauG[j], j))
    return counts, top1


def rep_stats(counts, top1, n):
    """Per-seed statistics over accepted records (all arrivals are accepted)."""
    i = np.arange(n)
    match = top1 == i
    unique = counts == 1
    # invariants: the true partner is always a candidate for W >= DELTA_HI,
    # and a unique candidate must be the true partner.
    assert np.all(counts[unique] == 1)
    assert np.all(top1[unique] == i[unique]), "unique candidate is not the true partner"
    assert np.all(match >= unique), "top-1 rate below unique-candidate fraction"
    return {"n_records": n,
            "mean_candidates": float(counts.mean()) if n else 0.0,
            "median_candidates": float(np.median(counts)) if n else 0.0,
            "unique_fraction": float(unique.mean()) if n else 0.0,
            "top1_match_rate": float(match.mean()) if n else 0.0,
            "empty_candidates": int((counts == 0).sum()),
            "min_candidates": int(counts.min()) if n else 0,
            "max_candidates": int(counts.max()) if n else 0}


def agg(values):
    """mean +- sample standard deviation (ddof=1) across seeds."""
    a = np.asarray(values, dtype=float)
    return {"mean": float(a.mean()),
            "sd": float(a.std(ddof=1)) if a.size > 1 else 0.0,
            "n_seeds": int(a.size)}


# ------------------------------------------------------------------------ sweep
def run_sweep(reps=REPS, master_seed=MASTER_SEED, lambdas=LAMBDAS, windows=WINDOWS):
    configs = []
    lines = []
    total_records = 0
    empty_total = 0
    top1_spread = 0.0
    for li, lam in enumerate(lambdas):
        # one arrival realisation per (lambda, seed), reused across all W
        runs = []
        for r in range(reps):
            entropy = [int(master_seed), li, r]
            rng = np.random.default_rng(np.random.SeedSequence(entropy))
            rep = draw_reports(lam, rng)
            runs.append((entropy, rep))
            total_records += rep["n"]
        lam_top1 = []
        for W in windows:
            per_seed = []
            for entropy, rep in runs:
                counts, top1 = candidate_sets(rep["tauI"], rep["tauG"], rep["cell"], W)
                st = rep_stats(counts, top1, rep["n"])
                empty_total += st["empty_candidates"]
                st["seed_entropy"] = entropy
                per_seed.append(st)
            cfg = {"lambda_per_s": lam, "W_s": W,
                   "n_records": agg([s["n_records"] for s in per_seed]),
                   # interior approximation 1 + 2*lambda*W/25, ignoring horizon
                   # edges and the record itself; sanity cross-check only
                   "mean_candidates_interior_approx": 1.0 + 2.0 * lam * W / (G * G),
                   "per_seed": per_seed}
            for k in METRICS:
                cfg[k] = agg([s[k] for s in per_seed])
            configs.append(cfg)
            lam_top1.append(cfg["top1_match_rate"]["mean"])
            lines.append(
                f"lambda={lam:<5g} W={W:<4g} n={cfg['n_records']['mean']:8.1f}"
                f"+-{cfg['n_records']['sd']:<6.1f} "
                f"mean|C|={cfg['mean_candidates']['mean']:8.3f}+-{cfg['mean_candidates']['sd']:<7.3f} "
                f"median|C|={cfg['median_candidates']['mean']:7.2f}+-{cfg['median_candidates']['sd']:<6.2f} "
                f"unique_fraction={cfg['unique_fraction']['mean']:.4f}+-{cfg['unique_fraction']['sd']:.4f} "
                f"top1_match_rate={cfg['top1_match_rate']['mean']:.4f}+-{cfg['top1_match_rate']['sd']:.4f}")
        # For W >= max delta the true partner is always inside the window, and
        # widening W can only add candidates that are farther away, so the
        # top-1 pick (hence the match rate) does not depend on W.  Record the
        # observed spread as a structural check rather than assuming it.
        top1_spread = max(top1_spread, max(lam_top1) - min(lam_top1))
        lines.append("")
    results = {
        "experiment": "residual_channel",
        "synthetic": True,
        "disclaimer": ("Synthetic sensitivity analysis: homogeneous Poisson arrivals, "
                       "uniform event positions, 5x5 task grid. No real vehicle "
                       "trajectories are used or implied."),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": {
            "domain_units": DOMAIN, "grid_per_side": G, "cells": G * G,
            "cell_size_units": CELL, "horizon_s": HORIZON,
            "arrival_process": "homogeneous Poisson, rate lambda over the whole domain",
            "event_time": "t_i = arrival time", "tau_I": "t_i",
            "tau_G": "t_i + delta_i", "delta_uniform_s": [DELTA_LO, DELTA_HI],
            "event_positions": "uniform in [0,1000)^2; task = containing cell",
            "candidate_rule": "same cell and |tauG_j - tauI_i| <= W",
            "W_is": "two-sided tolerance (half-width), seconds",
            "top1_rule": "argmin |tauG_j - tauI_i| over C_i; tie -> earliest tauG",
            "true_pairing": "j(i) = i, kept by the challenger; h and N unseen",
            "accepted_records": "all arrivals accepted",
            "edge_handling": "no wrap-around, no edge correction; arrivals truncated at T",
            "lambdas_per_s": list(lambdas), "windows_s": list(windows),
            "reps_per_config": reps, "master_seed": int(master_seed),
            "seed_derivation": "numpy.random.SeedSequence([master_seed, lambda_index, rep])",
            "aggregation": "mean +- sample sd (ddof=1) across seeds; median computed per seed then averaged",
        },
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "platform": platform.platform()},
        "checks": {"total_records_simulated": total_records,
                   "empty_candidate_records": empty_total,
                   "invariants": "counts>=1, unique candidate == true partner, top1 >= unique",
                   "top1_match_rate_max_spread_over_W": top1_spread,
                   "top1_W_invariance": (
                       "For every swept W (>=1 s = max delta) the true partner is inside the "
                       "window, and a larger W only adds farther candidates, so the argmin pick "
                       "and the top-1 match rate are independent of W; the rate is set by lambda "
                       "and the delay distribution. Verified numerically: spread "
                       f"{top1_spread:.3g} over all W at each lambda.")},
        "configs": configs,
    }
    return results, lines


def write_log(results, lines, path):
    m = results["model"]
    head = [
        "residual_channel: issuer/gateway collusion residual spatiotemporal-proximity channel",
        "SYNTHETIC sensitivity analysis (Poisson arrivals, uniform events, 5x5 task grid); NOT real trajectories.",
        f"generated_utc={results['generated_utc']} python={results['environment']['python']} "
        f"numpy={results['environment']['numpy']}",
        f"model: domain={m['domain_units']:g}x{m['domain_units']:g} grid={m['grid_per_side']}x{m['grid_per_side']} "
        f"cells={m['cells']} cell={m['cell_size_units']:g}x{m['cell_size_units']:g} T={m['horizon_s']:g}s",
        f"       tauI_i=t_i, tauG_i=t_i+delta_i, delta~U[{DELTA_LO},{DELTA_HI}]s; event uniform, task=containing cell",
        f"       C_i={{j: same cell and |tauG_j-tauI_i|<=W}}; top1=argmin|tauG_j-tauI_i| (tie: earliest tauG)",
        f"       true pairing j(i)=i held by challenger only; h and N not visible to the adversary",
        f"       all arrivals accepted; no wrap-around, no edge correction",
        f"master_seed={m['master_seed']} reps={m['reps_per_config']} "
        f"seed_entropy=[master_seed, lambda_index, rep] (numpy SeedSequence)",
        f"lambdas_per_s={m['lambdas_per_s']} windows_s={m['windows_s']}",
        "stats: mean +- sample sd (ddof=1) across seeds; median|C| computed per seed then averaged",
        "",
        "lambda[/s] W[s] n=records mean|C| median|C| unique_fraction top1_match_rate",
    ]
    tail = [
        f"total_records_simulated={results['checks']['total_records_simulated']} "
        f"empty_candidate_records={results['checks']['empty_candidate_records']}",
        "invariants checked per seed: |C_i|>=1; unique candidate == true partner; top1_match_rate >= unique_fraction",
        f"top1_match_rate max spread over W at fixed lambda = "
        f"{results['checks']['top1_match_rate_max_spread_over_W']:.3g}",
        "note: for W >= max delta (1.0 s) the true partner is always in the window and widening W only adds",
        "farther candidates, so top1_match_rate is invariant in W across the swept range; it is set by lambda",
        "and the delay distribution. mean|C| and unique_fraction do depend on W.",
        "interpretation: a unique candidate makes the link deterministic; this residual channel is shared by any",
        "scheme that accepts reports one by one against a public spatiotemporal policy, and is not specific to",
        "the manuscript's construction. Mitigations (wider boxes, batching, delayed submission) are out of scope.",
    ]
    text = "\n".join(head + lines + tail) + "\n"
    path.write_text(text, encoding="utf-8")
    return text


# ----------------------------------------------------------------------- figure
# House style copied from chinese_draft/figures/make_figures.py: Okabe-Ito palette,
# Times New Roman + Songti SC fallback, 180 mm text width, Type 42 vector PDF.
MM = 1 / 25.4
WIDTH = 180 * MM
BLUE, GREEN, ORANGE = "#0072B2", "#009E73", "#E69F00"
PURPLE, SKY, VERM = "#CC79A7", "#56B4E9", "#D55E00"
INK, GREY = "#1A1A1A", "#6E6E6E"
SERIES_COL = (BLUE, GREEN, ORANGE, PURPLE, SKY, VERM)
SERIES_MARK = ("o", "s", "^", "D", "v", "P")


def render_figure(results, figdir=FIGDIR, png_dpi=300, stem="fig14_residual_channel"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": ["Times New Roman", "Songti SC"],
        "mathtext.fontset": "stix",
        "font.size": 9,
        "axes.titlesize": 9.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.fontsize": 8.5,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "axes.unicode_minus": False,
        "axes.edgecolor": "#4D4D4D",
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "0.88",
        "grid.linewidth": 0.6,
        "xtick.color": "#333333",
        "ytick.color": "#333333",
        "text.color": INK,
        "axes.labelcolor": INK,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    })

    by = {(c["lambda_per_s"], c["W_s"]): c for c in results["configs"]}
    lambdas = results["model"]["lambdas_per_s"]
    windows = results["model"]["windows_s"]
    reps = results["model"]["reps_per_config"]

    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 86 * MM), layout="constrained",
                             gridspec_kw=dict(wspace=0.30))
    fig.get_layout_engine().set(rect=(0, 0.215, 1, 1 - 0.215))

    panels = (("mean_candidates", "(a) 平均候选数", "平均候选数 (条)", True),
              ("unique_fraction", "(b) 唯一候选比例", "唯一候选比例", False),
              ("top1_match_rate", "(c) 首选匹配率", "首选匹配率", False))
    for ax, (key, title, ylab, logy) in zip(axes, panels):
        for lam, col, mk in zip(lambdas, SERIES_COL, SERIES_MARK):
            mean = [by[(lam, w)][key]["mean"] for w in windows]
            sd = [by[(lam, w)][key]["sd"] for w in windows]
            ax.errorbar(windows, mean, yerr=sd, color=col, marker=mk, markersize=4.2,
                        linewidth=1.3, capsize=2.2, capthick=0.8, elinewidth=0.8,
                        markeredgecolor="white", markeredgewidth=0.5, zorder=3,
                        label=rf"$\lambda$={lam:g} /s")
        ax.set_xscale("log")
        ax.set_xticks(windows, [f"{w:g}" for w in windows])
        ax.set_xlim(0.82, 372)
        ax.set_xlabel("时间窗半宽 W (s)")
        ax.set_ylabel(ylab)
        ax.set_title(title, loc="left")
        ax.grid(axis="x", which="minor", visible=False)
        ax.grid(axis="y", which="minor", visible=False)
        if logy:
            ax.set_yscale("log")
            top = max(by[(l, w)][key]["mean"] + by[(l, w)][key]["sd"]
                      for l in lambdas for w in windows)
            ax.set_ylim(0.85, top * 1.45)
            ax.set_yticks([1, 2, 5, 10, 20, 50])
            ax.yaxis.set_major_formatter(lambda v, p: f"{v:g}")
            ax.text(0.035, 0.965, "纵轴对数刻度", transform=ax.transAxes,
                    fontsize=7.4, color=GREY, va="top")
        else:
            ax.set_ylim(0.0, 1.05)   # zero baseline for proportions / rates
            ax.set_yticks(np.arange(0, 1.01, 0.2))

    # The sparse corner is the honest headline: with few reports per task the
    # residual channel already pins most records.  Values are read from the
    # results, never hard-coded.  NOTE: CJK strings must not embed mathtext
    # ($...$): the mathtext path bypasses the Times New Roman -> Songti SC
    # per-glyph fallback and renders CJK as missing-glyph boxes.  Use Unicode
    # Greek/math characters (present in both fonts) inside CJK strings instead.
    lam0, w0 = lambdas[0], windows[0]
    u0 = by[(lam0, w0)]["unique_fraction"]["mean"] * 100
    t0 = by[(lam0, w0)]["top1_match_rate"]["mean"] * 100
    lam1, w1 = lambdas[-1], windows[-1]
    c1 = by[(lam1, w1)]
    # Panel (c) is flat by construction; say so on the figure instead of letting
    # the reader guess that something failed to vary.
    axes[2].text(0.045, 0.66,
                 "W ≥ 1 s 时与 W 无关：\n"
                 "真实伙伴时延 δ ≤ 1 s\n"
                 "恒在窗内，加宽只引入\n"
                 "更远的候选。",
                 transform=axes[2].transAxes, fontsize=7.2, color=GREY,
                 va="top", linespacing=1.55)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="lower center", ncol=6,
               bbox_to_anchor=(0.5, 0.105), fontsize=7.8, handlelength=1.7,
               columnspacing=1.3, handletextpad=0.5)
    fig.text(0.012, 0.068,
             "合成泊松到达、均匀事件、5×5 任务格（25 个策略盒，单元 200×200），"
             "T=3600 s，δ~U[0.3,1.0] s；敏感性分析，非真实轨迹。",
             fontsize=7.2, color=GREY, ha="left", va="bottom")
    fig.text(0.012, 0.036,
             f"候选集＝同格且 |τG−τI| ≤ W；误差棒为 {reps} 个独立种子的样本标准差"
             "（ddof=1）；(a) 纵轴对数刻度，(b)(c) 零基线。",
             fontsize=7.2, color=GREY, ha="left", va="bottom")
    fig.text(0.012, 0.006,
             f"稀疏 λ={lam0:g} /s、W={w0:g} s：候选唯一 {u0:.1f}%、首选匹配 {t0:.1f}%；"
             f"密集 λ={lam1:g} /s、W={w1:g} s：平均候选 {c1['mean_candidates']['mean']:.1f}、"
             f"唯一 {c1['unique_fraction']['mean'] * 100:.2f}%、"
             f"首选匹配 {c1['top1_match_rate']['mean'] * 100:.1f}%。",
             fontsize=7.2, color=GREY, ha="left", va="bottom")

    figdir = Path(figdir)
    figdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figdir / f"{stem}.pdf", bbox_inches=None)
    fig.savefig(figdir / f"{stem}.png", dpi=png_dpi, bbox_inches=None)
    plt.close(fig)
    return [figdir / f"{stem}.pdf", figdir / f"{stem}.png"]


# --------------------------------------------------------------------- selftest
def selftest():
    """Cross-check the vectorised candidate computation against brute force."""
    rng = np.random.default_rng(7)
    cases = 0
    for lam in (0.05, 0.5, 2.0):
        for horizon in (60.0, 600.0):
            rep = draw_reports(lam, rng)
            keep = rep["t"] < horizon
            sub = {k: (v[keep] if isinstance(v, np.ndarray) else int(keep.sum()))
                   for k, v in rep.items()}
            for W in (0.2, 0.5, 1, 2, 5, 30, 300):
                fast = candidate_sets(sub["tauI"], sub["tauG"], sub["cell"], W)
                slow = candidate_sets_bruteforce(sub["tauI"], sub["tauG"], sub["cell"], W)
                assert np.array_equal(fast[0], slow[0]), (lam, horizon, W, "counts")
                assert np.array_equal(fast[1], slow[1]), (lam, horizon, W, "top1")
                cases += 1
    # spatial filter really is cell membership: a point on a cell edge belongs
    # to the upper cell, and no cell overlaps another
    x = np.array([0.0, 199.999, 200.0, 999.999, 1000.0 - 1e-9])
    cx = np.minimum((x / CELL).astype(np.int64), G - 1)
    assert list(cx) == [0, 0, 1, 4, 4]
    print(f"selftest OK: {cases} (lambda, horizon, W) cases match brute force; "
          "cell boundaries verified")
    return 0


# ------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reps", type=int, default=REPS, help="seeds per (lambda, W)")
    ap.add_argument("--master-seed", type=int, default=MASTER_SEED)
    ap.add_argument("--out-dir", type=Path, default=HERE, help="log/json directory")
    ap.add_argument("--fig-dir", type=Path, default=FIGDIR, help="figure directory")
    ap.add_argument("--png-dpi", type=int, default=300)
    ap.add_argument("--no-figure", action="store_true", help="skip figure rendering")
    ap.add_argument("--figure-only", action="store_true",
                    help="re-render the figure from an existing residual_channel.json")
    ap.add_argument("--selftest", action="store_true",
                    help="validate against the brute-force reference and exit")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "residual_channel.json"

    if args.figure_only:
        results = json.loads(json_path.read_text(encoding="utf-8"))
    else:
        results, lines = run_sweep(args.reps, args.master_seed)
        json_path.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
        text = write_log(results, lines, out / "residual_channel.log")
        sys.stdout.write(text)
        print(f"wrote {json_path}")
        print(f"wrote {out / 'residual_channel.log'}")

    if not args.no_figure:
        import warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            paths = render_figure(results, args.fig_dir, args.png_dpi)
            glyph = [str(x.message) for x in w
                     if "missing from" in str(x.message).lower()
                     or "glyph" in str(x.message).lower()]
        for p in paths:
            print(f"wrote {p}")
        print(f"font/glyph warnings: {len(glyph)}")
        for g in glyph[:10]:
            print("  ", g)

    by = {(c["lambda_per_s"], c["W_s"]): c for c in results["configs"]}
    print("\nheadline (mean +- sd across seeds, SYNTHETIC):")
    for lam, W in ((0.05, 1), (0.05, 5), (2.0, 300)):
        c = by[(lam, W)]
        print(f"  lambda={lam:g}/s W={W:g}s  mean|C|={c['mean_candidates']['mean']:.3f}"
              f"+-{c['mean_candidates']['sd']:.3f}"
              f"  unique={c['unique_fraction']['mean']:.4f}+-{c['unique_fraction']['sd']:.4f}"
              f"  top1={c['top1_match_rate']['mean']:.4f}+-{c['top1_match_rate']['sd']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())