# Enterprise Multimodal RAG

A decoupled knowledge assistant that processes PDF, PPTX, DOCX and XLSX files and generates document-grounded answers with visual and spreadsheet citations. The two FastAPI services operate independently; knowledge and conversation history reside in MongoDB Atlas. Local screenshots are stored as citation assets and mounted read-only into the chat container.

## Architecture

```mermaid
flowchart TD
  D[Trusted local documents] --> I[Ingestion API - Windows]
  I --> T{Document format}
  T -->|PDF DOCX PPTX| V[Office conversion and PyMuPDF screenshots]
  V --> W[Bounded document workers]
  W --> H[Claude Haiku classification]
  H -->|Useful page| LP[LlamaParse Markdown]
  H -->|Decorative page| X[Skip]
  T -->|XLSX| E[Openpyxl original sheet rows and batches]
  E --> LP
  LP --> N[LlamaIndex nodes]
  N --> B[BGE embeddings - 384 dimensions]
  B --> DB[(Atlas knowledge_vectors and ingestion_manifest)]
  V --> S[Local accepted screenshots]
  U[Client / Swagger] --> C[Chat API - Docker or native]
  C --> M[(Atlas conversations)]
  M --> P[LlamaIndex memory and LangGraph planning]
  P --> R[LlamaIndex query engine]
  R -->|Shared index / source_type filters| DB
  DB --> R
  R --> A[Claude Haiku grounded synthesis]
  A --> Q[Validated visual and Excel citations]
  Q --> C
  S -->|Read-only asset mount| C
```

There are no direct HTTP calls or Python imports between the services. Both use shared settings, the same embedding model and database contracts. Microsoft Office COM runs on native Windows; it is not installed or automated inside the Linux chat container.

## Technology stack

| Component | Technology |
|---|---|
| API | FastAPI, Uvicorn |
| Native Office conversion | pywin32 |
| PDF rendering | PyMuPDF |
| Classification and answer generation | Anthropic Claude Haiku |
| Visual and spreadsheet parsing | LlamaCloud / LlamaParse |
| Spreadsheet source data | openpyxl |
| Ingestion concurrency | ThreadPoolExecutor |
| Indexing, retrieval, conversation memory | LlamaIndex |
| Agentic query routing | LangGraph |
| Embeddings | BAAI/bge-small-en-v1.5, local CPU (384 dimensions) |
| Vector index and conversation history | MongoDB Atlas |
| Chat container | Docker Compose, CPU PyTorch |
| Testing and packages | pytest, uv |

## Project structure

```text
enterprise-multimodal-rag/
  ingestion_service/
    main.py
    api/v1/ingestion.py
    core/application.py
    schemas/ingestion.py
    models/document.py
    prompts/classifier_prompt.py
    services/
      api_service.py
      ingestion_service.py
      visual_pipeline.py
      excel_pipeline.py
      classifier_service.py
      parser_service.py
      indexing_service.py
    tools/excel_tool.py
    utils/
  chat_service/
    main.py
    api/v1/
      health.py
      chat.py
    core/application.py
    models/state.py
    prompts/rag_prompt.py
    schemas/
      health.py
      chat.py
    services/
      health_service.py
      chat_service.py
      history_service.py
      retrieval_service.py
      model_service.py
      rag_workflow.py
    tools/retrieval_tool.py
    utils/citations.py
  shared/
    core/config.py
    db/mongodb.py
    db/vector_store.py
  data/
    documents/
    screenshots/
  tests/
  docs/
  scripts/
  .env.example
  Dockerfile
  docker-compose.yaml
  pyproject.toml
  requirements.txt
  requirements-chat.txt
  uv.lock
  pytest.ini
```

## Getting started

Use Python 3.11, uv, Windows with the installed Word/PowerPoint desktop apps, Docker Desktop (for containerized chat), MongoDB Atlas, Anthropic and LlamaCloud keys.

### Preserve existing indexed data

If upgrading from an existing working project, copy your working `.env` and entire `data/` directory into the extracted project root. Include screenshots and cache directories, not just the four documents. Preserve your MongoDB collection/index names, existing model, parsing tiers and screenshot base URL. Do not copy the old virtual environment. Existing file fingerprints and vector metadata remain compatible, so no re-ingestion is needed when the status endpoint reports `already_indexed`.

### New installation only

```powershell
Copy-Item .env.example .env
notepad .env
```

Fill in your actual keys locally:

```dotenv
ANTHROPIC_API_KEY=your_key
LLAMA_CLOUD_API_KEY=your_key
MONGODB_URI=mongodb+srv://your_database_user:your_encoded_password@your_cluster...
```

Set the Atlas database user's permissions and IP allowlist, and keep your .env private. Only ingest approved documents; the document contents are sent to external AI providers where required. The bundled revenue and investment numbers are fictional sample data, not actual company finances.

### Install and test

```powershell
uv sync --python 3.11 --locked
uv run pytest -v
```

The first embedding request can download the public BGE model. Use the same embedding model and dimensions for both services; changing the embedding model would make existing vectors incompatible.

## 1. Ingestion service (Windows, port 8001)

```powershell
uv run uvicorn ingestion_service.main:app --host 127.0.0.1 --port 8001 --workers 1
```

Swagger: http://localhost:8001/docs. Only `GET /health` and `POST /retrieve` appear. The four management endpoints remain accessible through direct HTTP requests; removing them from OpenAPI does not secure them. Keep this local API bound to localhost.

| Endpoint | Purpose | Swagger |
|---|---|---|
| GET /health | Atlas connectivity and key presence | Visible |
| GET /plan | List documents and routes | Hidden |
| GET /status | Verify manifests, vectors and screenshots | Hidden |
| POST /init-index | Initialize the configured vector index if absent | Hidden |
| POST /ingest | Process documents | Hidden |
| POST /retrieve | Ranked source inspection, no generation | Visible |

Open another PowerShell terminal while the server stays running:

```powershell
Invoke-RestMethod http://localhost:8001/health
Invoke-RestMethod http://localhost:8001/plan
Invoke-RestMethod http://localhost:8001/status
```

If already indexed, continue to retrieval/chat. For a new installation initialize the index and wait until queryable:

```powershell
Invoke-RestMethod -Method Post http://localhost:8001/init-index
```

Ingest all documents:

```powershell
Invoke-RestMethod -Method Post http://localhost:8001/ingest -ContentType "application/json" -Body '{}'
```

Or select files:

```powershell
$body = @{ files = @("techchefz_company_overview.pdf") } | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:8001/ingest -ContentType "application/json" -Body $body
```

Status `207` means at least one document failed; successful documents remain published. Status `409` means an ingestion/index write is already running. The API accepts exact relative filenames from the configured documents folder, not arbitrary paths.

### Concurrency

```dotenv
INGESTION_MAX_WORKERS=2
```

The worker limit accepts 1–4. Office and PDF rendering run serially on the coordinator thread. Workers classify/parse prepared images or process independent Excel files. Embedding and publication stay sequential on the coordinator, and the process has a single-writer guard. Worker-local SDK clients and a synchronized response cache prevent conflicting provider/cache operations. Existing source IDs do not depend on worker count. Keep Uvicorn at one process; the worker pool is inside the ingestion service.

### Inspect retrieved sources

Use `POST /retrieve` in Swagger:

```json
{
  "question": "What services does TechChefz Digital offer?"
}
```

The internal limit defaults to five; direct HTTP callers can override `top_k` from 1 to 20, but the field is hidden in Swagger. Retrieval returns text, similarity score and metadata, without an LLM-generated answer.

## 2. Chat service (port 8000)

### Option A: Docker Desktop

In the project root, with Docker Desktop running:

```powershell
docker compose up --build -d
docker compose logs -f chat
```

Docker builds a chat-only CPU PyTorch image, loads the Anthropic and Atlas configuration from the local .env, mounts `data/screenshots` read-only and persists the public embedding-model/tokenizer cache in a named volume. It does not need the LlamaCloud key or a Microsoft Office installation. The first build and first model download can take time. If you set an absolute DATA_DIR, ensure it is shared with Docker Desktop.

### Option B: native Windows

Use this instead of Docker when testing locally. Do not run Docker and native chat simultaneously on port 8000.

```powershell
uv run uvicorn chat_service.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Swagger: http://localhost:8000/docs.

| Endpoint | Purpose |
|---|---|
| GET /health | Atlas connection, vector count, index queryability and readiness |
| POST /chat | Grounded answer with structured citations |
| GET /history/{user_id} | Recent persisted turns, ordered oldest to newest |

`GET /health` does not call live AI APIs. Check `ready_for_retrieval: true` before asking knowledge questions.

### Ask a question

```json
{
  "user_id": "pavan",
  "message": "What services does TechChefz Digital offer?"
}
```

The response contains `user_id`, `message_id`, `answer`, `status` and `source_nodes`. Answer statuses are `answered`, `partial`, `insufficient` and `greeting`.

- A visual source contains file name, original page number, slide number for PPTX, screenshot URL and screenshot availability.
- An Excel source contains file name, sheet name, original row range, exact row data and optional header context. Its screenshot URL is null.
- Citation numbers in the answer map to the `citation_id` of returned sources. Only cited sources are returned, with contiguous citation numbers.
- Insufficient evidence produces a clear fallback instead of an unsupported answer.

### Conversation memory

```json
{
  "user_id": "pavan",
  "message": "Can you explain those services?"
}
```

The same user ID loads recent turns from Atlas. The query planner rewrites follow-ups using that history and searches the current knowledge index for supporting facts. Another user ID starts with separate history. The custom Mongo conversation store rehydrates LlamaIndex ChatMemoryBuffer with recent history and its bounded token window; all completed turns remain in MongoDB. ChatMemoryBuffer is used for its straightforward compatibility with the locked LlamaIndex version. The service writes each user/assistant pair and structured cited evidence as one atomic turn. It never edits the ingestion collections.

Inspect saved turns:

```powershell
Invoke-RestMethod http://localhost:8000/history/pavan | ConvertTo-Json -Depth 30
```

The user ID is a logical memory key, not an authenticated identity. Only use this local service with trusted users. Add authentication and authorization before any shared or public deployment.

## LangGraph workflow

```mermaid
flowchart TD
  A[START: user message and MongoDB-backed history] --> P[Claude query planner]
  P --> G{Route}
  G -->|Greeting| H[Greeting response]
  G -->|Visual| V[Visual metadata filter]
  G -->|Excel| E[Excel metadata filter]
  G -->|Mixed| M[Search both independently]
  G -->|All| U[Unified vector search]
  V --> Q[Collect source nodes]
  E --> Q
  M --> Q
  U --> Q
  Q --> R{Rewritten search empty?}
  R -->|Yes| T[One retry with original query]
  T --> S[Source assembly]
  R -->|No| S
  S --> C{Valid evidence?}
  C -->|No| F[Insufficient evidence]
  C -->|Yes| A2[Claude grounded response]
  A2 --> CV[Validate citation IDs and required source types]
  CV --> L[END]
  F --> L
  H --> L
  L --> DB[Persist turn in conversations]
```

The chat retrieval engine uses LlamaIndex NoText synthesis with an explicitly local MockLLM solely to return source nodes. It never calls an OpenAI model. Actual query planning and answer generation use Claude Haiku structured JSON requests. Mixed retrieval runs separate source-type searches so an Excel result is not displaced by visual documents. Raw rows are presented to the LLM as evidence, not screenshots; large batches are bounded for the prompt and marked incomplete when truncated. The full retrieved raw batch is preserved in the cited response. Valid citation IDs are checked in the backend; the model still requires real-world evaluation for factual accuracy.

## Shared MongoDB schema

| Collection | Writer | Purpose |
|---|---|---|
| knowledge_vectors | Ingestion | LlamaIndex nodes, 384-dimensional embeddings, source metadata |
| ingestion_manifest | Ingestion | File fingerprints, unit/vector counts and completion |
| conversations | Chat | One completed turn per record, user ID, message, answer, citations, timestamp |

The vector index defaults to `knowledge_vector_index` with cosine similarity and indexed metadata filters. See `docs/vector_index.json`. History uses a compound index on user_id, created_at and _id. No conversation writes are made by ingestion. Configuration rejects colliding collection names.

## End-to-end demonstration

Use the provided sample data and test these questions in the chat API (not the ingestion retrieval diagnostic):

| Source | Message | Expected supporting file |
|---|---|---|
| PDF | Where is TechChefz Digital headquartered and what services does it provide? | company overview |
| PPTX | What capabilities are shown in the business strategy presentation? | business strategy |
| DOCX | What workplace values and learning initiatives are described? | employee culture |
| XLSX | What is the fictional Q4 2026 revenue in the Revenue worksheet? | sample revenue, Revenue sheet |
| Mixed | What capabilities are listed in the business strategy presentation, and what is the fictional Q4 revenue in the Revenue worksheet? | PPTX visual citation and XLSX row citation |
| Unsupported | What is the CEO's private phone number? | insufficient evidence |

The fixtures contain fictional Q4 revenue of INR 150 lakh, headquarters in Noida, and presentation capabilities including AI, automation, cloud transformation, digital product engineering and analytics. These are expectations based on the sample files, not a claim that a live Claude request has succeeded. If testing mixed retrieval, verify the actual response cites both types, open the screenshot URL and compare the raw Excel cells. Test the follow-up using the same user ID, then inspect the history endpoint and conversations collection.

## Troubleshooting

- Health 503: verify Atlas cluster, public IP allowlist, correct URI, DNS and network.
- Health ready_for_retrieval false: verify the configured collection, existing embeddings and queryable vector index.
- Missing screenshot: restore the original data/screenshots folder before re-ingesting. A visual citation has screenshot_available false if its local asset is absent.
- Claude 502: check the model name, API key, balance and provider access. No raw provider error is returned.
- Concurrency/rate limits: reduce INGESTION_MAX_WORKERS to 1 and retry only failed files.
- Native COM conversion: keep Word/PowerPoint installed and the Windows user logged in.
- Docker port conflict: stop the previous native or Docker chat process; use docker compose down to stop the container.
- Chat history belongs to the chat service only. Do not delete vector/manifest/history collections to troubleshoot.

## Scope and verification

The local backend includes ingestion, concurrency, retrieval, conversational RAG, citations, MongoDB chat memory, Docker chat configuration and automated tests. The frontend and cloud deployment are outside this repository. Native Office conversion is the selected alternative to headless Linux Office conversion; the ingestion service is consequently not containerized. Screenshot storage is local, rather than cloud object storage.

Run `uv run pytest -v`, then verify the live Atlas/Claude/LlamaCloud and native Office pipeline on your machine. See `docs/verification.md` for precisely which checks were executed.
