"""Random bit flips in a trained model's memory, to see how detection degrades as memory fails.

Each stored bit flips independently with probability `rate`, once, after learning. The flips hit
everything a model reads while scoring:

- Mahalanobis: the mean, 1/std and the precision matrix, as float32, the precision's storage type
  on the node.
- HDC binary: the prototype, the quantizer's lower edges and widths as float32, and the whole item
  memory (feature IDs, level patterns and the tiebreak pattern), which the FPGA keeps in SPRAM.
  That is about four times as many bits as Mahalanobis, so HDC takes more flips at a given rate.
"""

import numpy as np

from mhm.models.hdc import HdcScorer, ItemMemory
from mhm.models.mahalanobis import Mahalanobis


def flip_float32(values: np.ndarray, rate: float, rng: np.random.Generator) -> np.ndarray:
    """Store values as float32, flip each bit with probability rate, and read them back."""
    words = np.array(values, dtype=np.float32).view(np.uint32).ravel()
    n_bits = words.size * 32
    hits = rng.choice(n_bits, size=rng.binomial(n_bits, rate), replace=False)
    np.bitwise_xor.at(words, hits // 32, np.left_shift(np.uint32(1), (hits % 32).astype(np.uint32)))
    with np.errstate(invalid="ignore"):  # a flip can make a signaling NaN, which is expected
        return words.view(np.float32).reshape(np.shape(values)).astype(np.float64)


def flip_bits(bits: np.ndarray, rate: float, rng: np.random.Generator) -> np.ndarray:
    """Flip each element of a 0/1 uint8 array with probability rate."""
    return bits ^ (rng.random(bits.shape) < rate).astype(np.uint8)


def corrupt_mahalanobis(model: Mahalanobis, rate: float, rng: np.random.Generator) -> Mahalanobis:
    """A copy of a fitted model with bit errors in its mean, 1/std and precision matrix."""
    out = Mahalanobis(ridge=model.ridge)
    out.mean = flip_float32(model.mean, rate, rng)
    with np.errstate(divide="ignore", over="ignore"):
        out.std = 1 / flip_float32(1 / model.std, rate, rng)
    out.precision = flip_float32(model.precision, rate, rng)
    return out


class CorruptedHdc(HdcScorer):
    """HDC binary whose stored state was corrupted; a NaN quantizer edge reads as level 0.

    A flipped exponent bit can turn a quantizer edge into NaN or infinity. The node's C++ would
    then cast NaN to an integer, which C++ leaves undefined, so this takes level 0 as the outcome.
    """

    def quantize(self, x: np.ndarray) -> np.ndarray:
        with np.errstate(invalid="ignore", over="ignore", divide="ignore"):
            q = np.floor((x - self.lo) / self.width * self.n_levels)
        q = np.nan_to_num(q, nan=0.0, posinf=self.n_levels - 1, neginf=0.0)
        return np.clip(q, 0, self.n_levels - 1).astype(np.intp)


def corrupt_hdc(model: HdcScorer, rate: float, rng: np.random.Generator) -> CorruptedHdc:
    """A copy of a fitted binary HDC model with bit errors in all of its stored state."""
    if model.mode != "binary":
        raise ValueError("only the binary model, the one the FPGA runs, is corrupted here")
    out = CorruptedHdc(
        dim=model.dim,
        n_levels=model.n_levels,
        mode="binary",
        seed=model.seed,
        range_sigma=model.range_sigma,
        chunk=model.chunk,
    )
    memory = model.memory
    out.memory = ItemMemory(
        flip_bits(memory.ids, rate, rng),
        flip_bits(memory.levels, rate, rng),
        flip_bits(memory.tiebreak, rate, rng),
    )
    out.lo = flip_float32(model.lo, rate, rng)
    out.width = flip_float32(model.width, rate, rng)
    out.bound = out.memory.ids[:, None, :] ^ out.memory.levels[None, :, :]
    out.prototype = flip_bits(model.prototype, rate, rng)
    return out


def finite_scores(scores: np.ndarray) -> np.ndarray:
    """Scores as a threshold sees them: NaN never exceeds one, so it ranks lowest; inf stays."""
    return np.nan_to_num(scores, nan=-np.finfo(np.float64).max)


def stored_bits(model: Mahalanobis | HdcScorer) -> int:
    """How many stored bits the corruption above can hit."""
    if isinstance(model, Mahalanobis):
        return 32 * (model.mean.size + model.std.size + model.precision.size)
    memory = model.memory
    patterns = memory.ids.size + memory.levels.size + memory.tiebreak.size + model.prototype.size
    return patterns + 32 * (model.lo.size + model.width.size)
