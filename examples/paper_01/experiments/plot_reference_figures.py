"""Redraw paper Figures 2-5 (reference-suite figures) from the archived CSVs.

Usage: python plot_reference_figures.py <reference_v1/data dir> <output dir>
Outputs vector PDFs (and PNG previews) with the same base names the paper uses.
"""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

DATA = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

# Palette shared with Figure 1
INK = "#1F2933"
MUTED = "#6B7785"
RULE = "#AEB7C2"
ACCENT = "#1F5FA8"
ACCENT_BG = "#E6EEF8"
DROP = "#B45309"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["cmr10", "Computer Modern Roman", "DejaVu Serif"],
    "mathtext.fontset": "cm",
    "axes.formatter.use_mathtext": True,
    "axes.unicode_minus": False,
    "font.size": 10,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.linewidth": 0.7,
    "xtick.major.width": 0.7,
    "ytick.major.width": 0.7,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "pdf.fonttype": 42,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.02,
})


def read(name):
    with open(DATA / name, newline="") as fh:
        return list(csv.DictReader(fh))


def col(rows, key, cast=float):
    return np.array([cast(r[key]) for r in rows])


from matplotlib.backends.backend_pdf import PdfPages
PP = PdfPages(OUT / "figure_reference_suite.pdf")
def save(fig, stem):
    fig.savefig(OUT / f"{stem}.pdf")
    PP.savefig(fig)
    fig.savefig(OUT / f"{stem}.png", dpi=200)
    plt.close(fig)


def model_with_residuals(x, obs, exp, lo, hi, xfine, yfine, xlabel, ylabel_top,
                         stem, xticks=None, xticklabels=None, ytop=None):
    fig, (ax, axr) = plt.subplots(
        2, 1, figsize=(5.6, 3.5), sharex=True,
        gridspec_kw={"height_ratios": [3, 1.15], "hspace": 0.08})
    ax.plot(xfine, yfine, color=INK, lw=1.1, zorder=1, label="Declared model")
    ax.errorbar(x, obs, yerr=[obs - lo, hi - obs], fmt="o", ms=3.4,
                mfc=ACCENT, mec="white", mew=0.5, ecolor=ACCENT, elinewidth=0.9,
                capsize=0, zorder=3, label="Generated fraction, 95% Wilson interval")
    ax.set_ylabel(ylabel_top)
    if ytop is not None:
        ax.set_ylim(*ytop)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.16), ncol=2,
              handlelength=1.6, columnspacing=1.6)

    res = obs - exp
    axr.axhline(0, color=INK, lw=0.8, zorder=1)
    axr.errorbar(x, res, yerr=[obs - lo, hi - obs], fmt="o", ms=3.0,
                 mfc=ACCENT, mec="white", mew=0.5, ecolor=ACCENT, elinewidth=0.9,
                 capsize=0, zorder=3)
    lim = 1.15 * max(np.max(np.abs(lo - exp)), np.max(np.abs(hi - exp)))
    axr.set_ylim(-lim, lim)
    axr.set_ylabel("Residual")
    axr.set_xlabel(xlabel)
    if xticks is not None:
        axr.set_xticks(xticks)
        if xticklabels is not None:
            axr.set_xticklabels(xticklabels)
    for a in (ax, axr):
        a.grid(axis="y", color=RULE, lw=0.4, alpha=0.6)
    fig.align_ylabels([ax, axr])
    save(fig, stem)


# ---- Figure 2: phase fringe ---------------------------------------------
ph = read("phase_fringe.csv")
x = col(ph, "phase_over_pi")
xf = np.linspace(0, 2, 400)
model_with_residuals(
    x, col(ph, "observed_probability"), col(ph, "expected_probability"),
    col(ph, "ci95_lower"), col(ph, "ci95_upper"),
    xf, np.cos(np.pi * xf / 2) ** 2,
    r"Relative phase $\phi/\pi$", "Click probability", "figure_01_phase_fringe_spe",
    xticks=[0, 0.5, 1, 1.5, 2], ytop=(-0.03, 1.05))

# ---- Figure 3: loss response --------------------------------------------
lo_ = read("loss_response.csv")
T = col(lo_, "transmission")
Tf = np.linspace(0, 1, 50)
model_with_residuals(
    T, col(lo_, "observed_probability"), col(lo_, "expected_probability"),
    col(lo_, "ci95_lower"), col(lo_, "ci95_upper"),
    Tf, 0.48 * Tf,
    r"Path transmission $T$", "Click probability", "figure_02_loss_response_spe",
    xticks=np.linspace(0, 1, 6), ytop=(-0.01, 0.52))

# ---- Figure 4: timing window and coincidence -----------------------------
tb = read("timing_boundary.csv")
cw = read("coincidence_window.csv")
d = col(tb, "delay_ticks", int)
p_obs = col(tb, "observed_probability")
p_exp = np.array([r["expected_inside_window"] == "true" for r in tb], float)
w0, w1 = int(tb[0]["window_start_tick"]), int(tb[0]["window_end_tick_exclusive"])

w = col(cw, "coincidence_window_ticks", int)
c_obs = col(cw, "observed_probability")
c_exp = np.array([r["expected_match"] == "true" for r in cw], float)
sep = int(cw[0]["arrival_separation_ticks"])

fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.2, 2.45),
                             gridspec_kw={"width_ratios": [1.6, 1], "wspace": 0.32})

# left: half-open detector window
a1.axvspan(w0 - 0.5, w1 - 0.5, color=ACCENT_BG, zorder=0, lw=0)
a1.axvline(w0 - 0.5, color=ACCENT, lw=0.8, zorder=1)
a1.axvline(w1 - 0.5, color=ACCENT, lw=0.8, ls=(0, (3, 2)), zorder=1)
a1.vlines(d, 0, p_obs, color=ACCENT, lw=1.2, zorder=2)
a1.plot(d, p_obs, "o", ms=4.6, mfc=ACCENT, mec=ACCENT, zorder=3)
a1.plot(d, p_exp, "o", ms=8.2, mfc="none", mec=INK, mew=0.8, zorder=4)
a1.text((w0 + w1 - 1) / 2, 1.13, rf"window $[{w0},{w1})$", ha="center",
        va="bottom", color=ACCENT, fontsize=9)
a1.set_xlim(-0.6, d.max() + 0.6)
a1.set_xticks(range(0, d.max() + 1, 2))
a1.set_xlabel("Arrival delay $d$ (ticks)", labelpad=3)
a1.set_ylabel("Fraction of shots counted")
a1.set_ylim(-0.04, 1.12)
a1.set_yticks([0, 0.5, 1])
a1.set_title("(a) Detector window, half-open", fontsize=9.5, loc="left", pad=14)

# right: inclusive coincidence criterion
a2.axvspan(sep - 0.5, w.max() + 0.6, color=ACCENT_BG, zorder=0, lw=0)
a2.axvline(sep - 0.5, color=ACCENT, lw=0.8, zorder=1)
a2.vlines(w, 0, c_obs, color=ACCENT, lw=1.2, zorder=2)
a2.plot(w, c_obs, "o", ms=4.6, mfc=ACCENT, mec=ACCENT, zorder=3)
a2.plot(w, c_exp, "o", ms=8.2, mfc="none", mec=INK, mew=0.8, zorder=4)
a2.text(sep + 0.05, 1.13, rf"accept if $\Delta t \leq W$ ($\Delta t={sep}$)",
        ha="center", va="bottom", color=ACCENT, fontsize=9)
a2.set_xlim(-0.6, w.max() + 0.6)
a2.set_xticks(w)
a2.set_xlabel("Coincidence window $W$ (ticks)", labelpad=3)
a2.set_ylabel("Fraction coincident")
a2.set_ylim(-0.04, 1.12)
a2.set_yticks([0, 0.5, 1])
a2.set_title("(b) Coincidence, inclusive", fontsize=9.5, loc="left", pad=14)

handles = [Line2D([], [], marker="o", ls="-", color=ACCENT, ms=4.6, label="Observed"),
           Line2D([], [], marker="o", ls="none", mfc="none", mec=INK, ms=8.2,
                  label="Declared rule"),
           Patch(fc=ACCENT_BG, ec="none", label="Accepted region")]
fig.legend(handles=handles, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.17),
           handlelength=1.6, columnspacing=1.8)
save(fig, "figure_03_timing_and_coincidence")

# ---- Figure 5: finite-resource saturation --------------------------------
sat = read("saturation.csv")
fig, axes = plt.subplots(1, 2, figsize=(6.2, 2.55), sharey=False,
                         gridspec_kw={"wspace": 0.28})
titles = {"counter": "(a) 8-bit count register", "time_tag_buffer": "(b) Time-tag buffer"}
for ax, res in zip(axes, ["counter", "time_tag_buffer"]):
    rows = [r for r in sat if r["resource"] == res]
    req = col(rows, "requested_events", int)
    rec = col(rows, "recorded_events", int)
    drp = col(rows, "dropped_events", int)
    cap = int(rows[0]["capacity"])
    ovf = [r["overflow"] == "true" for r in rows]
    assert np.all(rec + drp == req)
    xi = np.arange(len(req))
    ax.bar(xi, rec, width=0.62, color=ACCENT, zorder=2, label="Recorded")
    m = drp > 0
    ax.bar(xi[m], drp[m], bottom=rec[m], width=0.62, color="white", edgecolor=DROP,
           hatch="////", lw=0.8, zorder=2, label="Dropped (overflow flagged)")
    ax.axhline(cap, color=INK, lw=0.9, ls=(0, (4, 2)), zorder=3)
    ax.text(-0.45, cap + 6, f"capacity {cap}", ha="left", va="bottom",
            fontsize=8.5, color=INK)
    for i in range(len(req)):
        if 0 < drp[i] < 5:
            ax.annotate(f"{drp[i]} dropped", xy=(i, req[i] + 2), xytext=(i - 0.15, req[i] + 95),
                        ha="center", fontsize=8, color=DROP,
                        arrowprops=dict(arrowstyle="-", color=DROP, lw=0.7))
    ax.set_xticks(xi)
    ax.set_xticklabels([str(v) for v in req])
    ax.set_xlabel("Requested events")
    ax.set_ylim(0, 580)
    ax.set_yticks([0, 128, 256, 384, 512])
    ax.grid(axis="y", color=RULE, lw=0.4, alpha=0.6, zorder=0)
    ax.set_title(titles[res], fontsize=9.5, loc="left")
axes[0].set_ylabel("Events")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.15),
           handlelength=1.4, columnspacing=1.8)
save(fig, "figure_04_resource_saturation")
PP.close()
print("done")
