"""The hardware-backed detector must stop rather than accept a failed score."""

import subprocess
from pathlib import Path


def test_hardware_failure_stops_detector(tmp_path):
    root = Path(__file__).resolve().parents[2]
    ml = root / "firmware/node/lib/ml"
    binary = tmp_path / "hardware-failure"
    subprocess.run(
        [
            "c++",
            "-std=c++11",
            "-O2",
            "-I",
            str(ml),
            str(root / "firmware/node/tests/hardware_failure.cpp"),
            *[
                str(ml / name)
                for name in ("detector.cpp", "feature_extractor.cpp", "hdc.cpp", "mahalanobis.cpp")
            ],
            "-o",
            str(binary),
        ],
        check=True,
    )
    subprocess.run([str(binary)], check=True)
