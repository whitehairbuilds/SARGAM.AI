import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  JobStatus,
  ProcessingStage,
  SargamToken,
  Script,
  TranscribeResponse,
} from "./types";
import "./index.css";

// ─────────────────────────────────────────────────────────────────────────────
// Config
// ─────────────────────────────────────────────────────────────────────────────
const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";
const POLL_MS = 700;

const STAGES: { key: ProcessingStage; label: string; detail: string }[] = [
  { key: "uploading",         label: "Uploading",          detail: "Sending audio to the server…" },
  { key: "normalizing",       label: "Normalizing",        detail: "Cleaning and normalizing the audio…" },
  { key: "extracting_vocals", label: "Vocal Extraction",   detail: "Separating the voice with Demucs (slowest step)…" },
  { key: "detecting_pitch",   label: "Pitch Tracking",     detail: "Following the melody frame by frame…" },
  { key: "detecting_tonic",   label: "Finding Sa",         detail: "Identifying the singer's tonic…" },
  { key: "converting",        label: "Sargam Conversion",  detail: "Writing swaras, sustains and phrases…" },
];

const TONIC_OPTIONS = [
  "auto", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B",
];

// ─────────────────────────────────────────────────────────────────────────────
// Icons
// ─────────────────────────────────────────────────────────────────────────────
const UploadIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} width={28} height={28}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M12 16V4m0 0L8 8m4-4 4 4M4 20h16" />
  </svg>
);
const MusicIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} width={22} height={22}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2z" />
  </svg>
);
const MicIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} width={18} height={18}>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path strokeLinecap="round" d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
);
const CopyIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} width={16} height={16}>
    <rect x="9" y="9" width="13" height="13" rx="2" />
    <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
  </svg>
);
const CheckIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} width={16} height={16}>
    <polyline points="20 6 9 17 4 12" />
  </svg>
);

// ─────────────────────────────────────────────────────────────────────────────
// Upload zone
// ─────────────────────────────────────────────────────────────────────────────
const UploadZone: React.FC<{ onFile: (f: File) => void }> = ({ onFile }) => {
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div
      className={`upload-zone ${dragging ? "dragging" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        const file = e.dataTransfer.files[0];
        if (file) onFile(file);
      }}
      onClick={() => inputRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
      aria-label="Upload audio file"
    >
      <input
        ref={inputRef}
        type="file"
        accept=".mp3,.wav,.m4a,.flac,.ogg,.webm"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }}
        style={{ display: "none" }}
      />
      <div className="upload-icon-ring"><UploadIcon /></div>
      <p className="upload-primary">Drop audio file here</p>
      <p className="upload-secondary">or click to browse</p>
      <p className="upload-formats">MP3 · WAV · M4A · FLAC · OGG</p>
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Microphone recorder
// ─────────────────────────────────────────────────────────────────────────────
const Recorder: React.FC<{ onFile: (f: File) => void }> = ({ onFile }) => {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
    recRef.current?.stream.getTracks().forEach((t) => t.stop());
  }, []);

  const start = async () => {
    setErr(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const type = rec.mimeType || "audio/webm";
        const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
        onFile(new File(chunks, `recording.${ext}`, { type }));
      };
      rec.start();
      recRef.current = rec;
      setRecording(true);
      setSeconds(0);
      timerRef.current = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    } catch {
      setErr("Microphone not available — check browser permissions.");
    }
  };

  const stop = () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
    recRef.current?.stop();
    setRecording(false);
  };

  return (
    <div className="recorder">
      <button className={`btn-record ${recording ? "is-recording" : ""}`}
        onClick={recording ? stop : start}>
        <MicIcon />
        <span>{recording ? `Stop & transcribe (${seconds}s)` : "Sing into the mic"}</span>
      </button>
      {err && <p className="recorder-err">{err}</p>}
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Progress
// ─────────────────────────────────────────────────────────────────────────────
const ProgressDisplay: React.FC<{ stage: ProcessingStage; filename: string; separate: boolean }> =
  ({ stage, filename, separate }) => {
    const stages = STAGES.filter((s) => separate || s.key !== "extracting_vocals");
    const lookup = stage === "queued" ? "normalizing" : stage;
    const currentIdx = Math.max(0, stages.findIndex((s) => s.key === lookup));

    return (
      <div className="progress-panel">
        <div className="progress-file"><MusicIcon /><span>{filename}</span></div>
        <div className="progress-stages">
          {stages.map((s, i) => {
            const status = i < currentIdx ? "done" : i === currentIdx ? "active" : "pending";
            return (
              <div key={s.key} className={`stage-row stage-${status}`}>
                <div className="stage-dot">
                  {status === "done" ? (
                    <svg viewBox="0 0 10 10" width={10} height={10}>
                      <polyline points="2,5 4,8 8,2" stroke="currentColor" strokeWidth={1.5} fill="none" />
                    </svg>
                  ) : status === "active" ? <div className="stage-dot-pulse" /> : null}
                </div>
                <div className="stage-text">
                  <span className="stage-label">{s.label}</span>
                  {status === "active" && <span className="stage-detail">{s.detail}</span>}
                </div>
              </div>
            );
          })}
        </div>
        <div className="progress-bar-wrap">
          <div className="progress-bar-fill"
            style={{ width: `${Math.max(4, ((currentIdx + 0.5) / stages.length) * 100)}%` }} />
        </div>
      </div>
    );
  };

// ─────────────────────────────────────────────────────────────────────────────
// Notation output with synced playback
// ─────────────────────────────────────────────────────────────────────────────
interface OutputProps {
  result: TranscribeResponse;
  audioUrl: string | null;
  onReset: () => void;
  onRetryWithTonic: (tonic: string) => void;
}

const NotationOutput: React.FC<OutputProps> = ({ result, audioUrl, onReset, onRetryWithTonic }) => {
  const [copied, setCopied] = useState(false);
  const [script, setScript] = useState<Script>("latin");
  const [now, setNow] = useState(-1);
  const audioRef = useRef<HTMLAudioElement>(null);
  const stopAtRef = useRef<number | null>(null);

  const text = script === "latin" ? result.notation : result.notation_devanagari;
  const key: keyof SargamToken = script === "latin" ? "sargam" : "devanagari";

  const handleCopy = () => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  const playRange = (start: number, end?: number) => {
    const a = audioRef.current;
    if (!a) return;
    a.currentTime = Math.max(0, start - 0.05);
    stopAtRef.current = end ?? null;
    a.play();
  };

  const onTime = () => {
    const a = audioRef.current;
    if (!a) return;
    setNow(a.currentTime);
    if (stopAtRef.current !== null && a.currentTime >= stopAtRef.current) {
      a.pause();
      stopAtRef.current = null;
    }
  };

  return (
    <div className="output-panel">
      <div className="output-header">
        <div className="output-title-group">
          <h2 className="output-title">Sargam Notation</h2>
          <p className="output-filename">{result.filename}</p>
        </div>
        <div className="output-actions">
          <div className="seg-toggle" role="group" aria-label="Script">
            <button className={script === "latin" ? "on" : ""} onClick={() => setScript("latin")}>S R G</button>
            <button className={script === "devanagari" ? "on" : ""} onClick={() => setScript("devanagari")}>सा रे ग</button>
          </div>
          <button className="btn-copy" onClick={handleCopy} aria-label="Copy notation">
            {copied ? <CheckIcon /> : <CopyIcon />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
          <button className="btn-reset" onClick={onReset}>New File</button>
        </div>
      </div>

      <div className="meta-row">
        {result.tonic && (
          <div className="meta-pill meta-pill-sa">
            <span className="meta-val">Sa = {result.tonic.western}</span>
            <span className="meta-key">
              {result.tonic.source === "user" ? "your choice" : `auto · ${result.tonic.hz} Hz`}
            </span>
          </div>
        )}
        <div className="meta-pill"><span className="meta-val">{result.meta.note_count}</span><span className="meta-key">notes</span></div>
        <div className="meta-pill"><span className="meta-val">{result.meta.phrase_count}</span><span className="meta-key">phrases</span></div>
        <div className="meta-pill"><span className="meta-val">{result.meta.duration}s</span><span className="meta-key">duration</span></div>
      </div>

      {result.tonic && result.tonic.source !== "user" && (
        <div className="tonic-fix">
          <span>Sa sounds wrong? Pick it and re-run:</span>
          <select defaultValue="" onChange={(e) => e.target.value && onRetryWithTonic(e.target.value)}>
            <option value="" disabled>Choose Sa…</option>
            {TONIC_OPTIONS.filter((t) => t !== "auto").map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      )}

      {audioUrl && (
        <audio ref={audioRef} className="player" src={audioUrl} controls onTimeUpdate={onTime} />
      )}

      <div className="phrases">
        {result.phrase_tokens.map((phrase, pi) => {
          const pStart = phrase[0].start;
          const pEnd = phrase[phrase.length - 1].end;
          const active = now >= pStart && now <= pEnd;
          return (
            <div key={pi} className={`phrase ${active ? "phrase-active" : ""}`}>
              <button className="phrase-play" disabled={!audioUrl}
                onClick={() => playRange(pStart, pEnd)} aria-label={`Play phrase ${pi + 1}`}>
                <span className="phrase-num">{pi + 1}</span>▶
              </button>
              <div className="phrase-notes">
                {phrase.map((t, ti) => (
                  <span key={ti}
                    className={`swara ${now >= t.start && now < t.end ? "swara-now" : ""}`}
                    title={`${t.start.toFixed(2)}s · ${t.duration.toFixed(2)}s`}
                    onClick={() => playRange(t.start, t.end)}>
                    {t[key] as string}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      <details className="legend-block">
        <summary>Plain-text notation</summary>
        <pre className="notation-text">{text}</pre>
      </details>

      {result.meta.legend && (
        <details className="legend-block">
          <summary>Notation Guide</summary>
          <pre className="legend-text">{result.meta.legend}</pre>
        </details>
      )}
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Main App
// ─────────────────────────────────────────────────────────────────────────────
export default function App() {
  const [stage, setStage] = useState<ProcessingStage>("idle");
  const [filename, setFilename] = useState("");
  const [result, setResult] = useState<TranscribeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tonic, setTonic] = useState("auto");
  const [separate, setSeparate] = useState(true);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const lastFileRef = useRef<File | null>(null);
  const runRef = useRef(0); // increments per run; stale polls are ignored

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);

  const runJob = useCallback(async (file: File, tonicChoice: string) => {
    const run = ++runRef.current;
    setError(null);
    setResult(null);
    setFilename(file.name);
    setStage("uploading");
    lastFileRef.current = file;
    setAudioUrl((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(file); });

    const form = new FormData();
    form.append("file", file);
    form.append("tonic", tonicChoice);
    form.append("separate", String(separate));

    try {
      const res = await fetch(`${BACKEND_URL}/jobs`, { method: "POST", body: form });
      if (!res.ok) {
        const d = await res.json().catch(() => ({ detail: "Server error" }));
        throw new Error(d.detail || `HTTP ${res.status}`);
      }
      const { job_id } = await res.json();

      while (runRef.current === run) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        if (runRef.current !== run) return;
        const jr = await fetch(`${BACKEND_URL}/jobs/${job_id}`);
        if (!jr.ok) throw new Error(`Lost track of job (HTTP ${jr.status})`);
        const job: JobStatus = await jr.json();
        if (runRef.current !== run) return;
        if (job.status === "done" && job.result) {
          setResult(job.result);
          setStage("done");
          return;
        }
        if (job.status === "error") throw new Error(job.error || "Processing failed");
        setStage(job.stage);
      }
    } catch (e: any) {
      if (runRef.current !== run) return;
      setError(e?.message || "Unknown error occurred");
      setStage("error");
    }
  }, [separate]);

  const handleFile = useCallback((f: File) => runJob(f, tonic), [runJob, tonic]);

  const handleReset = () => {
    runRef.current++;
    setStage("idle");
    setResult(null);
    setError(null);
    setFilename("");
  };

  const busy = stage !== "idle" && stage !== "done" && stage !== "error";

  return (
    <div className="app">
      <div className="bg-ornament" aria-hidden="true">
        <div className="bg-circle bg-circle-1" />
        <div className="bg-circle bg-circle-2" />
        <div className="raaga-letters" aria-hidden="true">
          <span>स</span><span>र</span><span>ग</span><span>म</span>
          <span>प</span><span>ध</span><span>नि</span>
        </div>
      </div>

      <header className="header">
        <div className="logo-mark"><MusicIcon /></div>
        <div>
          <h1 className="logo-text">Sargam <span className="logo-accent">AI</span></h1>
          <p className="logo-sub">Indian Music Notation Generator</p>
        </div>
      </header>

      <main className="main">
        {stage === "idle" && (
          <div className="center-card">
            <p className="tagline">
              Upload or sing a melody.<br />
              Get <em>authentic</em> Indian Sargam notation.
            </p>
            <UploadZone onFile={handleFile} />
            <Recorder onFile={handleFile} />
            <div className="options">
              <label className="opt">
                <span>Sa (tonic)</span>
                <select value={tonic} onChange={(e) => setTonic(e.target.value)}>
                  {TONIC_OPTIONS.map((t) => (
                    <option key={t} value={t}>{t === "auto" ? "Detect automatically" : t}</option>
                  ))}
                </select>
              </label>
              <label className="opt opt-check">
                <input type="checkbox" checked={separate} onChange={(e) => setSeparate(e.target.checked)} />
                <span>Separate vocals from instruments <em>(turn off for solo singing — much faster)</em></span>
              </label>
            </div>
          </div>
        )}

        {busy && <ProgressDisplay stage={stage} filename={filename} separate={separate} />}

        {stage === "done" && result && (
          <NotationOutput
            result={result}
            audioUrl={audioUrl}
            onReset={handleReset}
            onRetryWithTonic={(t) => lastFileRef.current && runJob(lastFileRef.current, t)}
          />
        )}

        {stage === "error" && (
          <div className="error-panel">
            <div className="error-icon">✕</div>
            <h3 className="error-title">Processing Failed</h3>
            <p className="error-msg">{error}</p>
            <button className="btn-reset" onClick={handleReset}>Try Again</button>
          </div>
        )}
      </main>

      <footer className="footer">
        <p>Sargam AI · Sa follows the singer · No data stored · Runs locally</p>
      </footer>
    </div>
  );
}
