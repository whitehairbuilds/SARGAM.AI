"""
Western Note → Indian Sargam Notation Converter

Fixed Sa = C (MIDI 60 = middle C = Sa/S in middle octave)

Sargam scale:
  S  = Sa   (C)  – always natural
  r  = Komal Re (C#/Db)
  R  = Shuddh Re (D)
  g  = Komal Ga (D#/Eb)
  G  = Shuddh Ga (E)
  M  = Shuddh Ma (F)
  M^ = Teevra Ma (F#/Gb)
  P  = Pa       (G)  – always natural
  d  = Komal Dha (G#/Ab)
  D  = Shuddh Dha (A)
  n  = Komal Ni (A#/Bb)
  N  = Shuddh Ni (B)

Octave encoding:
  Lower octave  (C3–B3, MIDI 48–59):  .S .R .G etc.
  Middle octave (C4–B4, MIDI 60–71):   S  R  G etc.
  Upper octave  (C5–B5, MIDI 72–83):  S' R' G' etc.
  Very upper    (C6–B6, MIDI 84–95):  S'' etc.
  Very lower    (C2–B2, MIDI 36–47):  ..S etc.
"""

# Semitone offset from Sa (C) → Sargam syllable
SEMITONE_TO_SARGAM = {
    0:  "S",   # Sa
    1:  "r",   # Komal Re
    2:  "R",   # Shuddh Re
    3:  "g",   # Komal Ga
    4:  "G",   # Shuddh Ga
    5:  "M",   # Shuddh Ma
    6:  "M^",  # Teevra Ma
    7:  "P",   # Pa
    8:  "d",   # Komal Dha
    9:  "D",   # Shuddh Dha
    10: "n",   # Komal Ni
    11: "N",   # Shuddh Ni
}

# Middle Sa = MIDI 60 (C4)
MIDDLE_SA_MIDI = 60


def midi_to_sargam(midi_note: int) -> str:
    """
    Convert a MIDI note number to Indian Sargam notation with octave markers.

    Returns strings like: S, R, G, M, P, D, N, r, g, M^, d, n
    With octave markers: .S (lower), S (middle), S' (upper), S'' (very upper)
    """
    if not (0 <= midi_note <= 127):
        return "?"

    # Semitone within the Sa-based chromatic scale
    semitone = (midi_note - MIDDLE_SA_MIDI) % 12
    syllable = SEMITONE_TO_SARGAM[semitone]

    # Determine octave relative to middle Sa
    # MIDI 60 = middle Sa (octave 0)
    # MIDI 72 = upper Sa (octave +1)
    # MIDI 48 = lower Sa (octave -1)
    octave_offset = (midi_note - MIDDLE_SA_MIDI) // 12

    # Apply octave markers
    if octave_offset == 0:
        return syllable
    elif octave_offset == 1:
        return syllable + "'"
    elif octave_offset == 2:
        return syllable + "''"
    elif octave_offset == -1:
        return "." + syllable
    elif octave_offset == -2:
        return ".." + syllable
    elif octave_offset > 2:
        return syllable + ("'" * octave_offset)
    else:
        return ("." * abs(octave_offset)) + syllable


def get_sa_octave(midi_note: int) -> int:
    """Return the Sa-relative octave number."""
    return (midi_note - MIDDLE_SA_MIDI) // 12


def get_semitone_class(midi_note: int) -> int:
    """Return 0-11 semitone class relative to Sa."""
    return (midi_note - MIDDLE_SA_MIDI) % 12
