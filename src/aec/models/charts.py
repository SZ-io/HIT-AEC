"""The charts of the training notebook."""

import matplotlib.pyplot as plt

from generator.attacks import ATTACK_COUNTS

# Every method keeps its color in all the charts.
COLORS = {
    "Isolation Forest": "#257de0",
    "Autoencoder": "#f47230",
    "Variational AE": "#e17055",
    "Local Outlier Factor": "#8e44ad",
    "Gaussian Mixture": "#d63031",
    "Compression": "#0984e3",
    "At least two rules": "#00b894",
}
OTHER = "#b8b8b8"
TEXT = "#666666"
GRID = "#e6e6e6"


def new_chart(title, width=8, height=3.6):
    figure, axes = plt.subplots(figsize=(width, height), layout="constrained")
    axes.set_title(title, loc="left")
    axes.spines[["top", "right", "left"]].set_visible(False)
    axes.spines["bottom"].set_color(GRID)
    axes.tick_params(length=0, colors=TEXT)
    axes.set_axisbelow(True)
    return axes


def add_target(axes, target):
    axes.axvline(target, color=TEXT, linewidth=1.5, linestyle=(0, (4, 3)), zorder=1)
    axes.annotate(f"to beat: {target}%", (target, 1), xycoords=("data", "axes fraction"), xytext=(4, -4),
                  textcoords="offset points", color=TEXT, va="top")  # fmt: skip


def caught_chart(percents, target):
    """One bar for each method: {name: percent of attacks caught}."""
    axes = new_chart("Attacks caught when at most 1% of harmless logins are flagged")
    names = list(percents)[::-1]
    bars = axes.barh(names, [percents[n] for n in names], height=0.5, color=[COLORS.get(n, OTHER) for n in names])
    white_box = {"facecolor": "white", "edgecolor": "none", "pad": 1.5}  # keeps the target line out of the numbers
    axes.bar_label(bars, fmt="%.1f", padding=5, bbox=white_box, zorder=3)
    add_target(axes, target)
    axes.set_xlim(0, 100)
    axes.set_xlabel("Attacks caught (%)")
    axes.set_ylabel("Method")
    axes.grid(axis="x", color=GRID)
    plt.show()


def types_chart(results):
    """Grouped bars for each attack type, for up to three {name: evaluation result}."""
    axes = new_chart("Attacks caught by type (15 of each)", height=4)
    width = 0.24
    for number, (name, result) in enumerate(results.items()):
        places = [place + (number - (len(results) - 1) / 2) * (width + 0.02) for place in range(len(ATTACK_COUNTS))]
        values = [result["attacks_caught_by_type"][kind]["flagged"] for kind in ATTACK_COUNTS]
        bars = axes.bar(places, values, width, color=COLORS[name], label=name)
        axes.bar_label(bars, padding=2)
    axes.set_xticks(range(len(ATTACK_COUNTS)), ATTACK_COUNTS)
    axes.set_ylim(0, 17)
    axes.set_yticks([0, 5, 10, 15])
    axes.set_xlabel("Attack type")
    axes.set_ylabel("Attacks caught")
    axes.grid(axis="y", color=GRID)
    axes.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.08), ncols=3)
    plt.show()


def seeds_chart(percents, target):
    """One dot for each run: {model name: percents over the seeds}."""
    axes = new_chart("The same model with 5 different seeds", height=3)
    names = list(percents)[::-1]
    for place, name in enumerate(names):
        heights = [place + 0.09 * (number - 2) for number in range(len(percents[name]))]  # so equal dots are visible
        axes.scatter(percents[name], heights, s=70, color=COLORS[name],
                     edgecolors="white", linewidths=1.5, zorder=3)  # fmt: skip
    add_target(axes, target)
    axes.set_yticks(range(len(names)), names)
    axes.set_ylim(-0.6, len(names) - 0.2)
    axes.set_xlim(0, 100)
    axes.set_xlabel("Attacks caught (%), one dot for each seed")
    axes.set_ylabel("Model")
    axes.grid(axis="x", color=GRID)
    plt.show()


def learning_chart(model):
    """How the rebuilding error of the Autoencoder falls while it learns. The first network is an example."""
    axes = new_chart("Autoencoder training (the first of the 5 networks)")
    for key, label, color in [("loss", "First 85% of train", "#257de0"), ("val_loss", "Last 15% of train", "#f47230")]:
        errors = model.histories[0][key]
        axes.plot(range(1, len(errors) + 1), errors, color=color, linewidth=2, label=label)
    axes.set_ylim(bottom=0)
    axes.set_xlabel("Epoch (one pass over the training logins)")
    axes.set_ylabel("Average rebuilding error")
    axes.grid(axis="y", color=GRID)
    axes.legend(frameon=False)
    plt.show()
