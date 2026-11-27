import os
import shutil
import tempfile
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from sargam_engine.note_converter import parse_tonic
from sargam_engine.pipeline import demucs_available, run_pipeline

app = FastAPI(title="Sargam AI", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path(tempfile.gettempdir()) / "sargam_uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".webm"}
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
JOB_TTL_SECONDS = 3600

# Heavy ML work: run a couple at a time, never on the event loop.
EXECUTOR = ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "2")))
JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


@app.get("/health")
def health():
    return {"status": "ok", "service": "Sargam AI", "vocal_separation": demucs_available()}


async def _save_upload(file: UploadFile) -> Tuple[str, Path, Path]:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Use mp3, wav, m4a, flac, ogg or webm.")
    job_id = str(uuid.uuid4())
    job_dir = UPLOAD_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    input_path = job_dir / f"input{ext}"
    size = 0
    with open(input_path, "wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB * 1024 * 1024:
                out.close()
                shutil.rmtree(job_dir, ignore_errors=True)
                raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")
            out.write(chunk)
    return job_id, job_dir, input_path


def _parse_tonic_or_400(tonic: Optional[str]) -> Optional[float]:
    try:
        return parse_tonic(tonic)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _response(job_id: str, filename: str, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"status": "success", "job_id": job_id, "filename": filename, **result}


# ── Synchronous endpoint (simple API clients) ─────────────────────────────
@app.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    tonic: Optional[str] = Form(None),
    separate: bool = Form(True),
):
    tonic_hz = _parse_tonic_or_400(tonic)
    job_id, job_dir, input_path = await _save_upload(file)
    try:
        result = await run_in_threadpool(
            run_pipeline, str(input_path), str(job_dir), tonic_hz, separate
        )
        return _response(job_id, file.filename, result)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        print(f"[ERROR] Job {job_id}:\n{traceback.format_exc()}")
        raise HTTPException(500, f"Processing error: {e}")
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


# ── Job endpoints (used by the web UI for real progress) ──────────────────
@app.post("/jobs")
async def create_job(
    file: UploadFile = File(...),
    tonic: Optional[str] = Form(None),
    separate: bool = Form(True),
):
    tonic_hz = _parse_tonic_or_400(tonic)
    job_id, job_dir, input_path = await _save_upload(file)
    _cleanup_old_jobs()
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "queued", "stage": "queued", "created": time.time(),
                        "filename": file.filename}

    def set_stage(stage: str):
        with JOBS_LOCK:
            JOBS[job_id].update(status="running", stage=stage)

    def work():
        try:
            result = run_pipeline(str(input_path), str(job_dir), tonic_hz, separate,
                                  progress=set_stage)
            with JOBS_LOCK:
                JOBS[job_id].update(status="done", stage="done",
                                    result=_response(job_id, file.filename, result))
        except Exception as e:
            print(f"[ERROR] Job {job_id}:\n{traceback.format_exc()}")
            msg = str(e) if isinstance(e, ValueError) else f"Processing error: {e}"
            with JOBS_LOCK:
                JOBS[job_id].update(status="error", stage="error", error=msg)
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)

    EXECUTOR.submit(work)
    return {"job_id": job_id, "status": "queued"}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Job not found (it may have expired).")
        return {k: v for k, v in job.items() if k != "created"}


def _cleanup_old_jobs():
    cutoff = time.time() - JOB_TTL_SECONDS
    with JOBS_LOCK:
        for jid in [j for j, v in JOBS.items() if v["created"] < cutoff]:
            JOBS.pop(jid, None)
