# AI Policy Co-Pilot - Docker Setup

## Prerequisites
- Docker installed on your system
- Docker Compose installed
- OpenRouter API key

## Quick Start

1. **Clone and setup environment:**
   ```bash
   cd ai_policy_copilot/be
   cp .env.example .env
   # Edit .env and add your OPENROUTER_API_KEY
   ```

2. **Build and run with Docker Compose (Recommended):**
   ```bash
   docker-compose up --build
   ```

3. **Or build and run manually:**
   ```bash
   # Build the image
   docker build -t ai-policy-copilot .

   # Run the container
   docker run -p 8000:8000 --env-file .env ai-policy-copilot
   ```

## API Access

Once running, the API will be available at:
- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/api/v1/health

## Development

For development with hot reload:
```bash
docker-compose up --build
```

This will mount your local `app/` directory into the container, so changes will be reflected immediately.

## Volumes

The docker-compose setup includes volume mounts for:
- `./app:/app/app` - Application code (for development)
- `./uploads:/app/uploads` - Uploaded files
- `./faiss_index:/app/faiss_index` - Vector store index

## Environment Variables

Required:
- `OPENROUTER_API_KEY` - Your OpenRouter API key

Optional:
- `LLM_MODEL` - OpenRouter chat model used for answers (default: nvidia/nemotron-3.5-lightning:free)
- `LLM_FALLBACK_MODELS` - JSON list of models to try if that one fails (default: ["google/gemma-4-31b-it:free","openrouter/free"])
- `EMBEDDING_MODEL` - OpenRouter embedding model (default: baai/bge-base-en-v1.5)
- `CHUNK_SIZE` - Text chunk size in characters (default: 500)
- `CHUNK_OVERLAP` - Chunk overlap in characters (default: 50)
- `TOP_K_RESULTS` - Chunks retrieved per question (default: 4)
- `INDEX_PATH` - Path to FAISS index (default: faiss_index)