import asyncio
import shutil
import uuid
import time
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.column_mapper import detect_columns, ALL_METRICS
from app.services.processor import read_file, process_dataframe, generate_excel_files

BASE_DIR = Path(__file__).resolve().parent
TEMP_DIR = BASE_DIR / "temp"
STATIC_DIR = BASE_DIR / "static"
MAX_FILE_SIZE = 15 * 1024 * 1024  # 15MB
TTL_SECONDS = 15 * 60  # 15 minutes

jobs: dict[str, dict] = {}


async def cleanup_expired_jobs():
    while True:
        await asyncio.sleep(60)
        now = time.time()
        expired = [jid for jid, j in jobs.items() if now - j["created_at"] > TTL_SECONDS]
        for jid in expired:
            job_dir = TEMP_DIR / jid
            if job_dir.exists():
                shutil.rmtree(job_dir, ignore_errors=True)
            jobs.pop(jid, None)


@asynccontextmanager
async def lifespan(app: FastAPI):
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    task = asyncio.create_task(cleanup_expired_jobs())
    yield
    task.cancel()
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR, ignore_errors=True)


app = FastAPI(
    title="DailyBankAggregator",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ProcessRequest(BaseModel):
    selected_bank: str | None = None


# --- API Endpoints ---

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "Nenhum arquivo enviado")

    ext = Path(file.filename).suffix.lower()
    if ext not in (".csv", ".xlsx", ".xls"):
        raise HTTPException(400, f"Formato não suportado: {ext}. Use .csv ou .xlsx")

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(413, f"Arquivo excede o limite de {MAX_FILE_SIZE // (1024*1024)}MB")

    job_id = str(uuid.uuid4())
    job_dir = TEMP_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    file_path = job_dir / file.filename
    file_path.write_bytes(contents)

    try:
        df = read_file(contents, file.filename)
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(400, f"Erro ao ler arquivo: {str(e)}")

    bank_values = None
    columns = list(df.columns)
    mapping = detect_columns(columns)

    if mapping.bank_col and mapping.bank_col in df.columns:
        bank_values = df[mapping.bank_col].dropna().astype(str).tolist()
        mapping = detect_columns(columns, bank_values)

    jobs[job_id] = {
        "created_at": time.time(),
        "filename": file.filename,
        "file_path": str(file_path),
        "mapping": mapping,
        "processed": False,
        "output_files": [],
    }

    detected = {
        "date_column": mapping.date_col,
        "bank_column": mapping.bank_col,
        "id_column": mapping.id_col,
        "metrics": {k: v for k, v in mapping.metric_cols.items()},
        "is_multi_bank": mapping.is_multi_bank,
    }

    return {
        "job_id": job_id,
        "detected_columns": detected,
        "detected_banks": mapping.detected_banks,
        "warnings": mapping.warnings,
        "row_count": len(df),
    }


@app.post("/process/{job_id}")
async def process_job(job_id: str, request: ProcessRequest | None = None):
    if job_id not in jobs:
        raise HTTPException(404, "Job não encontrado ou expirado")

    job = jobs[job_id]
    file_path = Path(job["file_path"])
    if not file_path.exists():
        raise HTTPException(404, "Arquivo original não encontrado")

    mapping = job["mapping"]
    contents = file_path.read_bytes()

    try:
        df = read_file(contents, job["filename"])
    except Exception as e:
        raise HTTPException(400, f"Erro ao reler arquivo: {str(e)}")

    selected_bank = request.selected_bank if request else None

    try:
        results = process_dataframe(df, mapping, selected_bank)
    except ValueError as e:
        raise HTTPException(422, str(e))

    output_dir = TEMP_DIR / job_id / "output"
    output_files = generate_excel_files(results, output_dir)

    job["processed"] = True
    job["output_files"] = output_files

    return {
        "job_id": job_id,
        "files": [
            {"name": f["name"], "url": f"/download/{job_id}/{f['name']}"}
            for f in output_files
        ],
    }


@app.get("/download/{job_id}/{filename}")
async def download_file(job_id: str, filename: str):
    if job_id not in jobs:
        raise HTTPException(404, "Job não encontrado ou expirado")

    filepath = TEMP_DIR / job_id / "output" / filename
    if not filepath.exists():
        raise HTTPException(404, "Arquivo não encontrado")

    return FileResponse(
        path=str(filepath),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# --- Frontend ---

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(500, "Frontend não encontrado")
    return HTMLResponse(content=index_path.read_text(encoding="utf-8"))


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
