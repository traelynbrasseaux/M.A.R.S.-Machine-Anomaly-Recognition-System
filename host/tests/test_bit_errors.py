import numpy as np
import pytest

from mhm.bit_errors import (
    CorruptedHdc,
    corrupt_hdc,
    corrupt_mahalanobis,
    finite_scores,
    flip_bits,
    flip_float32,
    stored_bits,
)
from mhm.models.hdc import HdcScorer
from mhm.models.mahalanobis import Mahalanobis


@pytest.fixture(scope="module")
def train() -> np.ndarray:
    return np.random.default_rng(0).normal(size=(2000, 8)) + 3.0


def test_flip_float32_rates():
    rng = np.random.default_rng(1)
    values = np.array([1.0, -2.5, 3.25])
    np.testing.assert_array_equal(flip_float32(values, 0.0, rng), values)
    flipped = flip_float32(values, 1.0, rng).astype(np.float32).view(np.uint32)
    expected = ~values.astype(np.float32).view(np.uint32)
    np.testing.assert_array_equal(flipped, expected)


def test_flip_float32_count():
    rng = np.random.default_rng(2)
    values = np.zeros(10_000)
    flipped = flip_float32(values, 0.01, rng).astype(np.float32).view(np.uint32)
    ones = sum(bin(int(w)).count("1") for w in flipped)
    assert ones == pytest.approx(0.01 * 32 * values.size, rel=0.1)


def test_flip_bits_rates():
    rng = np.random.default_rng(3)
    bits = rng.integers(0, 2, size=1000, dtype=np.uint8)
    np.testing.assert_array_equal(flip_bits(bits, 0.0, rng), bits)
    np.testing.assert_array_equal(flip_bits(bits, 1.0, rng), 1 - bits)


def test_rate_zero_changes_nothing(train):
    rng = np.random.default_rng(4)
    windows = train[:100] + 1.0
    maha = Mahalanobis().fit(train)
    hdc = HdcScorer(mode="binary").fit(train)
    np.testing.assert_allclose(
        corrupt_mahalanobis(maha, 0.0, rng).score(windows), maha.score(windows), rtol=1e-5
    )
    np.testing.assert_array_equal(corrupt_hdc(hdc, 0.0, rng).score(windows), hdc.score(windows))


def test_corruption_leaves_the_original_alone(train):
    rng = np.random.default_rng(5)
    hdc = HdcScorer(mode="binary").fit(train)
    prototype, ids = hdc.prototype.copy(), hdc.memory.ids.copy()
    maha = Mahalanobis().fit(train)
    precision = maha.precision.copy()
    corrupt_hdc(hdc, 0.3, rng)
    corrupt_mahalanobis(maha, 0.3, rng)
    np.testing.assert_array_equal(hdc.prototype, prototype)
    np.testing.assert_array_equal(hdc.memory.ids, ids)
    np.testing.assert_array_equal(maha.precision, precision)


def test_corrupt_hdc_needs_binary(train):
    with pytest.raises(ValueError):
        corrupt_hdc(HdcScorer(mode="bipolar").fit(train), 0.1, np.random.default_rng(6))


def test_nan_quantizer_edge_reads_as_level_zero(train):
    hdc = corrupt_hdc(HdcScorer(mode="binary").fit(train), 0.0, np.random.default_rng(7))
    assert isinstance(hdc, CorruptedHdc)
    hdc.lo = hdc.lo.copy()
    hdc.lo[0] = np.nan
    hdc.width = hdc.width.copy()
    hdc.width[1] = 0.0
    levels = hdc.quantize(train[:5])
    assert np.all(levels[:, 0] == 0)
    assert np.all((levels[:, 1] == 0) | (levels[:, 1] == hdc.n_levels - 1))


def test_finite_scores_puts_nan_last():
    scores = finite_scores(np.array([np.nan, 1.0, np.inf, -np.inf]))
    assert np.all(np.isfinite(scores))
    assert scores[0] <= scores[3] < scores[1] < scores[2]


def test_stored_bits(train):
    maha = Mahalanobis().fit(train)
    hdc = HdcScorer(mode="binary").fit(train)
    n = train.shape[1]
    assert stored_bits(maha) == 32 * (2 * n + n * n)
    assert stored_bits(hdc) == hdc.dim * (n + hdc.n_levels + 2) + 32 * 2 * n
