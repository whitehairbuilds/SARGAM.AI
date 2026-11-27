"""
Sargam Engine
=============

Input : note events (start, end, swara_index, confidence) where swara_index is
        semitones above the singer's Sa (0 = Sa, 7 = Pa, 12 = upper Sa ...).
Output: notation text, phrases, per-note tokens (with timings) and metadata.

Stages:
  1. repeated_note_merge()      – join same-swara notes split by tiny gaps
  2. vibrato_removal()          – collapse fast two-note oscillation (andolan)
  3. tiny_note_filter()         – absorb ornament blips into neighbours
  4. sustain_detection()        – add DOTS (S...) for held notes
  5. phrase_detection()         – silence + breath + cadence segmentation
  6. human_readable_formatter() – music-notebook output (Latin / Devanagari)
"""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .note_converter import (
    get_semitone_class,
    swara_to_devanagari,
    swara_to_sargam,
)

NoteEvent = Tuple[float, float, int, float]


class SargamEngine:
    MIN_NOTE_DURATION = 0.08        # s – shorter = ornament / glide residue
    ABSORB_GAP = 0.04               # s – blip touching a neighbour gets absorbed
    VIBRATO_NOTE_MAX = 0.15         # s – each oscillation leg shorter than this
    VIBRATO_MAX_INTERVAL = 2        # semitones between the two alternating notes
    VIBRATO_MIN_NOTES = 4
    MERGE_GAP_THRESHOLD = 0.08      # s
    SUSTAIN_THRESHOLD = 0.45        # s – held note gets first dot
    DOT_INTERVAL = 0.20             # s per extra dot
    MAX_DOTS = 8
    SILENCE_PHRASE_BREAK = 0.35     # s
    BREATHING_GAP = 0.25            # s
    MAX_PHRASE_NOTES = 16
    MIN_CONFIDENCE = 0.05

    # 1 ────────────────────────────────────────────────────────────────────
    def repeated_note_merge(self, events: List[NoteEvent]) -> List[NoteEvent]:
        if not events:
            return events
        merged = [events[0]]
        for cur in events[1:]:
            ps, pe, pm, pc = merged[-1]
            cs, ce, cm, cc = cur
            if cm == pm and cs - pe <= self.MERGE_GAP_THRESHOLD:
                merged[-1] = (ps, max(pe, ce), pm, max(pc, cc))
            else:
                merged.append(cur)
        return merged

    # 2 ────────────────────────────────────────────────────────────────────
    def vibrato_removal(self, events: List[NoteEvent]) -> List[NoteEvent]:
        """
        Collapse a run of ≥4 short notes alternating between exactly two
        neighbouring swaras (e.g. R G R G R) into the swara held longest.
        Fast runs that move through 3+ different swaras (taans) are kept.
        """
        out: List[NoteEvent] = []
        i, n = 0, len(events)
        while i < n:
            j = i
            pitches = set()
            while j < n:
                s, e, m, _ = events[j]
                if e - s > self.VIBRATO_NOTE_MAX:
                    break
                if j > i and s - events[j - 1][1] > self.ABSORB_GAP:
                    break
                trial = pitches | {m}
                if len(trial) > 2 or (max(trial) - min(trial)) > self.VIBRATO_MAX_INTERVAL:
                    break
                pitches = trial
                j += 1
            run = events[i:j]
            if len(run) >= self.VIBRATO_MIN_NOTES and len(pitches) == 2:
                dur: Dict[int, float] = {}
                for s, e, m, _ in run:
                    dur[m] = dur.get(m, 0.0) + (e - s)
                main = max(dur, key=dur.get)
                out.append((run[0][0], run[-1][1], main, float(np.mean([r[3] for r in run]))))
                i = j
            else:
                out.append(events[i])
                i += 1
        return out

    # 3 ────────────────────────────────────────────────────────────────────
    def tiny_note_filter(self, events: List[NoteEvent]) -> List[NoteEvent]:
        """
        Notes shorter than MIN_NOTE_DURATION are glide residue or kan swaras.
        If they touch a neighbour they are absorbed into it (so the held note
        keeps its true length); isolated blips are dropped.
        """
        events = [e for e in events if e[3] >= self.MIN_CONFIDENCE]
        out: List[NoteEvent] = []
        pending_start: Optional[float] = None
        for idx, (s, e, m, c) in enumerate(events):
            if e - s >= self.MIN_NOTE_DURATION:
                if pending_start is not None:
                    s = min(s, pending_start)
                    pending_start = None
                out.append((s, e, m, c))
                continue
            touches_prev = bool(out) and s - out[-1][1] <= self.ABSORB_GAP
            nxt = events[idx + 1] if idx + 1 < len(events) else None
            touches_next = nxt is not None and nxt[0] - e <= self.ABSORB_GAP
            if touches_prev:
                ps, _, pm, pc = out[-1]
                out[-1] = (ps, e, pm, pc)
            elif touches_next:
                pending_start = s if pending_start is None else pending_start
            # else: isolated blip → drop
        return self.repeated_note_merge(out)

    # 4 ────────────────────────────────────────────────────────────────────
    def sustain_detection(self, events: List[NoteEvent]) -> List[Dict[str, Any]]:
        tokens = []
        for s, e, m, c in events:
            duration = e - s
            if duration < self.SUSTAIN_THRESHOLD:
                dots = 0
            else:
                dots = min(self.MAX_DOTS,
                           1 + int((duration - self.SUSTAIN_THRESHOLD) / self.DOT_INTERVAL))
            syllable = swara_to_sargam(m)
            tokens.append({
                "sargam": syllable + "." * dots,
                "devanagari": swara_to_devanagari(m) + ("ऽ" * dots),
                "syllable": syllable,
                "swara": int(m),
                "start": round(s, 3),
                "end": round(e, 3),
                "duration": round(duration, 3),
                "dots": dots,
                "confidence": round(float(c), 3),
            })
        return tokens

    # 5 ────────────────────────────────────────────────────────────────────
    def phrase_detection(self, tokens: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        if not tokens:
            return []
        phrases, current = [], [tokens[0]]
        for prev, curr in zip(tokens, tokens[1:]):
            gap = curr["start"] - prev["end"]
            plen = len(current)
            cadence = get_semitone_class(prev["swara"]) in (0, 7) and plen >= 4

            sharp_reversal = False
            if plen >= 6:
                recent = [t["swara"] for t in current[-4:]]
                before = float(np.mean(np.diff(recent)))
                nxt = curr["swara"] - prev["swara"]
                sharp_reversal = abs(before) > 0.5 and abs(nxt) > 3 and np.sign(before) != np.sign(nxt)

            if (gap >= self.SILENCE_PHRASE_BREAK
                    or (gap >= self.BREATHING_GAP and (cadence or sharp_reversal))
                    or plen >= self.MAX_PHRASE_NOTES):
                phrases.append(current)
                current = [curr]
            else:
                current.append(curr)
        phrases.append(current)
        return phrases

    # 6 ────────────────────────────────────────────────────────────────────
    def human_readable_formatter(
        self, phrases: List[List[Dict[str, Any]]], key: str = "sargam"
    ) -> Tuple[str, List[str]]:
        phrase_strings, lines = [], []
        for idx, phrase in enumerate(phrases, 1):
            s = "  ".join(t[key] for t in phrase)
            phrase_strings.append(s)
            width = max(len(s) + 4, 46)
            lines.append(f"┌─ Phrase {idx} {'─' * (width - 12 - len(str(idx)))}┐")
            lines.append(f"  {s}")
            lines.append(f"└{'─' * (width - 2)}┘")
            lines.append("")
        return "\n".join(lines), phrase_strings

    # ──────────────────────────────────────────────────────────────────────
    def process(self, note_events: List[NoteEvent]) -> Dict[str, Any]:
        events = sorted(note_events, key=lambda e: e[0])
        print(f"[SARGAM ENGINE] Input: {len(events)} events")
        events = self.repeated_note_merge(events)
        events = self.vibrato_removal(events)
        events = self.tiny_note_filter(events)
        print(f"[SARGAM ENGINE] After cleanup: {len(events)} events")

        if not events:
            return {
                "notation": "No clear melody detected. Try a recording with a more prominent vocal line.",
                "notation_devanagari": "",
                "phrases": [],
                "phrases_devanagari": [],
                "phrase_tokens": [],
                "meta": {"note_count": 0, "phrase_count": 0, "duration": 0.0, "legend": ""},
            }

        tokens = self.sustain_detection(events)
        phrases = self.phrase_detection(tokens)
        notation, phrase_strings = self.human_readable_formatter(phrases, "sargam")
        notation_dev, phrase_dev = self.human_readable_formatter(phrases, "devanagari")

        return {
            "notation": notation,
            "notation_devanagari": notation_dev,
            "phrases": phrase_strings,
            "phrases_devanagari": phrase_dev,
            "phrase_tokens": phrases,
            "meta": {
                "note_count": len(tokens),
                "phrase_count": len(phrases),
                "duration": round(events[-1][1] - events[0][0], 2),
                "legend": self._build_legend(tokens),
            },
        }

    def _build_legend(self, tokens: List[Dict[str, Any]]) -> str:
        syl = {t["syllable"].strip(".'") for t in tokens}
        lines = ["── Sargam Notation Legend ──",
                 "Sa = the singer's tonic (shown above)", "",
                 "S R G M P D N  = Shuddh (natural) swaras"]
        if syl & {"r", "g", "d", "n"}:
            lines.append("r g d n        = Komal (flat) swaras")
        if "M^" in syl:
            lines.append("M^             = Teevra Ma")
        if any(t["swara"] < 0 for t in tokens):
            lines.append(".S .N ...      = Mandra (lower) saptak")
        lines.append("S  R  G ...    = Madhya (middle) saptak")
        if any(t["swara"] >= 12 for t in tokens):
            lines.append("S' R' ...      = Taar (upper) saptak")
        if any(t["dots"] for t in tokens):
            lines.append("S...           = Held note (each dot ≈ 0.2 s)")
        return "\n".join(lines)
