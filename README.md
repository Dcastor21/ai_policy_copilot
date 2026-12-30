# AI Policy Copilot

![CI](https://github.com/Dcastor21/ai_policy_copilot/actions/workflows/ci.yml/badge.svg)

## What it does

Upload policy PDFs (employee handbooks, security policies, compliance documents) and ask questions in plain English. You get an answer the model is instructed to draw only from those documents, with page references and the exact source passages it was given. It's for employees, HR, and compliance teams who need quick answers from long policy documents without reading them end to end.

## Demo

> 📸 _Screenshot or demo link goes here._

## Architecture

```mermaid
flowchart LR
    U["PDF upload<br/>POST /api/v1/upload"] --> I["Ingestion<br/>pdfplumber, page by page,<br/>labels each chunk<br/>[Document, Page N]"]
    I --> C["Chunking<br/>500 chars, 50 overlap"]
    C --> E["Embeddings<br/>BGE base v1.5 (via OpenRouter)"]
    E --> F[("FAISS index<br/>files on local disk")]
    Q["Question<br/>POST /api/v1/ask"] --> R["Retrieval<br/>embed question,<br/>top-4 similarity search"]
    F --> R
    R --> L["LLM<br/>free model via OpenRouter,<br/>with fallbacks, temperature 0.2"]
    L --> A["Cited answer<br/>[Page N] in text + 4 source chunks"]
```

| Layer | Stack | Code |
|---|---|---|
| Frontend | Next.js 16, React 19, Tailwind | [`fe/src`](fe/src) |
| API | FastAPI | [`be/app/api/routes.py`](be/app/api/routes.py) |
| Ingestion | pdfplumber, LangChain text splitter, FAISS | [`be/app/services/ingestion.py`](be/app/services/ingestion.py) |
| Retrieval | FAISS similarity search | [`be/app/services/retrieval.py`](be/app/services/retrieval.py) |
| Generation | OpenRouter (OpenAI-compatible Chat Completions) | [`be/app/services/llm.py`](be/app/services/llm.py) |

## Design choices and why

**Chunking: 500 characters, 50 overlap, recursive splitting.**
LangChain's `RecursiveCharacterTextSplitter` breaks text at paragraphs first, then lines, sentences, and words. Short chunks keep each of the 4 retrieved passages specific and the prompt small. The overlap keeps a sentence that straddles a boundary retrievable from either side. Sizes are in characters, not tokens, and are configurable (`CHUNK_SIZE`, `CHUNK_OVERLAP`).

**Models: OpenRouter, free for answers, near-free for embeddings.**
Everything goes through OpenRouter's OpenAI-compatible API, with one API key and nothing to host.
- **Answers:** `nvidia/nemotron-3.5-lightning:free`. Free models are often rate limited or down, so the request also lists fallbacks (`google/gemma-4-31b-it:free`, then `openrouter/free`, which picks any free model that's up). OpenRouter tries them in order, and `model_used` in the response says which one answered. Free models allow 20 requests a minute and 50 a day, or 1,000 a day once the account has bought $10 of credits. Free providers may log prompts, so don't upload confidential documents.
- **Embeddings:** `baai/bge-base-en-v1.5`, at $0.005 per million tokens (about $0.0001 for a 50-page PDF), so the account needs a little credit. The only free embedding model was unavailable when tested, and embeddings can't fall back to another model, because vectors from different models can't be compared. BGE reads at most 512 tokens per text, so keep `CHUNK_SIZE` under about 1,500 characters. Changing the embedding model means re-indexing every document (delete `faiss_index/`).

Neither model was benchmarked against alternatives.

**Vector store: FAISS on local disk.**
FAISS runs in-process and saves the index as files, so there's no database server to run. That fits a single-instance app with a small document set. LangChain's wrapper uses exact (flat) search, which is fine at this scale. Trade-offs: the index is reloaded from disk on every question, documents can't be removed, and loading uses pickle, so only load indexes this app created.

**Citations: a document-and-page label on every chunk, plus the raw sources.**
1. Ingestion chunks each page on its own and starts every chunk with `[Document title, Page N]`. The title comes from the PDF's metadata, else its first line, else the filename. Because the label is embedded with the text, a question that names a document ("At Example Co., …") retrieves that document's chunks, and a passage from the middle of a page still knows its page.
2. The system prompt tells the model to answer only from the provided context, to use only the named document's excerpts when the question names one, and to cite pages as `[Page N]`.
3. The API returns the answer **and** the exact 4 chunks the model saw (`source_chunks`). The UI shows them under "Sources" so a reader can check the answer.

The backend does not verify citations. See [Limitations](#limitations).

## How to run

**Prerequisites:** Python 3.12, Node.js 20+, an [OpenRouter API key](https://openrouter.ai/keys) with a little credit (embeddings cost fractions of a cent).

**1. Backend** (terminal 1, from the repo root):

```bash
cd be
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then set OPENROUTER_API_KEY in .env
uvicorn app.main:app --reload --port 8000
```

API explorer: http://localhost:8000/docs

**2. Frontend** (terminal 2, from the repo root):

```bash
cd fe
npm install
npm run dev
```

Open http://localhost:3000, upload [`docs/sample-policy.pdf`](docs/sample-policy.pdf) (a fictional 3-page policy), and ask "How much is the internet stipend?"

**Or use the API directly** (from the repo root, with the backend running):

```bash
curl -F "file=@docs/sample-policy.pdf" http://localhost:8000/api/v1/upload
curl -X POST http://localhost:8000/api/v1/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "How much is the internet stipend?"}'
```

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/upload` | Upload a PDF and add it to the index |
| `POST /api/v1/ask` | Ask a question; returns `answer`, `source_chunks`, `model_used` |
| `GET /api/v1/health` | Status and whether an index exists |

**Configuration** (`be/.env`):

| Variable | Default | |
|---|---|---|
| `OPENROUTER_API_KEY` | — | Required for upload and ask |
| `LLM_MODEL` | `nvidia/nemotron-3.5-lightning:free` | Chat model for answers |
| `LLM_FALLBACK_MODELS` | `["google/gemma-4-31b-it:free","openrouter/free"]` | JSON list, tried in order if `LLM_MODEL` fails |
| `LLM_REASONING` | `false` | Let reasoning models think first; slower, and can return empty answers |
| `EMBEDDING_MODEL` | `baai/bge-base-en-v1.5` | Embedding model; changing it needs a re-index |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `500` / `50` | Characters |
| `TOP_K_RESULTS` | `4` | Chunks retrieved per question |
| `UPLOAD_DIR` / `INDEX_PATH` | `uploads` / `faiss_index` | Relative to `be/` |

The frontend calls `http://localhost:8000` by default; set `NEXT_PUBLIC_API_URL` to change it. A backend-only Docker setup is described in [`be/DOCKER_README.md`](be/DOCKER_README.md).

## Tests

```bash
cd be
pip install -r requirements-dev.txt
pytest
```

12 backend tests. OpenAI is mocked, so tests need no API key and make no network calls.

- **Covered:**
  - API status codes and error mapping: empty question → 400, no index → 404, LLM provider error → 502, non-PDF → 400, unreadable PDF → 400.
  - Upload filenames can't write outside the upload directory.
  - Chunk size limits.
  - The prompt contains the retrieved chunks and the configured model.
- **Not covered:**
  - Real PDF extraction and the FAISS round trip.
  - Answer quality and citation accuracy (no evaluation set yet).
  - The frontend: CI only lints and builds it.

CI runs on every push: ruff, mypy, and pytest for the backend; lint and production build for the frontend.

## Limitations

- **Citations aren't guaranteed.** Every chunk is labeled with its document and page, but the model doesn't always cite them; with reasoning off, short answers often omit the `[Page N]`. A sentence that crosses a page break is split between two chunks.
- **Conditional rules can be misapplied.** In testing, the default model answered "3 days" for bereavement when the funeral was 400 miles away, missing the "5 days if over 300 miles" condition. Reasoning (`LLM_REASONING=true`) may help, but it made that model use up its token budget and return nothing.
- **Indexes from before the chunk labels.** Chunks indexed by older versions have no labels; delete `faiss_index/` and re-upload.
- **Grounding is prompt-only.** Nothing checks that the answer is supported by the retrieved chunks.
- **One shared index.** Every upload goes into the same index. Documents can't be listed or removed, and re-uploading a file indexes it twice.
- **No OCR.** Scanned or image-only PDFs are rejected.
- **No conversation memory.** Each question is answered on its own; history lives only in the browser.
- **Not production-hardened.** No authentication, CORS allows any origin, no upload size limit, and files stay on disk even if indexing fails.

## What's next

1. **Structured citations:** chunk per page, store `{source, page}` with each chunk, return a `citations` array (the frontend type already exists), and render numbered markers linked to sources.
2. **Evaluation set:** questions with known answers over sample policies, measuring retrieval hit rate and citation accuracy in CI.
3. **Document management:** list and delete documents, skip duplicate uploads.
4. **Hardening:** authentication, CORS allowlist, upload size limits, background ingestion.
5. **Dependencies:** move the FAISS integration off `langchain-community`, which is being sunset.
6. **Deployment:** add the missing environment secrets and re-enable automatic deploys (CD is manual-only for now), and add a frontend Dockerfile.
