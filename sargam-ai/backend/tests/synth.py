"""Synthetic 'singer' for tests: harmonic voice with vibrato and meend."""
import numpy as np

SR = 16000


def sing(swaras, tonic_hz, vibrato_cents=35.0, glide=0.05, gap_after=None, sr=SR):
    """
    swaras: list of (swara_index or None for rest, seconds)
    Returns float32 audio.
    """
    gap_after = gap_after or {}
    f_track, amp_track = [], []
    prev_f = None
    for idx, (sw, dur) in enumerate(swaras):
        n = int(dur * sr)
        if sw is None:
            f_track.append(np.zeros(n)); amp_track.append(np.zeros(n)); prev_f = None
            continue
        f = tonic_hz * 2 ** (sw / 12)
        t = np.arange(n) / sr
        target = np.full(n, f)
        g = min(int(glide * sr), n // 3)
        if prev_f is not None and g > 0:  # meend into the note
            target[:g] = np.geomspace(prev_f, f, g)
        vib = 2 ** (vibrato_cents * np.sin(2 * np.pi * 5.5 * t) / 1200)
        f_track.append(target * vib)
        env = np.ones(n)
        a = min(int(0.02 * sr), n // 4)
        env[:a] = np.linspace(0, 1, a); env[-a:] = np.linspace(1, 0, a)
        amp_track.append(env)
        prev_f = f
    f0 = np.concatenate(f_track)
    amp = np.concatenate(amp_track)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    y = sum((0.6 ** k) * np.sin((k + 1) * phase) for k in range(6))
    y = y * amp
    y += 0.003 * np.random.default_rng(0).standard_normal(len(y))
    return (0.8 * y / np.max(np.abs(y))).astype(np.float32)
