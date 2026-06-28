import os
import uuid
import shutil
import tempfile
import traceback
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sargam_engine.pipeline import run_pipeline

app = FastAPI(title="Sargam AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path(tempfile.gettempdir()) / "sargam_uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}


@app.get("/health")
def health():
    return {"status": "ok", "service": "Sargam AI"}


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Please upload mp3, wav, m4a, flac, or ogg."
        )

    job_id = str(uuid.uuid4())
    job_dir = UPLOAD_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    input_path = job_dir / f"input{ext}"
    try:
        contents = await file.read()
        with open(input_path, "wb") as f:
            f.write(contents)

        result = run_pipeline(str(input_path), str(job_dir))

        return JSONResponse(content={
            "status": "success",
            "job_id": job_id,
            "filename": file.filename,
            "notation": result["notation"],
            "phrases": result["phrases"],
            "meta": result["meta"],
        })

    except Exception as e:
        tb = traceback.format_exc()
        print(f"[ERROR] Job {job_id}:\n{tb}")
        raise HTTPException(status_code=500, detail=f"Processing error: {str(e)}")
    finally:
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass
