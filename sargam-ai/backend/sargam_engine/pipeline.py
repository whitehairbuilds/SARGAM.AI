"""
Sargam AI – Audio Pipeline Orchestrator
Stages:
  1. Audio normalization (librosa)
  2. Vocal extraction (Demucs)
  3. Pitch detection (Basic Pitch)
  4. Note event extraction
  5. Sargam Engine processing
  6. Phrase segmentation
  7. Human-readable formatting
"""

import os
import subprocess
import numpy as np
import librosa
import soundfile as sf
from pathlib import Path
from typing import Dict, Any

from .note_converter import midi_to_sargam
from .sargam_engine import SargamEngine


# ─────────────────────────────────────────────────────────────────────────────
# 1. AUDIO NORMALIZATION
# ─────────────────────────────────────────────────────────────────────────────

def normalize_audio(input_path: str, output_path: str, target_sr: int = 22050) -> str:
    """Load, resample, convert to mono, peak-normalize, save as WAV."""
    y, sr = librosa.load(input_path, sr=target_sr, mono=True)
    peak = np.max(np.abs(y))
    if peak > 0:
        y = y / peak * 0.95
    sf.write(output_path, y, target_sr)
    return output_path


# ─────────────────────────────────────────────────────────────────────────────
# 2. VOCAL EXTRACTION (Demucs)
# ─────────────────────────────────────────────────────────────────────────────

def extract_vocals(input_wav: str, job_dir: str) -> str:
    """
    Run Demucs htdemucs model to separate vocals.
    Returns path to the vocals stem.
    Falls back to input if Demucs is not available.
    """
    try:
        result = subprocess.run(
            [
                "python", "-m", "demucs",
                "--two-stems", "vocals",
                "-n", "htdemucs",
                "-o", job_dir,
                "--mp3",
                input_wav,
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode != 0:
            print(f"[DEMUCS WARN] {result.stderr}")
            return _fallback_vocals(input_wav, job_dir)

        # Demucs outputs: <job_dir>/htdemucs/<stem_name>/vocals.mp3
        stem_name = Path(input_wav).stem
        vocals_mp3 = Path(job_dir) / "htdemucs" / stem_name / "vocals.mp3"
        if vocals_mp3.exists():
            # Convert to wav
            vocals_wav = str(Path(job_dir) / "vocals.wav")
            y, sr = librosa.load(str(vocals_mp3), sr=22050, mono=True)
            sf.write(vocals_wav, y, sr)
            return vocals_wav

        return _fallback_vocals(input_wav, job_dir)

    except (subprocess.TimeoutExpired, FileNotFoundError, Exception) as e:
        print(f"[DEMUCS FALLBACK] {e}")
        return _fallback_vocals(input_wav, job_dir)


def _fallback_vocals(input_wav: str, job_dir: str) -> str:
    """
    Fallback: apply a simple harmonic-percussive separation and keep harmonic
    component as a proxy for melodic content.
    """
    y, sr = librosa.load(input_wav, sr=22050, mono=True)
    y_harmonic, _ = librosa.effects.hpss(y, margin=3.0)
    out = str(Path(job_dir) / "vocals_harmonic.wav")
    sf.write(out, y_harmonic, sr)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 3. PITCH DETECTION (Basic Pitch)
# ─────────────────────────────────────────────────────────────────────────────

def detect_pitch_basic_pitch(vocal_wav: str, job_dir: str) -> list:
    """
    Use Spotify Basic Pitch for pitch detection.
    Returns list of note events: [(start_time, end_time, pitch_midi, amplitude), ...]
    Falls back to librosa pyin if Basic Pitch is unavailable.
    """
    try:
        from basic_pitch.inference import predict
        from basic_pitch import ICASSP_2022_MODEL_PATH

        model_output, midi_data, note_events = predict(vocal_wav)
        events = []
        for note in note_events:
            start_time, end_time, pitch_midi, amplitude, _ = note
            events.append((float(start_time), float(end_time), int(pitch_midi), float(amplitude)))
        return events

    except ImportError:
        print("[BASIC PITCH FALLBACK] basic_pitch not installed, using librosa pyin")
        return _pyin_pitch_detection(vocal_wav)
    except Exception as e:
        print(f"[BASIC PITCH ERROR] {e}, falling back to pyin")
        return _pyin_pitch_detection(vocal_wav)


def _pyin_pitch_detection(vocal_wav: str) -> list:
    """
    Fallback pitch detection using librosa pyin.
    Returns note events in the same format.
    """
    y, sr = librosa.load(vocal_wav, sr=22050, mono=True)
    hop_length = 512
    frame_length = 2048

    f0, voiced_flag, voiced_probs = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
        hop_length=hop_length,
        frame_length=frame_length,
    )

    times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop_length)

    # Group consecutive voiced frames into note events
    events = []
    in_note = False
    note_start = 0.0
    note_freqs = []

    for i, (t, freq, voiced) in enumerate(zip(times, f0, voiced_flag)):
        if voiced and freq is not None and not np.isnan(freq):
            if not in_note:
                in_note = True
                note_start = t
                note_freqs = [freq]
            else:
                note_freqs.append(freq)
        else:
            if in_note and note_freqs:
                avg_freq = np.median(note_freqs)
                midi = int(round(librosa.hz_to_midi(avg_freq)))
                duration = t - note_start
                if duration >= 0.05:  # min 50ms
                    events.append((note_start, t, midi, 0.8))
                in_note = False
                note_freqs = []

    if in_note and note_freqs:
        avg_freq = np.median(note_freqs)
        midi = int(round(librosa.hz_to_midi(avg_freq)))
        end_t = times[-1]
        if end_t - note_start >= 0.05:
            events.append((note_start, end_t, midi, 0.8))

    return events


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

def run_pipeline(input_path: str, job_dir: str) -> Dict[str, Any]:
    print(f"[PIPELINE] Starting job: {input_path}")

    # Stage 1: Normalize
    norm_wav = os.path.join(job_dir, "normalized.wav")
    normalize_audio(input_path, norm_wav)
    print("[PIPELINE] Stage 1 done: normalization")

    # Stage 2: Vocal extraction
    vocal_wav = extract_vocals(norm_wav, job_dir)
    print(f"[PIPELINE] Stage 2 done: vocal extraction → {vocal_wav}")

    # Stage 3: Pitch detection
    note_events = detect_pitch_basic_pitch(vocal_wav, job_dir)
    print(f"[PIPELINE] Stage 3 done: {len(note_events)} note events detected")

    if not note_events:
        return {
            "notation": "No pitched notes detected. Try a clearer recording with prominent melody.",
            "phrases": [],
            "meta": {"note_count": 0, "duration": 0.0},
        }

    # Stage 4–7: Sargam Engine
    engine = SargamEngine()
    result = engine.process(note_events, vocal_wav)
    print("[PIPELINE] Stage 4-7 done: Sargam Engine complete")

    return result
