import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sargam_engine.note_converter import (  # noqa: E402
    describe_tonic, parse_tonic, swara_to_devanagari, swara_to_sargam,
)
from sargam_engine.pipeline import run_pipeline  # noqa: E402
from sargam_engine.sargam_engine import SargamEngine  # noqa: E402
from synth import SR, sing  # noqa: E402

# Aaroh then avroh of Bilawal, with rests between phrases
MELODY = [
    (0, 0.9), (2, 0.35), (4, 0.35), (5, 0.35), (7, 0.9), (None, 0.6),
    (9, 0.35), (11, 0.35), (12, 1.0), (None, 0.6),
    (12, 0.35), (11, 0.35), (9, 0.35), (7, 0.7), (5, 0.35), (4, 0.35), (2, 0.35), (0, 1.2),
]
EXPECTED = ["S", "R", "G", "M", "P", "D", "N", "S'", "S'", "N", "D", "P", "M", "G", "R", "S"]


def _flat(result):
    return [t["syllable"] for phrase in result["phrase_tokens"] for t in phrase]


def _run(tmp_path, tonic_hz, user_tonic=None, melody=MELODY):
    wav = tmp_path / "song.wav"
    sf.write(wav, sing(melody, tonic_hz), SR)
    return run_pipeline(str(wav), str(tmp_path), tonic_hz=user_tonic, separate_vocals=False)


# ── conversion ────────────────────────────────────────────────────────────
def test_symbols():
    assert swara_to_sargam(0) == "S"
    assert swara_to_sargam(6) == "M^"
    assert swara_to_sargam(-1) == ".N"
    assert swara_to_sargam(-5) == ".P"
    assert swara_to_sargam(12) == "S'"
    assert swara_to_sargam(26) == "R''"
    assert swara_to_devanagari(3) == "ग॒"
    assert swara_to_devanagari(12) == "सा̇"


def test_parse_tonic():
    assert parse_tonic("auto") is None
    assert abs(parse_tonic("A4") - 440.0) < 1e-6
    assert abs(parse_tonic("D3") - 146.83) < 0.01
    assert abs(parse_tonic("Bb2") - parse_tonic("A#2")) < 1e-9
    assert parse_tonic("151.5") == 151.5
    with pytest.raises(ValueError):
        parse_tonic("H2")
    assert describe_tonic(146.83).startswith("D3")


# ── engine ────────────────────────────────────────────────────────────────
def test_vibrato_collapse_keeps_taans():
    eng = SargamEngine()
    osc = [(i * 0.1, i * 0.1 + 0.1, 4 if i % 2 else 2, 0.9) for i in range(6)]
    assert len(eng.vibrato_removal(osc)) == 1
    taan = [(i * 0.1, i * 0.1 + 0.1, p, 0.9) for i, p in enumerate([0, 2, 4, 5, 7, 9])]
    assert len(eng.vibrato_removal(taan)) == 6


def test_sustain_dots():
    eng = SargamEngine()
    toks = eng.sustain_detection([(0, 0.3, 0, 1), (0.3, 1.0, 7, 1)])
    assert toks[0]["sargam"] == "S" and toks[1]["sargam"] == "P.."


# ── full pipeline on synthetic singing ────────────────────────────────────
@pytest.mark.parametrize("tonic_hz", [146.83, 151.0, 207.65, 233.08])
def test_auto_tonic_and_notes(tmp_path, tonic_hz):
    res = _run(tmp_path, tonic_hz)
    cents_err = 1200 * np.log2(res["tonic"]["hz"] / tonic_hz)
    assert abs(cents_err) < 30, res["tonic"]
    assert _flat(res) == EXPECTED, res["notation"]
    assert res["meta"]["phrase_count"] == 3


def test_user_tonic_pitch_class_only(tmp_path):
    # user says "D" (no octave) while singing Sa at D3: octave is re-picked
    res = _run(tmp_path, 146.83, user_tonic=parse_tonic("D5"))
    assert res["tonic"]["source"] == "user"
    assert abs(res["tonic"]["hz"] - 146.83) < 0.5
    assert _flat(res) == EXPECTED


def test_komal_and_mandra(tmp_path):
    # Bhairavi-ish phrase dipping into mandra saptak: S r g M P d n | .n S
    mel = [(0, 0.5), (1, 0.35), (3, 0.35), (5, 0.35), (7, 0.8), (8, 0.35), (10, 0.35),
           (7, 0.6), (None, 0.6), (-2, 0.4), (0, 1.2)]
    res = _run(tmp_path, 160.0, user_tonic=160.0, melody=mel)
    assert _flat(res) == ["S", "r", "g", "M", "P", "d", "n", "P", ".n", "S"]


def test_with_tanpura_drone(tmp_path):
    """Voice over a quieter Sa/Pa drone (no source separation)."""
    tonic = 155.0
    voice = sing(MELODY, tonic)
    t = np.arange(len(voice)) / SR
    drone = sum(0.5 ** k * (np.sin(2 * np.pi * tonic / 2 * (k + 1) * t)
                            + np.sin(2 * np.pi * tonic * 1.5 / 2 * (k + 1) * t)) for k in range(4))
    mix = voice + 0.12 * drone / np.max(np.abs(drone))
    wav = tmp_path / "mix.wav"
    sf.write(wav, (mix / np.max(np.abs(mix)) * 0.8).astype(np.float32), SR)
    res = run_pipeline(str(wav), str(tmp_path), separate_vocals=False)
    assert abs(1200 * np.log2(res["tonic"]["hz"] / tonic)) < 30
    got = _flat(res)
    matches = sum(a == b for a, b in zip(got, EXPECTED))
    assert matches >= len(EXPECTED) - 2, res["notation"]


def test_api_job_flow(tmp_path):
    import time
    from fastapi.testclient import TestClient
    import main

    wav = tmp_path / "s.wav"
    sf.write(wav, sing(MELODY, 146.83), SR)
    client = TestClient(main.app)
    assert client.get("/health").json()["status"] == "ok"
    with open(wav, "rb") as f:
        r = client.post("/jobs", files={"file": ("s.wav", f, "audio/wav")},
                        data={"tonic": "auto", "separate": "false"})
    job_id = r.json()["job_id"]
    for _ in range(120):
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.25)
    assert job["status"] == "done", job
    assert job["result"]["tonic"]["western"].startswith("D3")
    bad = client.post("/jobs", files={"file": ("x.txt", b"hi", "text/plain")})
    assert bad.status_code == 400
