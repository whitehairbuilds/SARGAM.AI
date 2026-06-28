"""
Sargam Engine – Core Intellectual Property
==========================================

Modules:
  1. repeated_note_merge()      – merge consecutive same-pitch notes
  2. vibrato_removal()          – detect & collapse vibrato oscillations
  3. tiny_note_filter()         – remove sub-threshold micro-notes
  4. sustain_detection()        – add DOTS (...) for long held notes
  5. phrase_detection()         – silence + breathing + cadence segmentation
  6. human_readable_formatter() – music notebook style output
"""

import numpy as np
import librosa
import soundfile as sf
from typing import List, Tuple, Dict, Any, Optional
from pathlib import Path

from .note_converter import midi_to_sargam, get_semitone_class, get_sa_octave


# ─────────────────────────────────────────────────────────────────────────────
# Type alias: NoteEvent = (start_sec, end_sec, midi_pitch, amplitude)
# ─────────────────────────────────────────────────────────────────────────────
NoteEvent = Tuple[float, float, int, float]


class SargamEngine:
    """
    End-to-end Sargam processing engine.
    Input:  list of NoteEvents from pitch detector
    Output: dict with notation string, phrases list, meta info
    """

    # Tunable thresholds
    MIN_NOTE_DURATION = 0.06        # seconds – below this = noise
    VIBRATO_WINDOW = 0.12           # seconds – vibrato oscillation window
    VIBRATO_SEMITONE_RANGE = 2.5    # semitones – max vibrato excursion
    VIBRATO_MIN_CYCLES = 2          # minimum oscillation cycles to call vibrato
    MERGE_GAP_THRESHOLD = 0.08      # seconds – gaps shorter than this merge same pitch
    SUSTAIN_THRESHOLD = 0.45        # seconds – held note gets dot notation
    SILENCE_PHRASE_BREAK = 0.35     # seconds – silence longer than this = phrase break
    BREATHING_GAP = 0.25            # seconds – human breathing gap
    MAX_PHRASE_NOTES = 16           # notes – very long run gets split
    DOT_INTERVAL = 0.20             # seconds per dot in sustain representation
    MIN_AMPLITUDE = 0.05            # below this amplitude → filtered

    # ─────────────────────────────────────────────────────────────────────────
    # 1. REPEATED NOTE MERGE
    # ─────────────────────────────────────────────────────────────────────────

    def repeated_note_merge(self, events: List[NoteEvent]) -> List[NoteEvent]:
        """
        Merge consecutive notes of the same MIDI pitch that are close together
        (gap < MERGE_GAP_THRESHOLD) into a single longer note.
        """
        if not events:
            return events

        merged = [events[0]]
        for current in events[1:]:
            prev = merged[-1]
            prev_start, prev_end, prev_midi, prev_amp = prev
            cur_start, cur_end, cur_midi, cur_amp = current

            gap = cur_start - prev_end
            same_pitch = (cur_midi == prev_midi)

            if same_pitch and gap <= self.MERGE_GAP_THRESHOLD:
                # Extend the previous note to cover current
                merged[-1] = (
                    prev_start,
                    cur_end,
                    prev_midi,
                    max(prev_amp, cur_amp),
                )
            else:
                merged.append(current)

        return merged

    # ─────────────────────────────────────────────────────────────────────────
    # 2. VIBRATO REMOVAL
    # ─────────────────────────────────────────────────────────────────────────

    def vibrato_removal(self, events: List[NoteEvent]) -> List[NoteEvent]:
        """
        Detect rapid pitch oscillations (vibrato/gamak) within a short window
        and collapse them into a single representative note (the modal pitch).

        Strategy:
          - Look at groups of short consecutive notes within VIBRATO_WINDOW
          - If they oscillate within VIBRATO_SEMITONE_RANGE, collapse to median
        """
        if len(events) < 3:
            return events

        result = []
        i = 0
        while i < len(events):
            # Collect a window of events starting at i
            window = [events[i]]
            window_end_time = events[i][1] + self.VIBRATO_WINDOW

            j = i + 1
            while j < len(events) and events[j][0] < window_end_time:
                window.append(events[j])
                j += 1

            if len(window) < self.VIBRATO_MIN_CYCLES * 2:
                result.append(events[i])
                i += 1
                continue

            # Check if pitches oscillate within vibrato range
            pitches = [e[2] for e in window]
            pitch_range = max(pitches) - min(pitches)

            if pitch_range <= self.VIBRATO_SEMITONE_RANGE and len(window) >= 4:
                # It's vibrato – collapse entire window to one note
                median_pitch = int(np.median(pitches))
                total_start = window[0][0]
                total_end = window[-1][1]
                avg_amp = float(np.mean([e[3] for e in window]))
                result.append((total_start, total_end, median_pitch, avg_amp))
                i = j  # skip the whole window
            else:
                result.append(events[i])
                i += 1

        return result

    # ─────────────────────────────────────────────────────────────────────────
    # 3. TINY NOTE FILTER
    # ─────────────────────────────────────────────────────────────────────────

    def tiny_note_filter(self, events: List[NoteEvent]) -> List[NoteEvent]:
        """
        Remove:
          - Notes shorter than MIN_NOTE_DURATION
          - Notes below MIN_AMPLITUDE
          These are typically artifacts, breath noise, or microtonal ornaments
          that do not constitute melodic content.
        """
        filtered = []
        for start, end, midi, amp in events:
            duration = end - start
            if duration >= self.MIN_NOTE_DURATION and amp >= self.MIN_AMPLITUDE:
                filtered.append((start, end, midi, amp))
        return filtered

    # ─────────────────────────────────────────────────────────────────────────
    # 4. SUSTAIN DETECTION → DOTS
    # ─────────────────────────────────────────────────────────────────────────

    def sustain_detection(self, events: List[NoteEvent]) -> List[Dict]:
        """
        Convert note events to sargam tokens with sustain dots.

        A note held for N × DOT_INTERVAL seconds gets N-1 dots:
          < 0.45s   → S        (no dots)
          0.45-0.65 → S.       (1 dot)
          0.65-0.85 → S..      (2 dots)
          0.85-1.05 → S...     (3 dots)
          etc.

        Returns list of dicts:
          { 'sargam': 'G...', 'midi': 64, 'start': 1.2, 'end': 2.0,
            'duration': 0.8, 'dots': 3 }
        """
        tokens = []
        for start, end, midi, amp in events:
            syllable = midi_to_sargam(midi)
            duration = end - start

            # Calculate dots
            if duration < self.SUSTAIN_THRESHOLD:
                dots = 0
            else:
                extra = duration - self.SUSTAIN_THRESHOLD
                dots = 1 + int(extra / self.DOT_INTERVAL)
                dots = min(dots, 8)  # cap at 8 dots

            notation = syllable + ("." * dots)

            tokens.append({
                "sargam": notation,
                "syllable": syllable,
                "midi": midi,
                "start": start,
                "end": end,
                "duration": duration,
                "dots": dots,
                "amplitude": amp,
            })

        return tokens

    # ─────────────────────────────────────────────────────────────────────────
    # 5. PHRASE DETECTION (silence + breathing + cadence)
    # ─────────────────────────────────────────────────────────────────────────

    def phrase_detection(
        self,
        tokens: List[Dict],
        audio_path: Optional[str] = None,
    ) -> List[List[Dict]]:
        """
        Segment tokens into musical phrases using three signals:

        1. SILENCE GAPS  – gap between notes > SILENCE_PHRASE_BREAK
        2. BREATHING GAPS – slightly shorter gaps (human phrasing)
        3. CADENCE LOGIC  – phrase ends when:
             - Current note is Sa (S) or Pa (P) after 4+ notes
             - Or pitch direction reverses sharply
        4. MAX LENGTH – prevent runaway phrases (split at MAX_PHRASE_NOTES)

        Returns list of phrases, each phrase = list of tokens.
        """
        if not tokens:
            return []

        phrases = []
        current_phrase = [tokens[0]]

        for i in range(1, len(tokens)):
            prev = tokens[i - 1]
            curr = tokens[i]

            gap = curr["start"] - prev["end"]
            phrase_len = len(current_phrase)

            # Signal 1: Hard silence break
            is_silence_break = gap >= self.SILENCE_PHRASE_BREAK

            # Signal 2: Breathing gap
            is_breathing_gap = gap >= self.BREATHING_GAP

            # Signal 3: Cadence – landing on Sa or Pa at phrase end tendency
            curr_semitone = get_semitone_class(curr["midi"])
            prev_semitone = get_semitone_class(prev["midi"])
            is_sa = prev_semitone == 0   # Sa
            is_pa = prev_semitone == 7   # Pa
            cadence_landing = (is_sa or is_pa) and phrase_len >= 4

            # Signal 4: Max phrase length guard
            too_long = phrase_len >= self.MAX_PHRASE_NOTES

            # Signal 5: Sharp direction reversal after long phrase
            if phrase_len >= 6:
                recent_pitches = [t["midi"] for t in current_phrase[-4:]]
                direction_before = np.mean(np.diff(recent_pitches[-4:]))
                next_direction = curr["midi"] - prev["midi"]
                sharp_reversal = (
                    abs(direction_before) > 0.5 and
                    abs(next_direction) > 3 and
                    np.sign(direction_before) != np.sign(next_direction)
                )
            else:
                sharp_reversal = False

            # Decision: break phrase?
            should_break = (
                is_silence_break or
                (is_breathing_gap and (cadence_landing or sharp_reversal)) or
                too_long
            )

            if should_break and current_phrase:
                phrases.append(current_phrase)
                current_phrase = [curr]
            else:
                current_phrase.append(curr)

        if current_phrase:
            phrases.append(current_phrase)

        return phrases

    # ─────────────────────────────────────────────────────────────────────────
    # 6. HUMAN READABLE FORMATTER
    # ─────────────────────────────────────────────────────────────────────────

    def human_readable_formatter(self, phrases: List[List[Dict]]) -> Tuple[str, List[str]]:
        """
        Format phrases into a music-notebook style output.

        Output example:
          ┌─ Phrase 1 ─────────────────────────────────┐
          S... R G M  P... D N  S'
          └────────────────────────────────────────────┘

          ┌─ Phrase 2 ─────────────────────────────────┐
          .N .D  P M G...  R S..
          └────────────────────────────────────────────┘
        """
        phrase_strings = []
        full_lines = []

        for idx, phrase in enumerate(phrases, 1):
            tokens_str = self._format_phrase_tokens(phrase)
            phrase_str = "  ".join(tokens_str)
            phrase_strings.append(phrase_str)

            width = max(len(phrase_str) + 4, 46)
            top    = f"┌─ Phrase {idx} {'─' * (width - 10 - len(str(idx)))}┐"
            bottom = f"└{'─' * (width - 2)}┘"

            full_lines.append(top)
            full_lines.append(f"  {phrase_str}")
            full_lines.append(bottom)
            full_lines.append("")

        full_notation = "\n".join(full_lines)
        return full_notation, phrase_strings

    def _format_phrase_tokens(self, phrase: List[Dict]) -> List[str]:
        """
        Format individual tokens within a phrase.
        Groups of 4 similar-octave notes are space-separated.
        Octave changes are indicated with spacing.
        """
        formatted = []
        for tok in phrase:
            formatted.append(tok["sargam"])
        return formatted

    # ─────────────────────────────────────────────────────────────────────────
    # MAIN PROCESS METHOD
    # ─────────────────────────────────────────────────────────────────────────

    def process(self, note_events: List[NoteEvent], audio_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Full Sargam Engine pipeline:
          events → merge → vibrato → filter → sustain → phrase → format
        """
        print(f"[SARGAM ENGINE] Input: {len(note_events)} events")

        # Sort by start time
        events = sorted(note_events, key=lambda e: e[0])

        # Stage 1: Repeated note merge
        events = self.repeated_note_merge(events)
        print(f"[SARGAM ENGINE] After merge: {len(events)} events")

        # Stage 2: Vibrato removal
        events = self.vibrato_removal(events)
        print(f"[SARGAM ENGINE] After vibrato removal: {len(events)} events")

        # Stage 3: Tiny note filter
        events = self.tiny_note_filter(events)
        print(f"[SARGAM ENGINE] After tiny filter: {len(events)} events")

        if not events:
            return {
                "notation": "No clear melody detected after filtering. Try a recording with a more prominent vocal line.",
                "phrases": [],
                "meta": {"note_count": 0, "duration": 0.0},
            }

        # Stage 4: Sustain detection → tokens with dots
        tokens = self.sustain_detection(events)

        # Stage 5: Phrase detection
        phrases = self.phrase_detection(tokens, audio_path)
        print(f"[SARGAM ENGINE] Detected {len(phrases)} phrases")

        # Stage 6: Human-readable formatting
        notation, phrase_strings = self.human_readable_formatter(phrases)

        # Build legend
        legend = self._build_legend(tokens)

        # Metadata
        total_duration = events[-1][1] - events[0][0] if events else 0.0
        meta = {
            "note_count": len(events),
            "phrase_count": len(phrases),
            "duration": round(total_duration, 2),
            "legend": legend,
        }

        return {
            "notation": notation,
            "phrases": phrase_strings,
            "meta": meta,
        }

    def _build_legend(self, tokens: List[Dict]) -> str:
        """Build a legend explaining the symbols used in the output."""
        used_komal = any(
            tok["syllable"] in {"r", "g", "d", "n"}
            for tok in tokens
        )
        used_teevra = any(tok["syllable"] == "M^" for tok in tokens)
        used_lower  = any(tok["sargam"].startswith(".") for tok in tokens)
        used_upper  = any(tok["sargam"].endswith("'") for tok in tokens)
        has_dots    = any(tok["dots"] > 0 for tok in tokens)

        lines = ["── Sargam Notation Legend ──"]
        lines.append("Sa is fixed to C  (Western C = Indian Sa)")
        lines.append("")
        lines.append("S R G M P D N  = Shuddh (natural) notes")

        if used_komal:
            lines.append("r g d n        = Komal (flat) notes")
        if used_teevra:
            lines.append("M^             = Teevra Ma (sharp Ma / F#)")
        if used_lower:
            lines.append(".S .R ...      = Lower octave")
        lines.append("S  R  G ...    = Middle octave")
        if used_upper:
            lines.append("S' R' G' ...   = Upper octave")
        if has_dots:
            lines.append("S...           = Note held/sustained (each dot ≈ 0.2s)")

        return "\n".join(lines)
