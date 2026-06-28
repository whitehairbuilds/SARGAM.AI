import React, { useState, useRef, useCallback, useEffect } from "react";
import { TranscribeResponse, ProcessingStage } from "./types";
import "./index.css";

// ─────────────────────────────────────────────────────────────────────────────
// Stage progression for UI
// ─────────────────────────────────────────────────────────────────────────────
const STAGES: { key: ProcessingStage; label: string; detail: string }[] = [
  { key: "uploading",         label: "Uploading",         detail: "Sending audio to server…" },
  { key: "normalizing",       label: "Normalizing",        detail: "Cleaning & normalizing audio…" },
  { key: "extracting_vocals", label: "Vocal Extraction",   detail: "Separating lead melody with Demucs…" },
  { key: "detecting_pitch",   label: "Pitch Detection",    detail: "Analysing melody with Basic Pitch…" },
  { key: "converting",        label: "Sargam Conversion",  detail: "Converting to Indian notation…" },
];

const BACKEND_URL =
  process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";

// ─────────────────────────────────────────────────────────────────────────────
// SVG Icons
// ─────────────────────────────────────────────────────────────────────────────
const UploadIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} width={28} height={28}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M12 16V4m0 0L8 8m4-4 4 4M4 20h16" />
  </svg>
);

const MusicIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} width={22} height={22}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2z" />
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
// Upload Zone Component
// ─────────────────────────────────────────────────────────────────────────────
interface UploadZoneProps {
  onFile: (f: File) => void;
  disabled: boolean;
}

const UploadZone: React.FC<UploadZoneProps> = ({ onFile, disabled }) => {
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      if (disabled) return;
      const file = e.dataTransfer.files[0];
      if (file) onFile(file);
    },
    [onFile, disabled]
  );

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) onFile(file);
  };

  return (
    <div
      className={`upload-zone ${dragging ? "dragging" : ""} ${disabled ? "disabled" : ""}`}
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      onClick={() => !disabled && inputRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && !disabled && inputRef.current?.click()}
      aria-label="Upload audio file"
    >
      <input
        ref={inputRef}
        type="file"
        accept=".mp3,.wav,.m4a,.flac,.ogg"
        onChange={handleChange}
        style={{ display: "none" }}
      />
      <div className="upload-icon-ring">
        <UploadIcon />
      </div>
      <p className="upload-primary">Drop audio file here</p>
      <p className="upload-secondary">or click to browse</p>
      <p className="upload-formats">MP3 · WAV · M4A · FLAC · OGG</p>
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Progress Display
// ─────────────────────────────────────────────────────────────────────────────
interface ProgressDisplayProps {
  stage: ProcessingStage;
  filename: string;
}

const ProgressDisplay: React.FC<ProgressDisplayProps> = ({ stage, filename }) => {
  const currentIdx = STAGES.findIndex((s) => s.key === stage);
  const current = STAGES[currentIdx];

  return (
    <div className="progress-panel">
      <div className="progress-file">
        <MusicIcon />
        <span>{filename}</span>
      </div>

      <div className="progress-stages">
        {STAGES.map((s, i) => {
          const status =
            i < currentIdx ? "done" : i === currentIdx ? "active" : "pending";
          return (
            <div key={s.key} className={`stage-row stage-${status}`}>
              <div className="stage-dot">
                {status === "done" ? (
                  <svg viewBox="0 0 10 10" width={10} height={10}>
                    <polyline points="2,5 4,8 8,2" stroke="currentColor" strokeWidth={1.5} fill="none" />
                  </svg>
                ) : status === "active" ? (
                  <div className="stage-dot-pulse" />
                ) : null}
              </div>
              <div className="stage-text">
                <span className="stage-label">{s.label}</span>
                {status === "active" && (
                  <span className="stage-detail">{s.detail}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="progress-bar-wrap">
        <div
          className="progress-bar-fill"
          style={{
            width: `${Math.max(4, ((currentIdx + 0.5) / STAGES.length) * 100)}%`,
          }}
        />
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Notation Output
// ─────────────────────────────────────────────────────────────────────────────
interface NotationOutputProps {
  result: TranscribeResponse;
  onReset: () => void;
}

const NotationOutput: React.FC<NotationOutputProps> = ({ result, onReset }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(result.notation).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="output-panel">
      {/* Header */}
      <div className="output-header">
        <div className="output-title-group">
          <h2 className="output-title">Sargam Notation</h2>
          <p className="output-filename">{result.filename}</p>
        </div>
        <div className="output-actions">
          <button className="btn-copy" onClick={handleCopy} aria-label="Copy notation">
            {copied ? <CheckIcon /> : <CopyIcon />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
          <button className="btn-reset" onClick={onReset}>
            New File
          </button>
        </div>
      </div>

      {/* Stats row */}
      <div className="meta-row">
        <div className="meta-pill">
          <span className="meta-val">{result.meta.note_count}</span>
          <span className="meta-key">notes</span>
        </div>
        <div className="meta-pill">
          <span className="meta-val">{result.meta.phrase_count}</span>
          <span className="meta-key">phrases</span>
        </div>
        <div className="meta-pill">
          <span className="meta-val">{result.meta.duration}s</span>
          <span className="meta-key">duration</span>
        </div>
      </div>

      {/* Notation block */}
      <div className="notation-block">
        <pre className="notation-text">{result.notation}</pre>
      </div>

      {/* Legend */}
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

  // Simulate intermediate stage progression during upload
  const simulateStages = useCallback(async () => {
    const delays: ProcessingStage[] = [
      "uploading",
      "normalizing",
      "extracting_vocals",
      "detecting_pitch",
      "converting",
    ];
    const timings = [0, 800, 2000, 5000, 10000];

    for (let i = 0; i < delays.length; i++) {
      await new Promise((r) => setTimeout(r, timings[i]));
      setStage(delays[i]);
    }
  }, []);

  const handleFile = useCallback(
    async (file: File) => {
      setError(null);
      setResult(null);
      setFilename(file.name);

      // Start stage progression animation
      simulateStages();

      const formData = new FormData();
      formData.append("file", file);

      try {
        const res = await fetch(`${BACKEND_URL}/transcribe`, {
          method: "POST",
          body: formData,
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({ detail: "Server error" }));
          throw new Error(errData.detail || `HTTP ${res.status}`);
        }

        const data: TranscribeResponse = await res.json();
        setResult(data);
        setStage("done");
      } catch (e: any) {
        setError(e.message || "Unknown error occurred");
        setStage("error");
      }
    },
    [simulateStages]
  );

  const handleReset = () => {
    setStage("idle");
    setResult(null);
    setError(null);
    setFilename("");
  };

  return (
    <div className="app">
      {/* Background ornament */}
      <div className="bg-ornament" aria-hidden="true">
        <div className="bg-circle bg-circle-1" />
        <div className="bg-circle bg-circle-2" />
        <div className="raaga-letters" aria-hidden="true">
          <span>स</span><span>र</span><span>ग</span><span>म</span>
          <span>प</span><span>ध</span><span>नि</span>
        </div>
      </div>

      {/* Header */}
      <header className="header">
        <div className="logo-mark">
          <MusicIcon />
        </div>
        <div>
          <h1 className="logo-text">Sargam <span className="logo-accent">AI</span></h1>
          <p className="logo-sub">Indian Music Notation Generator</p>
        </div>
      </header>

      {/* Main content */}
      <main className="main">
        {stage === "idle" && (
          <div className="center-card">
            <p className="tagline">
              Upload a vocal recording.<br />
              Get <em>authentic</em> Indian Sargam notation.
            </p>
            <UploadZone onFile={handleFile} disabled={false} />
            <div className="sa-note">
              <span className="sa-badge">Sa = C</span>
              <span>Fixed-Sa system. Sa is always mapped to C.</span>
            </div>
          </div>
        )}

        {(stage !== "idle" && stage !== "done" && stage !== "error") && (
          <ProgressDisplay stage={stage} filename={filename} />
        )}

        {stage === "done" && result && (
          <NotationOutput result={result} onReset={handleReset} />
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

      {/* Footer */}
      <footer className="footer">
        <p>Sargam AI · Sa is always C · No data stored · Runs locally</p>
      </footer>
    </div>
  );
}
