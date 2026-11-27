"""
Sargam AI – audio pipeline

  1. Load + normalise           (librosa, 16 kHz mono)
  2. Vocal separation           (Demucs, optional – skipped if not installed)
  3. Vocal pitch tracking       (torchcrepe if installed, else pyin)
  4. Tonic (Sa) identification  (user value, Essentia, or built-in histogram)
  5. Contour → swara events     (hysteresis segmentation relative to Sa)
  6. Sargam Engine              (cleanup, sustain dots, phrases, formatting)
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import numpy as np
import soundfile as sf

from .note_converter import describe_tonic
from .pitch import SR, contour_to_notes, load_mono, track_pitch
from .sargam_engine import SargamEngine
from .tonic import estimate_tonic_essentia, estimate_tonic_from_f0, place_tonic_octave

ProgressFn = Callable[[str], None]


def demucs_available() -> bool:
    return importlib.util.find_spec("demucs") is not None


def normalize_audio(input_path: str, output_path: str) -> np.ndarray:
    y = load_mono(input_path, SR)
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0:
        y = y / peak * 0.95
    sf.write(output_path, y, SR)
    return y


def extract_vocals(input_wav: str, job_dir: str) -> Optional[str]:
    """Run Demucs (htdemucs, vocals stem). Returns path or None."""
    if not demucs_available():
        return None
    try:
        result = subprocess.run(
            [sys.executable, "-m", "demucs", "--two-stems", "vocals",
             "-n", "htdemucs", "-o", job_dir, input_wav],
            capture_output=True, text=True, timeout=900,
        )
        if result.returncode != 0:
            print(f"[DEMUCS WARN] {result.stderr[-2000:]}")
            return None
        stem = Path(job_dir) / "htdemucs" / Path(input_wav).stem / "vocals.wav"
        return str(stem) if stem.exists() else None
    except Exception as e:
        print(f"[DEMUCS FALLBACK] {e}")
        return None


def run_pipeline(
    input_path: str,
    job_dir: str,
    tonic_hz: Optional[float] = None,
    separate_vocals: bool = True,
    pitch_backend: str = "auto",
    progress: Optional[ProgressFn] = None,
) -> Dict[str, Any]:
    report = progress or (lambda stage: None)

    report("normalizing")
    norm_wav = os.path.join(job_dir, "normalized.wav")
    y = normalize_audio(input_path, norm_wav)
    if y.size < SR // 2:
        raise ValueError("Audio is too short (needs at least half a second).")

    vocal_wav = None
    if separate_vocals:
        report("extracting_vocals")
        vocal_wav = extract_vocals(norm_wav, job_dir)
    vocals = load_mono(vocal_wav, SR) if vocal_wav else y

    report("detecting_pitch")
    times, f0, conf = track_pitch(vocals, SR, backend=pitch_backend)

    report("detecting_tonic")
    if tonic_hz is not None:
        tonic = place_tonic_octave(tonic_hz, f0)
        tonic_source, tonic_strength = "user", 1.0
    else:
        tonic = estimate_tonic_essentia(norm_wav)
        tonic_source, tonic_strength = "essentia", 1.0
        if tonic is not None:
            tonic = place_tonic_octave(tonic, f0)
        else:
            tonic, tonic_strength = estimate_tonic_from_f0(f0, conf)
            tonic_source = "histogram"

    if tonic is None:
        return _empty("No pitched singing detected. Try a clearer recording with a prominent melody.")

    report("converting")
    events = contour_to_notes(times, f0, conf, tonic)
    result = SargamEngine().process(events)
    result["tonic"] = {
        "hz": round(float(tonic), 2),
        "western": describe_tonic(tonic),
        "source": tonic_source,
        "confidence": round(float(tonic_strength), 2),
    }
    result["meta"]["vocal_separation"] = bool(vocal_wav)
    return result


def _empty(msg: str) -> Dict[str, Any]:
    return {
        "notation": msg, "notation_devanagari": "", "phrases": [],
        "phrases_devanagari": [], "phrase_tokens": [], "tonic": None,
        "meta": {"note_count": 0, "phrase_count": 0, "duration": 0.0, "legend": ""},
    }
