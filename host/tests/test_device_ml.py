"""The node's C++ ML, built for the PC, must agree with the Python golden model."""

import itertools
import subprocess

import numpy as np
import pytest

from mhm import device_ml
from mhm.capture.frame import PHASES, FrameParser, StreamType
from mhm.capture.simulate import FakeNode, SimConfig
from mhm.cli import main
from mhm.features.audio import AudioConfig, audio_features
from mhm.features.framing import frames
from mhm.features.vibration import VibrationConfig, vibration_features
from mhm.models.hdc import HdcScorer
from mhm.models.mahalanobis import Mahalanobis


@pytest.fixture(scope="module", autouse=True)
def native_cli():
    try:
        device_ml.build()
    except (FileNotFoundError, subprocess.CalledProcessError) as e:
        pytest.skip(f"native build of firmware/node unavailable: {e}")


@pytest.fixture(scope="module")
def simulated() -> tuple[np.ndarray, np.ndarray]:
    stream = itertools.takewhile(lambda t: t[0] <= 6, FakeNode(SimConfig(unbalance=True)).frames())
    parsed = FrameParser().feed(b"".join(d for _, d in stream))
    accel = b"".join(f.payload for f in parsed if f.stream == StreamType.ACCEL)
    audio = b"".join(f.payload for f in parsed if f.stream == StreamType.AUDIO)
    return np.frombuffer(accel, "<i2").reshape(-1, 3), np.frombuffer(audio, "<i2")


def test_vibration_features_match(simulated):
    cfg = VibrationConfig()
    expected = vibration_features(frames(simulated[0], cfg.size, cfg.hop), cfg)
    np.testing.assert_allclose(
        device_ml.features("accel", simulated[0], cfg.fs), expected, atol=1e-4
    )


def test_vibration_features_match_at_mafaulda_rate():
    cfg = VibrationConfig(fs=3125.0)
    x = np.random.default_rng(0).normal(0, 0.3, size=(8 * cfg.size, 3))
    expected = vibration_features(frames(x, cfg.size, cfg.hop), cfg)
    np.testing.assert_allclose(device_ml.features("accel", x, cfg.fs), expected, atol=1e-4)


def test_audio_features_match(simulated):
    cfg = AudioConfig()
    expected = audio_features(frames(simulated[1], cfg.size, cfg.hop), cfg)
    np.testing.assert_allclose(
        device_ml.features("audio", simulated[1], cfg.fs), expected, atol=1e-4
    )


@pytest.mark.parametrize("kind", ["accel", "audio"])
def test_models_match(simulated, kind):
    signal = simulated[0] if kind == "accel" else simulated[1]
    fs = 800.0 if kind == "accel" else 16000.0
    # Round to float32 first so both sides see exactly the same feature values.
    x = device_ml.features(kind, signal, fs).astype(np.float32).astype(np.float64)
    third = len(x) // 3
    stats, bundle, test = x[:third], x[third : 2 * third], x[2 * third :]
    got = device_ml.scores(stats, bundle, test)

    mahalanobis = Mahalanobis().fit(np.vstack([stats, bundle])).score(test)
    binary = HdcScorer(mode="binary").fit_quantizer(stats).bundle(bundle).score(test)
    bipolar = HdcScorer(mode="bipolar").fit_quantizer(stats).bundle(bundle).score(test)
    np.testing.assert_allclose(got[:, 0], mahalanobis, rtol=1e-3)
    np.testing.assert_array_equal(got[:, 1], binary.astype(np.float32))
    np.testing.assert_allclose(got[:, 2], bipolar, atol=1e-6)


@pytest.mark.parametrize("kind", ["accel", "audio"])
def test_detector_learns_normal_then_flags_unbalance(kind):
    fs = 800 if kind == "accel" else 16000
    normal = FakeNode(SimConfig(seed=1))
    faulty = FakeNode(SimConfig(seed=2, unbalance=True))
    if kind == "accel":
        x = np.concatenate([normal.accel(0, 90 * fs), faulty.accel(0, 30 * fs)])
    else:
        x = np.concatenate([normal.audio(0, 90 * fs), faulty.audio(0, 30 * fs)])
    # Use the standard 30-second calibration, including at the lower accel rate.
    r = device_ml.replay(kind, x, learn_s=30, calibrate_s=30)

    assert np.all(np.diff(r.phase) >= 0)  # ranges, bundle, calibrate, detect, in order
    detect = r.phase == PHASES.index("detect")
    assert np.all(r.thresholds[detect] > 0)
    normal_blocks, fault_blocks = detect & (r.t <= 90), r.t > 91
    assert normal_blocks.sum() >= 20 and fault_blocks.sum() >= 15
    assert np.all(r.alerts[normal_blocks].mean(axis=0) <= 0.1)
    assert np.all(r.alerts[fault_blocks].mean(axis=0) >= 0.9)


def test_replay_command_on_a_capture(tmp_path, capsys):
    normal = itertools.takewhile(lambda t: t[0] <= 60, FakeNode(SimConfig(seed=1)).frames())
    faulty = itertools.takewhile(
        lambda t: t[0] <= 20, FakeNode(SimConfig(seed=2, unbalance=True)).frames()
    )
    path = tmp_path / "sim_mixed_1500rpm_20261018_01.bin"
    path.write_bytes(b"".join(d for _, d in itertools.chain(normal, faulty)))
    main(["replay", str(path), "--learn", "30", "--calibrate", "15"])
    out = capsys.readouterr().out
    assert out.count("first at 6") == 6  # every model on both streams first alerts after 60 s


@pytest.mark.parametrize("kind,fs", [("accel", 800), ("audio", 16000)])
def test_calibration_duration_uses_actual_block_length(kind, fs):
    node = FakeNode(SimConfig(seed=4))
    x = node.accel(0, 60 * fs) if kind == "accel" else node.audio(0, 60 * fs)
    r = device_ml.replay(kind, x, learn_s=8, calibrate_s=30)
    block_windows = int(fs / 512 + 0.5)
    block_seconds = block_windows * 512 / fs
    expected_blocks = int(np.ceil(30 / block_seconds))
    assert np.count_nonzero(r.phase == PHASES.index("calibrate")) == expected_blocks
    assert np.any(r.phase == PHASES.index("detect"))


def test_bench_times_every_step():
    rows = device_ml.bench(45, windows=200)
    steps = {(model, step) for model, step, _ in rows}
    assert steps == {
        ("mahalanobis", "learn"),
        ("mahalanobis", "finish"),
        ("mahalanobis", "score"),
        ("hdc", "learn ranges"),
        ("hdc", "learn bundle"),
        ("hdc", "finish"),
        ("hdc", "score"),
    }
    assert all(us >= 0 for _, _, us in rows)
