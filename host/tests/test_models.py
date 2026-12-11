import numpy as np
import pytest

from mhm.models import AnomalyModel
from mhm.models.hdc import HdcScorer, MultiPrototypeHdc, item_memory, lfsr_bits
from mhm.models.mahalanobis import DiagonalMahalanobis, Mahalanobis

N_FEATURES = 16


def synthetic(n: int, rng: np.random.Generator, mixing: np.ndarray) -> np.ndarray:
    return rng.normal(size=(n, N_FEATURES)) @ mixing + 5.0


@pytest.fixture(scope="module")
def data() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(42)
    mixing = np.eye(N_FEATURES) + 0.3 * rng.normal(size=(N_FEATURES, N_FEATURES))
    train = synthetic(3000, rng, mixing)
    normal = synthetic(500, rng, mixing)
    anomalous = synthetic(500, rng, mixing)
    anomalous[:, [2, 7, 11]] += 4 * train[:, [2, 7, 11]].std(axis=0)
    return train, normal, anomalous


@pytest.mark.parametrize(
    "model",
    [
        Mahalanobis(),
        DiagonalMahalanobis(),
        HdcScorer(mode="binary"),
        HdcScorer(mode="bipolar"),
        MultiPrototypeHdc(),
    ],
    ids=["mahalanobis", "mahalanobis-diagonal", "hdc-binary", "hdc-bipolar", "hdc-multi"],
)
def test_normal_low_anomaly_high(model: AnomalyModel, data):
    train, normal, anomalous = data
    model.fit(train)
    normal_scores, anomaly_scores = model.score(normal), model.score(anomalous)
    threshold = np.quantile(normal_scores, 0.95)
    assert np.median(anomaly_scores) > threshold
    assert np.mean(anomaly_scores > threshold) > 0.9


def test_lfsr_reference_stream():
    bits = lfsr_bits(1, 32)
    assert int("".join(map(str, bits[::-1])), 2) == 0x8A2DB6DB
    with pytest.raises(ValueError):
        lfsr_bits(0, 8)


def test_item_memory_geometry():
    dim, n_levels = 4096, 16
    mem = item_memory(0xBEEF, dim, n_levels, n_features=4)
    from_base = np.count_nonzero(mem.levels != mem.levels[0], axis=1) / dim
    assert np.all(np.diff(from_base) > 0)
    assert abs(from_base[-1] - 0.5) < 0.03
    assert abs(from_base[n_levels // 2] - 0.5 * 8 / 15) < 0.03
    ids_distance = np.count_nonzero(mem.ids[0] != mem.ids[1]) / dim
    assert abs(ids_distance - 0.5) < 0.03


def test_hdc_is_reproducible_from_seed(data):
    train, normal, _ = data
    a = HdcScorer(seed=7).fit(train).score(normal)
    b = HdcScorer(seed=7).fit(train).score(normal)
    c = HdcScorer(seed=8).fit(train).score(normal)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


def test_diagonal_mahalanobis_ignores_correlations():
    rng = np.random.default_rng(3)
    a = rng.normal(size=5000)
    train = np.stack([a, a + 0.1 * rng.normal(size=5000)], axis=1)
    # Each feature is in its normal range, but together they break the learned correlation.
    odd = np.array([[1.5, -1.5]])
    typical = np.array([[1.5, 1.5]])
    full, diagonal = Mahalanobis().fit(train), DiagonalMahalanobis().fit(train)
    assert full.score(odd)[0] > 50 * full.score(typical)[0]
    assert diagonal.score(odd)[0] == pytest.approx(diagonal.score(typical)[0], rel=0.05)


def test_one_prototype_matches_hdc_binary(data):
    train, normal, anomalous = data
    single = HdcScorer(mode="binary").fit(train)
    multi = MultiPrototypeHdc().fit(train)
    windows = np.concatenate([normal, anomalous])
    np.testing.assert_array_equal(multi.score(windows), single.score(windows))


def test_prototype_per_operating_point(data):
    """Two operating points: one averaged prototype blurs them, a prototype each keeps both."""
    train, normal, _ = data
    shift = 3 * train.std(axis=0)
    low, high = train[:1500] - shift, train[1500:] + shift
    test_low, test_high = normal[:250] - shift, normal[250:] + shift
    between = normal[:250]  # in neither mode, though inside the overall normal range
    single = HdcScorer(mode="binary").fit(np.concatenate([low, high]))
    in_mode = np.concatenate([single.score(test_low), single.score(test_high)])
    assert np.median(single.score(between)) < np.median(in_mode)

    multi = MultiPrototypeHdc().fit_groups([low, high])
    assert len(multi.prototypes) == 2
    in_mode = np.concatenate([multi.score(test_low), multi.score(test_high)])
    assert np.median(multi.score(between)) > np.quantile(in_mode, 0.95)
