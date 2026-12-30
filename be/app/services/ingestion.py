import os

import pdfplumber
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings
from app.services.embeddings import get_embeddings

MAX_TITLE_CHARS = 80


def extract_pages(file_path: str) -> tuple[str, list[str]]:
    """Return the document's title and the text of each page ("" for pages with no text)."""
    with pdfplumber.open(file_path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
        metadata_title = str((pdf.metadata or {}).get("Title") or "").strip()
    return document_title(metadata_title, pages, file_path), pages


def document_title(metadata_title: str, pages: list[str], file_path: str) -> str:
    """Best available name for the document: PDF metadata, else its first line, else the filename."""
    first_line = next((line.strip() for page in pages for line in page.splitlines() if line.strip()), "")
    title = metadata_title or first_line or os.path.splitext(os.path.basename(file_path))[0]
    return title[:MAX_TITLE_CHARS]


def chunk_text(text: str) -> list[str]:
    """Split large text into smaller overlapping chunks."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ".", " "]
    )
    return splitter.split_text(text)


def build_chunks(title: str, pages: list[str]) -> list[str]:
    """Chunk each page on its own and label every chunk with its document and page.

    The label is part of the embedded text, so a question naming the document
    retrieves that document's chunks, and the model can cite the right page
    even for a chunk from the middle of a page.
    """
    chunks = []
    for page_number, text in enumerate(pages, start=1):
        if not text.strip():
            continue
        for piece in chunk_text(text):
            chunks.append(f"[{title}, Page {page_number}]\n{piece}")
    return chunks


def ingest_document(file_path: str) -> dict:
    """Full pipeline: extract → chunk → embed → store in FAISS."""
    # 1. Extract text
    title, pages = extract_pages(file_path)

    # 2. Chunk it
    chunks = build_chunks(title, pages)
    if not chunks:
        raise ValueError("Could not extract text from this PDF.")

    # 3. Create embeddings model
    embeddings = get_embeddings()

    # 4. Build or update FAISS index
    if os.path.exists(settings.index_path):
        # Load existing index and add new docs
        vectorstore = FAISS.load_local(
            settings.index_path,
            embeddings,
            allow_dangerous_deserialization=True
        )
        vectorstore.add_texts(chunks)
    else:
        # Create new index from scratch
        vectorstore = FAISS.from_texts(chunks, embeddings)

    # 5. Save to disk
    vectorstore.save_local(settings.index_path)

    return {"chunks_indexed": len(chunks), "status": "success"}
