"""Export real HDC bit patterns for the project site's hero replay.

Fits the Python HDC model on a simulated motor, as the README's HDC explainer does, then
encodes windows of normal running and of rotor unbalance. The site draws each window's
4,096 bits as a 64 by 64 grid and marks the bits that differ from the learned normal.

From host/:  uv run python scripts/export_site_data.py
"""

import base64
import json

import numpy as np

from mhm import REPO_ROOT
from mhm.capture.frame import ACCEL_FS
from mhm.capture.simulate import FakeNode, SimConfig
from mhm.features.framing import frames
from mhm.features.vibration import VibrationConfig, vibration_features
from mhm.models.hdc import HdcScorer

OUT = REPO_ROOT / "site" / "assets" / "hdc-replay.json"
WINDOWS_PER_KIND = 18
LEARN_SECONDS = 60.0


def simulated_windows(unbalance: bool, seed: int, seconds: float) -> np.ndarray:
    """Python vibration features for simulated accelerometer data, as in make_figures.py."""
    cfg = VibrationConfig(fs=ACCEL_FS)
    accel = FakeNode(SimConfig(seed=seed, unbalance=unbalance)).accel(0, int(seconds * ACCEL_FS))
    return vibration_features(frames(accel, cfg.size, cfg.hop), cfg)


def packed(bits: np.ndarray) -> str:
    """Base64 of the bits packed most significant first, 512 bytes for 4,096 bits."""
    return base64.b64encode(np.packbits(bits.astype(np.uint8)).tobytes()).decode("ascii")


def main() -> None:
    cfg = VibrationConfig(fs=ACCEL_FS)
    scorer = HdcScorer().fit(simulated_windows(False, seed=0, seconds=LEARN_SECONDS))
    seconds = (cfg.size + WINDOWS_PER_KIND * cfg.hop) / ACCEL_FS
    windows = []
    for kind, unbalance in (("normal", False), ("unbalance", True)):
        x = simulated_windows(unbalance, seed=1, seconds=seconds)[:WINDOWS_PER_KIND]
        patterns = np.concatenate(list(scorer.encoded_chunks(x)))
        for bits, score in zip(patterns, scorer.score(x), strict=True):
            windows.append({"kind": kind, "score": round(float(score), 5), "bits": packed(bits)})
    data = {
        "source": (
            "Python HDC model (host/mhm/models/hdc.py) fit on 60 s of a simulated 25 Hz motor, "
            "then scoring new windows of normal running and of rotor unbalance. "
            "Written by host/scripts/export_site_data.py."
        ),
        "dim": scorer.dim,
        "window_seconds": cfg.hop / ACCEL_FS,
        "prototype": packed(scorer.prototype),
        "windows": windows,
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    scores = {k: [w["score"] for w in windows if w["kind"] == k] for k in ("normal", "unbalance")}
    for kind, s in scores.items():
        print(f"{kind}: {len(s)} windows, score {100 * min(s):.1f}% to {100 * max(s):.1f}%")
    print(f"Wrote {OUT.relative_to(REPO_ROOT)} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
