"""
Monophonic vocal pitch tracking + contour → note segmentation.

Why not Basic Pitch?  Basic Pitch is a *polyphonic* transcriber tuned to
Western equal-tempered instruments: it emits overlapping notes, harmonics and
octave ghosts, and it quantises to MIDI before we know the singer's Sa.  For a
single sung melody we want one f0 value per frame, in Hz, so we can measure it
against the detected tonic.

Backends (picked automatically, best first):
  - torchcrepe  (optional `pip install torchcrepe`)  – neural, robust
  - librosa.pyin                                      – always available
"""

from typing import List, Tuple

import numpy as np

SR = 16000
HOP = 160            # 10 ms frames
FMIN = 65.0          # ~C2
FMAX = 1050.0        # ~C6

# NoteEvent = (start_sec, end_sec, swara_index, confidence)
NoteEvent = Tuple[float, float, int, float]


def load_mono(path: str, sr: int = SR) -> np.ndarray:
    import librosa
    y, _ = librosa.load(path, sr=sr, mono=True)
    return y


def track_pitch(y: np.ndarray, sr: int = SR, backend: str = "auto"):
    """
    Returns (times, f0_hz, confidence).  f0 is NaN where unvoiced.
    """
    if backend in ("auto", "crepe"):
        try:
            return _track_crepe(y, sr)
        except ImportError:
            if backend == "crepe":
                raise
        except Exception as e:  # pragma: no cover - optional dependency
            print(f"[PITCH] torchcrepe failed ({e}); falling back to pyin")
    return _track_pyin(y, sr)


def _track_pyin(y: np.ndarray, sr: int):
    import librosa
    f0, voiced_flag, voiced_prob = librosa.pyin(
        y, fmin=FMIN, fmax=FMAX, sr=sr,
        frame_length=1024, hop_length=HOP,
    )
    f0 = np.where(voiced_flag, f0, np.nan)
    times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=HOP)
    return times, f0.astype(float), np.nan_to_num(voiced_prob).astype(float)


def _track_crepe(y: np.ndarray, sr: int):  # pragma: no cover - optional
    import torch
    import torchcrepe

    audio = torch.tensor(y, dtype=torch.float32)[None]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    f0, periodicity = torchcrepe.predict(
        audio, sr, HOP, FMIN, FMAX, model="full",
        return_periodicity=True, batch_size=1024, device=device,
    )
    periodicity = torchcrepe.filter.median(periodicity, 3)
    f0 = torchcrepe.filter.mean(f0, 3)
    f0 = f0[0].cpu().numpy().astype(float)
    conf = periodicity[0].cpu().numpy().astype(float)
    # silence gate + periodicity threshold
    rms = np.sqrt(np.convolve(y ** 2, np.ones(HOP) / HOP, mode="same"))[::HOP]
    rms = np.pad(rms, (0, max(0, len(f0) - len(rms))))[: len(f0)]
    voiced = (conf > 0.5) & (rms > 0.01 * (rms.max() + 1e-9))
    f0 = np.where(voiced, f0, np.nan)
    times = np.arange(len(f0)) * HOP / sr
    return times, f0, conf


def _median_smooth(x: np.ndarray, k: int) -> np.ndarray:
    if k <= 1 or len(x) < k:
        return x
    pad = k // 2
    xp = np.pad(x, pad, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(xp, k)
    return np.median(windows, axis=1)


def contour_to_notes(
    times: np.ndarray,
    f0: np.ndarray,
    confidence: np.ndarray,
    tonic_hz: float,
    hysteresis: float = 0.6,
    min_change_frames: int = 5,
    max_gap_frames: int = 3,
) -> List[NoteEvent]:
    """
    Turn a continuous f0 contour into discrete swara events relative to Sa.

    Indian singing glides (meend) and oscillates (gamak/andolan) constantly,
    so plain rounding produces a storm of flickering notes.  Instead we use
    hysteresis: the current swara is kept until the pitch has moved more than
    `hysteresis` semitones away from its centre for at least
    `min_change_frames` frames (50 ms).  Short unvoiced dropouts
    (≤ `max_gap_frames`) inside a note are bridged.
    """
    f0 = np.asarray(f0, dtype=float)
    voiced = np.isfinite(f0) & (f0 > 0)
    if not voiced.any():
        return []

    # Bridge tiny unvoiced holes (consonants, tracker glitches)
    v = voiced.copy()
    i = 0
    n = len(v)
    while i < n:
        if not v[i]:
            j = i
            while j < n and not v[j]:
                j += 1
            if 0 < i and j < n and (j - i) <= max_gap_frames:
                f0[i:j] = np.interp(np.arange(i, j), [i - 1, j], [f0[i - 1], f0[j]])
                v[i:j] = True
            i = j
        else:
            i += 1

    semis = np.full(n, np.nan)
    semis[v] = 12.0 * np.log2(f0[v] / tonic_hz)
    frame_dt = float(times[1] - times[0]) if len(times) > 1 else HOP / SR

    events: List[NoteEvent] = []
    i = 0
    while i < n:
        if not v[i]:
            i += 1
            continue
        j = i
        while j < n and v[j]:
            j += 1
        seg = _median_smooth(semis[i:j], 5)
        seg_conf = confidence[i:j]

        current = int(np.round(seg[0]))
        start = 0
        pending = None
        pending_start = 0
        for k in range(1, len(seg)):
            s = seg[k]
            if abs(s - current) > hysteresis:
                cand = int(np.round(s))
                if pending == cand:
                    if k - pending_start + 1 >= min_change_frames:
                        _emit(events, times, i, start, pending_start, current, seg_conf, frame_dt)
                        current, start, pending = cand, pending_start, None
                else:
                    pending, pending_start = cand, k
            else:
                pending = None
        _emit(events, times, i, start, len(seg), current, seg_conf, frame_dt)
        i = j

    return events


def _emit(events, times, offset, a, b, swara, conf, dt):
    if b <= a:
        return
    start = float(times[offset + a])
    end = float(times[offset + b - 1]) + dt
    events.append((start, end, int(swara), float(np.mean(conf[a:b]))))
