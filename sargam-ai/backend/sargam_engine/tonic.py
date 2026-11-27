"""
Tonic (Sa) identification.

In Indian music every note is relative to the performer's Sa, so getting the
tonic right matters more than any other step.  Two strategies:

1. Essentia's TonicIndianArtMusic (Salamon, Gulati & Serra, ISMIR 2012) – a
   multipitch-salience method designed for this exact problem.  Used when the
   optional `essentia` package is installed and the full mix is available
   (it relies on the drone/tanpura and accompaniment, so give it the mix).

2. A built-in pitch-histogram method on the extracted vocal f0:
     - fold every voiced frame into one octave (10-cent bins)
     - smooth, then score each candidate as  H[Sa] + 0.6·H[Pa] + 0.25·H[Ma]
       (Sa and Pa are the two fixed, most-visited swaras)
     - refine the peak with parabolic interpolation (so a Sa at 147.6 Hz is
       found as 147.6, not snapped to D3 = 146.8)
     - choose the octave so the melody mostly sits at or above Sa
"""

from typing import Optional, Tuple

import numpy as np

REF_HZ = 55.0          # reference for cents (A1)
BIN_CENTS = 10
N_BINS = 1200 // BIN_CENTS


def _folded_histogram(f0: np.ndarray, weights: Optional[np.ndarray]) -> np.ndarray:
    cents = 1200.0 * np.log2(f0 / REF_HZ)
    bins = np.floor((cents % 1200.0) / BIN_CENTS).astype(int) % N_BINS
    hist = np.bincount(bins, weights=weights, minlength=N_BINS).astype(float)
    # circular gaussian smoothing (sigma ≈ 25 cents)
    kernel_x = np.arange(-7, 8)
    kernel = np.exp(-0.5 * (kernel_x * BIN_CENTS / 25.0) ** 2)
    kernel /= kernel.sum()
    padded = np.concatenate([hist[-7:], hist, hist[:7]])
    return np.convolve(padded, kernel, mode="valid")


def _refine_peak(hist: np.ndarray, idx: int) -> float:
    """Parabolic interpolation around a histogram peak → fractional bin."""
    l, c, r = hist[(idx - 1) % N_BINS], hist[idx], hist[(idx + 1) % N_BINS]
    denom = l - 2 * c + r
    offset = 0.0 if denom == 0 else 0.5 * (l - r) / denom
    return idx + float(np.clip(offset, -0.5, 0.5))


def estimate_tonic_from_f0(
    f0: np.ndarray,
    confidence: Optional[np.ndarray] = None,
) -> Tuple[Optional[float], float]:
    """
    Estimate Sa from a vocal f0 contour (Hz, NaN = unvoiced).
    Returns (tonic_hz, strength 0..1).  tonic_hz is None if there is too
    little voiced audio.
    """
    f0 = np.asarray(f0, dtype=float)
    mask = np.isfinite(f0) & (f0 > 40)
    if mask.sum() < 50:
        return None, 0.0

    voiced = f0[mask]
    weights = None if confidence is None else np.asarray(confidence, float)[mask]
    hist = _folded_histogram(voiced, weights)

    pa = 700 // BIN_CENTS
    ma = 500 // BIN_CENTS
    score = hist + 0.6 * np.roll(hist, -pa) + 0.25 * np.roll(hist, -ma)
    best = int(np.argmax(score))
    frac_bin = _refine_peak(hist, best)
    pitch_class_cents = (frac_bin + 0.5) * BIN_CENTS

    # Octave choice: tonic is the highest Sa at or below (median − 2 semitones)
    # i.e. the melody predominantly lives in the madhya saptak above Sa.
    median_cents = 1200.0 * np.log2(np.median(voiced) / REF_HZ)
    octave = np.floor((median_cents + 200.0 - pitch_class_cents) / 1200.0)
    tonic_cents = pitch_class_cents + 1200.0 * octave
    tonic_hz = float(REF_HZ * 2 ** (tonic_cents / 1200.0))

    # Confidence = margin over the best rival candidate ≥ 1 semitone away
    dist = np.abs(((np.arange(N_BINS) - best) + N_BINS // 2) % N_BINS - N_BINS // 2)
    rival = float(score[dist >= 100 // BIN_CENTS].max())
    strength = 1.0 - rival / (float(score[best]) + 1e-9)
    return tonic_hz, float(np.clip(strength, 0.0, 1.0))


def place_tonic_octave(tonic_hz: float, f0: np.ndarray) -> float:
    """Move a user-given tonic pitch class into the octave that fits the melody."""
    f0 = np.asarray(f0, dtype=float)
    voiced = f0[np.isfinite(f0) & (f0 > 40)]
    if voiced.size == 0:
        return tonic_hz
    median = float(np.median(voiced))
    # shift by octaves until median sits in [Sa·2^(-2/12), Sa·2^(10/12))
    while tonic_hz > median * 2 ** (2 / 12):
        tonic_hz /= 2
    while tonic_hz * 2 <= median * 2 ** (2 / 12):
        tonic_hz *= 2
    return tonic_hz


def estimate_tonic_essentia(mix_wav: str) -> Optional[float]:
    """Use Essentia's TonicIndianArtMusic if installed; otherwise None."""
    try:
        import essentia.standard as es  # type: ignore
    except Exception:
        return None
    try:
        audio = es.MonoLoader(filename=mix_wav, sampleRate=44100)()
        hz = float(es.TonicIndianArtMusic()(audio))
        return hz if 40 < hz < 1000 else None
    except Exception as e:  # pragma: no cover - depends on optional lib
        print(f"[TONIC] essentia failed: {e}")
        return None
