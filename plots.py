"""Rebuild figures from the recorded experiment without repeating the queries."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BLUE, GREEN, INK, ORANGE = "#3457ae", "#007c70", "#182f49", "#ad521c"


def save(fig, path):
    fig.savefig(path, dpi=170, bbox_inches="tight", pad_inches=.22)
    plt.close(fig)


def render(data, out):
    out.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "axes.labelcolor": INK, "text.color": INK, "axes.titleweight": "bold",
                         "axes.titlepad": 14, "axes.axisbelow": True, "axes.grid": True,
                         "grid.alpha": .2, "legend.frameon": False, "font.size": 11})
    if "facebook" in data:
        fb = data["facebook"]
        fig, ax = plt.subplots(figsize=(8, 2.6))
        amounts = np.array([fb["table_bytes"], fb["padded_bytes"]]) / 1e6
        bars = ax.barh(["XorMM", "Padded lists"], amounts, height=.55, color=[GREEN, BLUE])
        ax.bar_label(bars, fmt="%.2f MB", padding=5)
        ax.set_xlim(0, 1.23 * max(amounts))
        ax.set_xlabel("Serialized storage in MB (36 bytes per cell)")
        ax.set_title("Facebook  /  Storage for 176,468 neighbor entries", loc="left")
        save(fig, out / "storage.png")

    runs = data["stars"]
    x = [r["limit"] for r in runs]
    for metric in ["response_bytes", "median_ms"]:
        time_plot = metric == "median_ms"
        fig, ax = plt.subplots(figsize=(8.1, 4.5))
        for kind, label, color in [("one", "One hop", BLUE), ("two", "Two hops", GREEN)]:
            values = [r[kind][metric] for r in runs]
            ax.plot(x, values, "o-", color=color, label=label, linewidth=2)
            if time_plot:
                ax.plot(x, [r[kind]["p95_ms"] for r in runs], "--", color=color, alpha=.8)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xticks(x, labels=x)
        ax.set_xlabel("Maximum degree ℓ   /   128 edges, 256 vertices")
        ax.set_ylabel("Local query time (ms)" if time_plot else "Response payload (bytes)")
        ax.set_title("Latency  /  Median and dashed p95 across 25 trials" if time_plot else
                     "Response size  /  36ℓ versus 36(ℓ + ℓ²) bytes", loc="left")
        ax.legend(loc="upper left")
        save(fig, out / ("latency.png" if time_plot else "response.png"))

    fig, panels = plt.subplots(1, 2, figsize=(10.8, 4.1), sharey=True)
    for ax, key, title in zip(panels, ["leakage", "swapped"], ["Original graph", "A and D swapped"]):
        rows = data[key]
        x = np.arange(len(rows))
        for offset, field, label, color in [(-.24, "unpadded_tokens", "Unpadded", BLUE),
                                            (0, "padded_tokens", "Padded", GREEN),
                                            (.24, "repeated_tokens", "Overlap on repeat", ORANGE)]:
            ax.bar(x + offset, [r[field] for r in rows], .22, label=label, color=color)
        ax.set_xticks(x, [f"{r['person']} ({r['degree']})" for r in rows])
        ax.set_yticks(range(4))
        ax.set_xlabel("Source (degree = direct list length)")
        ax.set_title(title)
    panels[0].set_ylabel("Round 2 token count")
    fig.legend(*panels[0].get_legend_handles_labels(), ncol=3, loc="lower center",
               bbox_to_anchor=(.5, -.14))
    save(fig, out / "leakage.png")


if __name__ == "__main__":
    folder = Path(__file__).parent / "results"
    render(json.loads((folder / "benchmark.json").read_text()), folder)
