import os
import shutil
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from openai import OpenAIError, RateLimitError
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException
from pydantic import BaseModel

from app.core.config import settings
from app.services.ingestion import ingest_document
from app.services.llm import generate_answer
from app.services.retrieval import retrieve_relevant_chunks

router = APIRouter()

RATE_LIMIT_DETAIL = "The free model's rate limit was reached. Wait a minute, or try again tomorrow if the daily limit is used up."

# --- Request/Response Models ---
class QueryRequest(BaseModel):
    question: str

class QueryResponse(BaseModel):
    answer: str
    source_chunks: list[str]
    model_used: str

# --- Endpoints ---
# Handlers are sync (`def`) on purpose: PDF parsing and OpenAI calls block,
# so FastAPI runs them in a worker thread instead of on the event loop.

@router.post("/upload", summary="Upload and index a PDF policy document")
def upload_document(file: Annotated[UploadFile, File()]):
    """Accepts a PDF, saves it, and indexes it into the vector store."""

    # basename() strips any directory parts so uploads can't escape upload_dir
    filename = os.path.basename(file.filename or "")
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    # Save uploaded file to disk
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Run ingestion pipeline
    try:
        result = ingest_document(file_path)
    except (ValueError, MalformedPDFException, PdfminerException) as e:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {e}") from e
    except RateLimitError as e:
        raise HTTPException(status_code=429, detail=RATE_LIMIT_DETAIL) from e
    except OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"Embedding provider error: {e}") from e

    return {
        "message": f"Successfully indexed '{filename}'",
        "chunks_indexed": result["chunks_indexed"]
    }


@router.post("/ask", response_model=QueryResponse, summary="Ask a question about uploaded documents")
def ask_question(request: QueryRequest):
    """Takes a question, retrieves relevant chunks, and returns a grounded answer."""

    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        # Step 1: Retrieve relevant chunks
        chunks = retrieve_relevant_chunks(request.question)

        # Step 2: Generate grounded answer
        return generate_answer(request.question, chunks)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RateLimitError as e:
        raise HTTPException(status_code=429, detail=RATE_LIMIT_DETAIL) from e
    except OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"LLM provider error: {e}") from e


@router.get("/health", summary="Health check")
def health_check():
    return {"status": "ok", "index_exists": os.path.exists(settings.index_path)}
