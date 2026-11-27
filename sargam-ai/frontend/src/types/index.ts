export interface SargamToken {
  sargam: string;
  devanagari: string;
  syllable: string;
  swara: number;
  start: number;
  end: number;
  duration: number;
  dots: number;
  confidence: number;
}

export interface TonicInfo {
  hz: number;
  western: string;
  source: "user" | "essentia" | "histogram";
  confidence: number;
}

export interface TranscribeResponse {
  status: "success" | "error";
  job_id: string;
  filename: string;
  notation: string;
  notation_devanagari: string;
  phrases: string[];
  phrases_devanagari: string[];
  phrase_tokens: SargamToken[][];
  tonic: TonicInfo | null;
  meta: {
    note_count: number;
    phrase_count: number;
    duration: number;
    legend: string;
    vocal_separation?: boolean;
  };
}

export type ProcessingStage =
  | "idle"
  | "uploading"
  | "queued"
  | "normalizing"
  | "extracting_vocals"
  | "detecting_pitch"
  | "detecting_tonic"
  | "converting"
  | "done"
  | "error";

export interface JobStatus {
  status: "queued" | "running" | "done" | "error";
  stage: ProcessingStage;
  filename?: string;
  result?: TranscribeResponse;
  error?: string;
}

export type Script = "latin" | "devanagari";
