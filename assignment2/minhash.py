"""Deterministic MinHash signatures and approximate similarity search."""

from collections.abc import Iterator, Sequence
from hashlib import shake_128
from struct import Struct


NUM_HASHES = 128
Signature = tuple[int, ...]

_HASH_VALUES = Struct(f">{NUM_HASHES}Q")
_EMPTY_SIGNATURE = (1 << 64,) * NUM_HASHES


def word_shingles(text: str) -> set[str]:
    """Return distinct three-word shingles split on whitespace, in word order."""
    words = text.split()
    return {" ".join(words[i:i + 3]) for i in range(len(words) - 2)}


def minhash_signature(text: str) -> Signature:
    """Return the minimum hash value at each of the 128 positions."""
    minima = list(_EMPTY_SIGNATURE)
    for shingle in word_shingles(text):
        # Each 64-bit slice of the SHAKE output defines a separate hash function.
        digest = shake_128(shingle.encode("utf-8")).digest(_HASH_VALUES.size)
        for position, value in enumerate(_HASH_VALUES.unpack(digest)):
            if value < minima[position]:
                minima[position] = value
    return tuple(minima)


def _validate_signature(signature: Sequence[int]) -> None:
    if len(signature) != NUM_HASHES:
        raise ValueError(f"A MinHash signature must contain {NUM_HASHES} values")


def estimate_similarity(left: Sequence[int], right: Sequence[int]) -> float:
    """Estimate Jaccard similarity, with a score of 1.0 for two empty sets."""
    _validate_signature(left)
    _validate_signature(right)
    return sum(a == b for a, b in zip(left, right)) / NUM_HASHES


class LSHIndex:
    """Index signatures by band and rank the matches by estimated similarity.

    A query considers only signatures that share a complete band with it.
    """

    def __init__(self, bands: int = 16) -> None:
        if bands <= 0 or NUM_HASHES % bands != 0:
            raise ValueError(f"bands must be a positive divisor of {NUM_HASHES}")
        self._rows_per_band = NUM_HASHES // bands
        self._signatures: dict[str, Signature] = {}
        self._buckets: dict[tuple[int, Signature], set[str]] = {}

    def _band_keys(self, signature: Signature) -> Iterator[tuple[int, Signature]]:
        for start in range(0, NUM_HASHES, self._rows_per_band):
            yield start, signature[start:start + self._rows_per_band]

    def add(self, item_id: str, signature: Sequence[int]) -> None:
        """Index a signature under a unique ID. Skip signatures with no shingles.

        Adding the same ID and signature again has no effect.
        """
        _validate_signature(signature)
        signature = tuple(signature)
        if signature == _EMPTY_SIGNATURE:
            return
        if item_id in self._signatures:
            if self._signatures[item_id] != signature:
                raise ValueError(f"Item {item_id!r} already has a different signature")
            return

        self._signatures[item_id] = signature
        for band in self._band_keys(signature):
            self._buckets.setdefault(band, set()).add(item_id)

    def query(
        self, signature: Sequence[int], *, threshold: float = 0.8
    ) -> list[tuple[str, float]]:
        """Return (item_id, similarity) pairs ordered by score, then ID."""
        _validate_signature(signature)
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        signature = tuple(signature)
        if signature == _EMPTY_SIGNATURE:
            return []

        candidates: set[str] = set()
        for band in self._band_keys(signature):
            candidates.update(self._buckets.get(band, ()))

        matches = []
        for item_id in candidates:
            score = estimate_similarity(signature, self._signatures[item_id])
            if score >= threshold:
                matches.append((item_id, score))
        return sorted(matches, key=lambda match: (-match[1], match[0]))
