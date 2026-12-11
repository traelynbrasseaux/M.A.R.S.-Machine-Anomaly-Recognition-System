"""How far the HDC and Mahalanobis comparison holds: across data splits, and under memory errors.

splits      Repeat evaluate.py's protocol over many train and test splits, adding two controls:
            Mahalanobis without feature correlations, and HDC with one prototype per recording.
bit-errors  Train once, then flip random bits in each model's stored state and score again.
            The threshold stays where calibration put it before the corruption.

Python models only. Results go to host/results/<dataset>_splits.csv and _bit_errors.csv.
"""

import argparse
import csv
from collections.abc import Callable
from pathlib import Path

import numpy as np
from evaluate import Item, item_scores, mafaulda_items, mimii_items, python_features, split

from mhm import RESULTS_DIR
from mhm.bit_errors import corrupt_hdc, corrupt_mahalanobis, finite_scores, stored_bits
from mhm.metrics import partial_auc, rates_at_threshold, roc_auc
from mhm.models import AnomalyModel
from mhm.models.hdc import HdcScorer, MultiPrototypeHdc
from mhm.models.mahalanobis import DiagonalMahalanobis, Mahalanobis

SPLIT_MODELS: dict[str, Callable[[], AnomalyModel]] = {
    "mahalanobis": Mahalanobis,
    "mahalanobis-diagonal": DiagonalMahalanobis,
    "hdc-binary": lambda: HdcScorer(mode="binary"),
    "hdc-bipolar": lambda: HdcScorer(mode="bipolar"),
    "hdc-binary-per-recording": MultiPrototypeHdc,
}
BIT_ERROR_RATES = (0.0, 1e-6, 3e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1)


def load(args: argparse.Namespace) -> tuple[str, list[Item]]:
    """Python features for every recording, keeping every stride-th window to save time."""
    match args.dataset:
        case "mimii":
            items = mimii_items(args, python_features)
            tag = f"mimii_{args.machine}_{args.machine_id}_{args.snr}dB"
        case "mafaulda":
            items = mafaulda_items(args, python_features)
            tag = f"mafaulda_{args.fault}"
    thinned = [Item(i.name, i.group, i.abnormal, i.features[:: args.stride]) for i in items]
    if not thinned:
        raise SystemExit("no data found; run the dataset's download script first")
    return tag, thinned


def fit(model: AnomalyModel, train: list[Item]) -> AnomalyModel:
    if isinstance(model, MultiPrototypeHdc):
        return model.fit_groups([i.features for i in train])
    return model.fit(np.concatenate([i.features for i in train]))


def write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"wrote {path}")


def run_splits(args: argparse.Namespace, tag: str, items: list[Item]) -> None:
    rows = []
    for seed in range(args.splits):
        train, calibration, test = split(items, np.random.default_rng(seed))
        labels = np.array([i.abnormal for i in test])
        for name, make in SPLIT_MODELS.items():
            model = fit(make(), train)
            threshold = np.quantile(item_scores(model, calibration), args.threshold_quantile)
            scores = item_scores(model, test)
            detection, false_alarm = rates_at_threshold(labels, scores, threshold)
            auc, pauc = roc_auc(labels, scores), partial_auc(labels, scores, 0.1)
            rows.append((seed, name, auc, pauc, detection, false_alarm))
        print(f"split {seed + 1} of {args.splits} done")

    print(f"\n{tag}, AUC over {args.splits} splits (stride {args.stride})")
    print(f"{'model':<26} {'mean':>6} {'min':>6} {'max':>6}  splits >= mahalanobis")
    baseline = np.array([r[2] for r in rows if r[1] == "mahalanobis"])
    for name in SPLIT_MODELS:
        auc = np.array([r[2] for r in rows if r[1] == name])
        wins = int(np.sum(auc >= baseline))
        print(f"{name:<26} {auc.mean():6.3f} {auc.min():6.3f} {auc.max():6.3f}  {wins}")
    header = ["seed", "model", "auc", "pauc", "detection_rate", "false_alarm_rate"]
    write_csv(args.out / f"{tag}_splits.csv", header, rows)


def run_bit_errors(args: argparse.Namespace, tag: str, items: list[Item]) -> None:
    train, calibration, test = split(items, np.random.default_rng(args.seed))
    x = np.concatenate([i.features for i in train])
    labels = np.array([i.abnormal for i in test])
    models = {
        "mahalanobis": (Mahalanobis().fit(x), corrupt_mahalanobis),
        "hdc-binary": (HdcScorer(mode="binary").fit(x), corrupt_hdc),
    }
    thresholds = {
        name: np.quantile(item_scores(model, calibration), args.threshold_quantile)
        for name, (model, _) in models.items()
    }
    for name, (model, _) in models.items():
        print(f"{name}: {stored_bits(model):,} stored bits")

    rng = np.random.default_rng(args.flip_seed)
    rows = []
    for rate in BIT_ERROR_RATES:
        for trial in range(args.trials if rate > 0 else 1):
            for name, (model, corrupt) in models.items():
                scored = corrupt(model, rate, rng) if rate > 0 else model
                scores = finite_scores(item_scores(scored, test))
                detection, false_alarm = rates_at_threshold(labels, scores, thresholds[name])
                rows.append((rate, trial, name, roc_auc(labels, scores), detection, false_alarm))
        print(f"rate {rate:g} done")

    print(f"\n{tag}, {args.trials} trials per rate (stride {args.stride}, split seed {args.seed})")
    columns = ("AUC median", "AUC min", "detect", "false alarm")
    print(f"{'rate':>7}  {'model':<12} " + " ".join(f"{c:>11}" for c in columns))
    for rate in BIT_ERROR_RATES:
        for name in models:
            r = np.array([row[3:] for row in rows if row[0] == rate and row[2] == name])
            print(
                f"{rate:7.0e}  {name:<12} {np.median(r[:, 0]):11.3f} {r[:, 0].min():11.3f}"
                f" {r[:, 1].mean():11.2f} {r[:, 2].mean():11.2f}"
            )
    header = ["rate", "trial", "model", "auc", "detection_rate", "false_alarm_rate"]
    write_csv(args.out / f"{tag}_bit_errors.csv", header, rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="analysis", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("dataset", choices=["mimii", "mafaulda"])
    common.add_argument("--root", type=Path, help="dataset folder; defaults under data/")
    common.add_argument("--machine", default="pump", help="mimii machine type")
    common.add_argument("--machine-id", default="id_00", help="mimii machine ID")
    common.add_argument("--snr", default="6", help="mimii SNR in dB")
    common.add_argument("--fault", default="imbalance", help="mafaulda fault folder")
    common.add_argument("--threshold-quantile", type=float, default=0.95)
    common.add_argument("--out", type=Path, default=RESULTS_DIR)

    splits = sub.add_parser("splits", parents=[common], help="AUC over many data splits")
    splits.add_argument("--splits", type=int, default=20, help="split seeds 0 to N - 1")
    splits.add_argument("--stride", type=int, default=1, help="keep every Nth window")

    bits = sub.add_parser("bit-errors", parents=[common], help="AUC as stored bits flip")
    bits.add_argument("--trials", type=int, default=12, help="corruptions per bit error rate")
    bits.add_argument("--stride", type=int, default=8, help="keep every Nth window")
    bits.add_argument("--seed", type=int, default=0, help="train and test split seed")
    bits.add_argument("--flip-seed", type=int, default=1, help="seed for the bit flips")
    args = parser.parse_args()

    tag, items = load(args)
    if args.analysis == "splits":
        run_splits(args, tag, items)
    else:
        run_bit_errors(args, tag, items)


if __name__ == "__main__":
    main()
