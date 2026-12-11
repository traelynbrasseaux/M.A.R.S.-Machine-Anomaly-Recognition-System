"""Time the node's C++ models on this computer, to compare their compute cost.

Builds firmware/node for the PC and runs its bench command for the vibration (33) and audio (45)
feature counts. Each step is timed several times and the fastest run is kept, which is the least
disturbed by other programs. These are PC timings: an ESP32 is slower, but the comparison between
the models should hold. Results go to host/results/model_timing.csv.
"""

import argparse
import csv
import platform
from pathlib import Path

from mhm import RESULTS_DIR, device_ml
from mhm.device_ml import FEATURE_WIDTH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", type=int, default=2000, help="windows timed per step")
    parser.add_argument("--repeats", type=int, default=5, help="runs per step; the fastest is kept")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()

    device_ml.build()
    rows = []
    for kind, n in FEATURE_WIDTH.items():
        best: dict[tuple[str, str], float] = {}
        for _ in range(args.repeats):
            for model, step, us in device_ml.bench(n, args.windows):
                best[model, step] = min(us, best.get((model, step), float("inf")))
        rows += [(kind, n, model, step, us) for (model, step), us in best.items()]

    print(f"{platform.platform()}, {platform.processor()}")
    print(f"{'stream':<6} {'model':<12} {'step':<14} {'microseconds':>12}")
    for kind, _, model, step, us in rows:
        print(f"{kind:<6} {model:<12} {step:<14} {us:12.2f}")
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "model_timing.csv"
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["stream", "features", "model", "step", "microseconds"])
        writer.writerows(rows)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
