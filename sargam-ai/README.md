# 🎵 Sargam AI – Indian Sargam Notation Generator

Convert any vocal audio recording into authentic **Indian Sargam notation** using AI-powered pitch detection and a custom Sargam Engine.

```
S.. R G  M... P  D N S'
.N .D  P M  G... R S..
```

---

## ✨ What It Does

| Step | Technology | What Happens |
|------|-----------|--------------|
| Upload | React frontend | User uploads MP3/WAV/M4A/FLAC/OGG |
| Normalize | Librosa | Audio cleaned, resampled to 22kHz mono |
| Vocal Extraction | **Demucs** htdemucs | Separates lead melody from instruments |
| Pitch Detection | **Spotify Basic Pitch** | ML pitch detection → MIDI note events |
| Sargam Conversion | **Sargam Engine** | Western notes → Indian Sargam |
| Output | React | Music notebook–style notation display |

---

## 🎼 Sargam Notation System

**Sa is always fixed to C** (Western C = Indian Sa)

| Symbol | Note | Western |
|--------|------|---------|
| `S`  | Sa       | C  |
| `r`  | Komal Re | C# |
| `R`  | Shuddh Re| D  |
| `g`  | Komal Ga | D# |
| `G`  | Shuddh Ga| E  |
| `M`  | Shuddh Ma| F  |
| `M^` | Teevra Ma| F# |
| `P`  | Pa       | G  |
| `d`  | Komal Dha| G# |
| `D`  | Shuddh Dha| A |
| `n`  | Komal Ni | A# |
| `N`  | Shuddh Ni| B  |

**Octave markers:**
- `.S .R .G` → Lower octave
- `S  R  G`  → Middle octave
- `S' R' G'` → Upper octave

**Sustain (DOTS, never hyphens):**
- `S`    → Short note
- `S.`   → Held ~0.45s
- `S..`  → Held ~0.65s
- `S...` → Held ~0.85s

---

## 🚀 Quick Start

### Option 1: One Command (Recommended)

```bash
git clone https://github.com/yourname/sargam-ai.git
cd sargam-ai
python run.py
```

Opens at **http://localhost:3000** automatically.

**Prerequisites:**
- Python 3.9+
- Node.js 16+ and npm
- ffmpeg (`brew install ffmpeg` / `apt install ffmpeg`)

---

### Option 2: Docker

```bash
git clone https://github.com/yourname/sargam-ai.git
cd sargam-ai
docker-compose up --build
```

Then open **http://localhost:3000**

---

### Option 3: Manual Setup

**Backend:**
```bash
cd backend
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
REACT_APP_BACKEND_URL=http://localhost:8000 npm start
```

---

## 🧠 Sargam Engine – Core Architecture

```
Audio Input
    │
    ▼
normalize_audio()          ← Librosa: resample, mono, peak normalize
    │
    ▼
extract_vocals()           ← Demucs htdemucs: vocal stem separation
    │                         (falls back to HPSS if Demucs unavailable)
    ▼
detect_pitch()             ← Spotify Basic Pitch: MIDI note events
    │                         (falls back to librosa pyin if unavailable)
    ▼
repeated_note_merge()      ← Merge same-pitch notes with tiny gaps
    │
    ▼
vibrato_removal()          ← Collapse vibrato oscillations to modal pitch
    │
    ▼
tiny_note_filter()         ← Remove noise artifacts & micro-ornaments
    │
    ▼
sustain_detection()        ← Add dots for held notes (S... P.. etc.)
    │
    ▼
phrase_detection()         ← Segment by silence + breathing + cadence
    │
    ▼
human_readable_formatter() ← Music notebook output
```

---

## 📁 Project Structure

```
sargam-ai/
├── run.py                          ← ONE-COMMAND LAUNCHER
├── docker-compose.yml
├── README.md
│
├── backend/
│   ├── main.py                     ← FastAPI server
│   ├── requirements.txt
│   ├── Dockerfile
│   └── sargam_engine/
│       ├── __init__.py
│       ├── pipeline.py             ← Pipeline orchestrator
│       ├── note_converter.py       ← MIDI → Sargam with octaves
│       └── sargam_engine.py        ← Core engine (6 modules)
│
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── Dockerfile
    ├── nginx.conf
    └── src/
        ├── App.tsx                 ← Main React application
        ├── index.tsx
        ├── index.css               ← Design system
        └── types/
            └── index.ts
```

---

## 🎯 Design Decisions

**Why Sa = C?**  
Fixed-Sa (Kharaj = C) is the most common convention for Western-to-Indian transcription. It makes all komal/teevra relationships consistent and predictable.

**Why dots for sustain?**  
Hyphens suggest rhythm/beat-based systems. Dots in Indian classical music represent held resonance — a sound still ringing, not a metered duration.

**Why silence + cadence for phrases?**  
Indian classical music phrases are defined by melodic intention (phrases ending on Sa or Pa) and breath, not Western bar lines.

---

## ⚙️ API

### `POST /transcribe`
Upload an audio file, get Sargam notation.

**Request:** `multipart/form-data` with `file` field.

**Response:**
```json
{
  "status": "success",
  "job_id": "uuid",
  "filename": "song.mp3",
  "notation": "┌─ Phrase 1 ─┐\n  S.. R G M  P... D N S'\n└────────────┘",
  "phrases": ["S.. R G M  P... D N S'"],
  "meta": {
    "note_count": 42,
    "phrase_count": 5,
    "duration": 18.4,
    "legend": "── Sargam Notation Legend ──\n..."
  }
}
```

### `GET /health`
Returns `{"status": "ok"}`.

---

## 📝 Notes

- **No data is stored.** Files are processed in a temp directory and deleted immediately.
- **No login or signup.** Fully local, fully private.
- **CPU-only mode.** Works without a GPU. A GPU dramatically speeds up Demucs.
- First run downloads Demucs model weights (~300MB). Subsequent runs are fast.

---

## License

MIT
