export interface TranscribeResponse {
  status: "success" | "error";
  job_id: string;
  filename: string;
  notation: string;
  phrases: string[];
  meta: {
    note_count: number;
    phrase_count: number;
    duration: number;
    legend: string;
  };
}

export type ProcessingStage =
  | "idle"
  | "uploading"
  | "normalizing"
  | "extracting_vocals"
  | "detecting_pitch"
  | "converting"
  | "done"
  | "error";

export interface StageInfo {
  label: string;
  description: string;
}
