# 🎵 Sargam AI – Indian Sargam Notation Generator

Sing into the mic or upload a recording and get **Indian Sargam notation**
relative to *the singer's own Sa*, in Latin (`S R G M^ P`) or Devanagari
(`सा रे ग म॑ प`), with click-to-play phrases synced to the audio.

```
Sa = D#3 (-8 cents) · auto-detected

1 ▶  S...  R  G  M  P...
2 ▶  D  N  S'...
3 ▶  S'  N  D  P..  M  G  R  S....
```

---

## ✨ How it works

| Step | Technology | What happens |
|------|-----------|--------------|
| Input | React | Upload MP3/WAV/M4A/FLAC/OGG, or record in the browser |
| Normalize | librosa | 16 kHz mono, peak normalized |
| Vocal separation *(optional)* | **Demucs** htdemucs | Pulls the voice out of a full song |
| Pitch tracking | **CREPE** (optional) or **pyin** | One f0 value every 10 ms, monophonic |
| **Find Sa** | Essentia *(optional)* or built-in histogram | Detects the singer's tonic to the cent |
| Swara segmentation | Sargam Engine | Hysteresis turns glides/gamak into stable swaras |
| Cleanup + phrasing | Sargam Engine | Merge, andolan collapse, ornament absorb, sustain dots, phrases |

### Why Sa is detected, not fixed to C
In Indian music every swara is relative to the performer's tonic. A singer
whose Sa is D would come out as `R M^ D …` under a fixed-C system. Sargam AI
finds Sa automatically (or you pick it), and measures every note against it
in cents — so a Sa at 151 Hz (D3 + 47 cents) is handled correctly.

---

## 🎼 Notation

| Latin | Devanagari | Swara |
|-------|-----------|-------|
| `S` | सा | Sa |
| `r` / `R` | रे॒ / रे | Komal / Shuddh Re |
| `g` / `G` | ग॒ / ग | Komal / Shuddh Ga |
| `M` / `M^` | म / म॑ | Shuddh / Teevra Ma |
| `P` | प | Pa |
| `d` / `D` | ध॒ / ध | Komal / Shuddh Dha |
| `n` / `N` | नि॒ / नि | Komal / Shuddh Ni |

- Octaves: `.N` mandra (dot below in Devanagari) · `N` madhya · `S'` taar (dot above)
- Sustain: dots in Latin (`P...`), avagraha in Devanagari (`पऽऽऽ`); each ≈ 0.2 s beyond 0.45 s

---

## 🚀 Quick start

```bash
cd sargam-ai
python run.py          # light: solo singing, installs in ~1 minute
python run.py --full   # adds Demucs + CREPE for full songs with instruments
```

Opens **http://localhost:3000**. Needs Python 3.9–3.12, Node 18+, and ffmpeg.

### Docker
```bash
docker compose up --build        # FULL=1 by default (Demucs + CREPE)
```

### Manual
```bash
cd backend && pip install -r requirements.txt   # (+ requirements-ml.txt for full)
uvicorn main:app --port 8000

cd frontend && npm install && npm start
```

### Tests
```bash
cd backend && pip install pytest httpx && pytest -q
```
The tests synthesize a "singer" (harmonics, 5.5 Hz vibrato, meend glides) at
several off-grid tonics, plus a tanpura-drone mix, and check that Sa is found
within 30 cents and every swara is transcribed exactly.

---

## ⚙️ API

| Endpoint | Purpose |
|----------|---------|
| `POST /jobs` | multipart `file`, optional `tonic` (`auto`, `D`, `C#3`, `151.2`), `separate` (bool) → `{job_id}` |
| `GET /jobs/{id}` | `{status, stage, result?, error?}` – stages: normalizing → extracting_vocals → detecting_pitch → detecting_tonic → converting |
| `POST /transcribe` | Same inputs, waits and returns the result directly |
| `GET /health` | `{status, vocal_separation}` |

Result includes `tonic {hz, western, source, confidence}`, `notation`,
`notation_devanagari`, `phrases`, and `phrase_tokens` (every swara with
start/end times for syncing).

---

## 🗺️ Roadmap

- [ ] Beat/taal detection → place swaras in vibhags (`| S R G M | P - - - |`)
- [ ] Show meend and kan swaras instead of absorbing them
- [ ] Raga suggestion from the detected swara set and pakad
- [ ] Fine-tune pitch model on Hindustani vocals (Saraga / CompMusic datasets)
- [ ] Export to PDF / Bhatkhande-style score; editable notation
- [ ] Hosted version with a GPU worker queue

## 📝 Notes
- Files are processed in a temp folder and deleted right away. No login.
- First full run downloads Demucs weights (~300 MB).
- Works best on one clear melodic voice; heavy harmony or chorus confuses any monophonic tracker.

MIT License
