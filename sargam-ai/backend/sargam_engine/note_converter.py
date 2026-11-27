"""
Pitch → Indian Sargam converter.

Everything here works on *swara index*: the number of semitones above the
singer's Sa (tonic).  0 = Sa, 7 = Pa, 12 = upper Sa, -5 = lower Pa, ...

Sa is NOT fixed to C any more – the pipeline detects the singer's tonic (or
takes it from the user) and measures every note relative to it, which is how
Indian music is actually notated.

Latin symbols (Bhatkhande-style, ASCII friendly):
  S r R g G M M^ P d D n N
  lower octave  : .S  .N  (dot before)
  upper octave  : S'  R'  (apostrophe after)
Devanagari: सा रे ग म प ध नि, komal = underline (॒), teevra = stroke (॑),
  lower octave = dot below (̣), upper octave = dot above (̇)
"""

import math
from typing import Optional

SEMITONE_TO_SARGAM = {
    0: "S", 1: "r", 2: "R", 3: "g", 4: "G", 5: "M",
    6: "M^", 7: "P", 8: "d", 9: "D", 10: "n", 11: "N",
}

SEMITONE_TO_DEVANAGARI = {
    0: "सा", 1: "रे॒", 2: "रे", 3: "ग॒", 4: "ग", 5: "म",
    6: "म॑", 7: "प", 8: "ध॒", 9: "ध", 10: "नि॒", 11: "नि",
}

SEMITONE_TO_NAME = {
    0: "Sa", 1: "Komal Re", 2: "Shuddh Re", 3: "Komal Ga", 4: "Shuddh Ga",
    5: "Shuddh Ma", 6: "Teevra Ma", 7: "Pa", 8: "Komal Dha", 9: "Shuddh Dha",
    10: "Komal Ni", 11: "Shuddh Ni",
}

WESTERN_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Middle Sa = MIDI 60 when Sa is C (kept for backwards compatibility)
MIDDLE_SA_MIDI = 60


def split_index(swara_index: int):
    """Return (semitone class 0-11, octave offset) for a swara index."""
    return swara_index % 12, swara_index // 12


def swara_to_sargam(swara_index: int) -> str:
    """Swara index → Latin sargam with octave markers ('.N', 'S', "P'")."""
    semitone, octave = split_index(swara_index)
    syllable = SEMITONE_TO_SARGAM[semitone]
    if octave > 0:
        return syllable + "'" * octave
    if octave < 0:
        return "." * (-octave) + syllable
    return syllable


def swara_to_devanagari(swara_index: int) -> str:
    """Swara index → Devanagari sargam with Bhatkhande octave dots."""
    semitone, octave = split_index(swara_index)
    syl = SEMITONE_TO_DEVANAGARI[semitone]
    if octave > 0:
        return syl + "̇" * octave      # combining dot above (taar saptak)
    if octave < 0:
        return syl + "̣" * (-octave)   # combining dot below (mandra saptak)
    return syl


def midi_to_sargam(midi_note: int, sa_midi: int = MIDDLE_SA_MIDI) -> str:
    """Backwards-compatible helper: MIDI note → sargam, given Sa's MIDI note."""
    if not (0 <= midi_note <= 127):
        return "?"
    return swara_to_sargam(int(midi_note) - int(sa_midi))


def get_semitone_class(swara_index: int) -> int:
    return swara_index % 12


def hz_to_midi(hz: float) -> float:
    return 69.0 + 12.0 * math.log2(hz / 440.0)


def describe_tonic(hz: float) -> str:
    """'D3 (+12 cents)' style description of a tonic frequency."""
    midi = hz_to_midi(hz)
    nearest = int(round(midi))
    cents = int(round((midi - nearest) * 100))
    name = WESTERN_NAMES[nearest % 12] + str(nearest // 12 - 1)
    if cents == 0:
        return name
    return f"{name} ({cents:+d} cents)"


def parse_tonic(value: Optional[str]) -> Optional[float]:
    """
    Parse a user-supplied tonic.  Accepts:
      - a frequency in Hz:        "146.8"
      - a note name with octave:  "D3", "C#4", "Bb2"
      - a bare note name:         "D"  (placed in octave 3, a typical male Sa;
                                        the pipeline re-picks the octave
                                        from the melody's range)
    Returns Hz, or None for "auto"/empty.
    """
    if value is None:
        return None
    v = value.strip()
    if not v or v.lower() == "auto":
        return None
    try:
        hz = float(v)
        if 40.0 <= hz <= 1000.0:
            return hz
        raise ValueError
    except ValueError:
        pass

    flats = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
    name = v[0].upper() + v[1:]
    letter = name[:2] if len(name) > 1 and name[1] in "#b" else name[:1]
    rest = name[len(letter):]
    letter = flats.get(letter, letter)
    if letter not in WESTERN_NAMES:
        raise ValueError(f"Could not understand tonic '{value}'")
    octave = int(rest) if rest.strip("-").isdigit() else 3
    midi = (octave + 1) * 12 + WESTERN_NAMES.index(letter)
    return 440.0 * 2 ** ((midi - 69) / 12.0)
