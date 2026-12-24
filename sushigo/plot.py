"""Plot training curves from the CSV logs that train.py writes.

Each CSV becomes one line, labelled with its file name. Examples:
  python -m sushigo.plot logs/track.csv logs/notrack.csv --title "Hand tracking on vs off"
  python -m sushigo.plot logs/curriculum.csv --metric diff_vs_random diff_vs_greedy

--metric is a CSV column: diff_vs_greedy (default), diff_vs_random,
win_vs_greedy, win_vs_random. Score margin is the default because the
win rates hit ~99% early and stop showing improvement.
"""
import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# categorical colours, always assigned in this order
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
INK, MUTED, GRID = "#1a1a1a", "#6b6b6b", "#e6e6e6"
LABELS = {"diff_vs_greedy": "Avg score margin vs greedy (points)",
          "diff_vs_random": "Avg score margin vs random (points)",
          "win_vs_greedy": "Win rate vs greedy",
          "win_vs_random": "Win rate vs random",
          "win_vs_ref": "Win rate vs starting agent",
          "diff_vs_ref": "Avg score margin vs starting agent (points)"}


def read(path, metric):
    rows = list(csv.DictReader(open(path)))
    return [int(r["steps"]) for r in rows], [float(r[metric]) for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("--metric", nargs="+", default=["diff_vs_greedy"])
    ap.add_argument("--title", default="Training progress")
    ap.add_argument("--out", default=None)
    ap.add_argument("--switch", type=int, help="draw a marker at this step (e.g. where the opponent changed)")
    args = ap.parse_args()

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    lines = [(p, m) for p in args.csvs for m in args.metric]
    for i, (path, metric) in enumerate(lines):
        x, y = read(path, metric)
        name = os.path.splitext(os.path.basename(path))[0]
        label = name if len(args.metric) == 1 else metric.split("_", 1)[1].replace("_", " ")
        ax.plot([s / 1000 for s in x], y, color=COLORS[i % len(COLORS)], lw=2)
        ax.annotate(f"{label}  {y[-1]:.1f}", (x[-1] / 1000, y[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9, color=INK)

    if len(args.metric) == 1:
        ylabel = LABELS.get(args.metric[0], args.metric[0])
    elif all(m.startswith("diff") for m in args.metric):
        ylabel = "Avg score margin (points)"
    else:
        ylabel = "Value"
    if args.switch:
        ax.axvline(args.switch / 1000, color=MUTED, lw=1, ls="--")
        ax.annotate("opponent: random → greedy", (args.switch / 1000, 1), xycoords=("data", "axes fraction"),
                    xytext=(6, -4), textcoords="offset points", va="top", fontsize=8, color=MUTED)
    ax.set_title(args.title, loc="left", fontsize=12, color=INK, pad=12)
    ax.set_xlabel("Training steps (thousands)", color=MUTED, fontsize=9)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    fig.tight_layout()

    os.makedirs("charts", exist_ok=True)
    out = args.out or os.path.join("charts", "_".join(
        os.path.splitext(os.path.basename(p))[0] for p in args.csvs) + ".png")
    fig.savefig(out, bbox_inches="tight")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
