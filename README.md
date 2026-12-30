# Enterprise Multimodal RAG

Search PDF, PowerPoint, Word and Excel files through a conversational API. Each supported answer includes citations that let you check the original page, slide or spreadsheet rows.

For example, ask **“What capabilities are listed in the business strategy presentation, and what was the fictional Q4 revenue in the Revenue worksheet?”** The response can cite a slide for the capabilities and return the original spreadsheet cells for the revenue figure.

[Quick start](#quick-start) · [API reference](#api-reference) · [Project structure](#project-structure) · [Testing](#testing) · [Troubleshooting](#troubleshooting)

## Services

| Service | Responsibility | Local Swagger UI |
| --- | --- | --- |
| Ingestion | Processes files, generates embeddings and publishes searchable content to MongoDB Atlas | [Port 8001](http://localhost:8001/docs) |
| Chat | Answers questions, returns source references and stores conversation history | [Port 8000](http://localhost:8000/docs) |

The services run independently. Once documents are indexed, you can stop ingestion and continue using chat. Both services use the same Atlas vector index. Chat also needs read access to the local screenshots for visual citations.

### Document support

| Input | Processing | Evidence returned |
| --- | --- | --- |
| PDF | Render pages with PyMuPDF and parse useful pages | Original page number and screenshot link |
| PowerPoint (.pptx) | Export slides to PDF using desktop PowerPoint | Slide number and screenshot link |
| Word (.docx) | Export pages to PDF using desktop Word | Rendered page number and screenshot link |
| Excel (.xlsx) | Read cells with openpyxl and parse worksheet batches | Sheet name, row range and original cell values |

Claude Haiku selects useful visual pages. LlamaParse extracts searchable Markdown, and LlamaIndex splits it into chunks. The local BGE model generates 384-dimensional embeddings for both documents and questions. Chat uses LangGraph to select relevant sources and Claude Haiku to generate answers from the retrieved evidence.

## Quick start

The commands below use Windows PowerShell from the repository root. If you already have a working index, preserve your original `.env` and `data/` directory, including screenshots. You can go directly to [Start chat](#3-start-chat) when the existing configuration and assets are in place.

### 1. Configure the project

You need Python 3.11, uv, a MongoDB Atlas cluster with Vector Search, and Anthropic and LlamaCloud API access. Word and PowerPoint conversion requires Windows with the corresponding desktop apps installed. Docker Desktop is optional for chat.

```powershell
git clone https://github.com/pavan0529/enterprise-multimodal-rag.git
Set-Location enterprise-multimodal-rag
uv sync --python 3.11 --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If you already have the repository, skip the first two commands. Set these values in your local `.env` using the supplied [configuration template](.env.example).

| Variable | Purpose |
| --- | --- |
| `MONGODB_URI` | Atlas connection string for both services |
| `ANTHROPIC_API_KEY` | Visual page classification, question routing and answer generation |
| `LLAMA_CLOUD_API_KEY` | LlamaParse document processing during ingestion |

Allow your current IP address in Atlas and grant the database user the required collection and search-index permissions. Keep credentials out of Git. Only ingest documents approved for processing by the configured providers. API calls may incur charges.

### 2. Index documents

Place supported files in [data/documents/](data/documents/). Four TechChefz sample files are included. The financial figures are fictional.

Start the ingestion service in a PowerShell terminal.

```powershell
uv run uvicorn ingestion_service.main:app --host 127.0.0.1 --port 8001 --workers 1
```

In a second terminal, inspect the available files and initialize the vector index.

```powershell
$ingestion = "http://127.0.0.1:8001"
Invoke-RestMethod "$ingestion/health"
Invoke-RestMethod "$ingestion/plan"
Invoke-RestMethod -Method Post "$ingestion/init-index"
```

If the index reports `queryable: false`, wait for Atlas to finish building it and repeat the last command. Once it reports `true`, run ingestion and check each file.

```powershell
Invoke-RestMethod -Method Post "$ingestion/ingest" -ContentType "application/json" -Body '{}'
Invoke-RestMethod "$ingestion/status"
```

The service skips unchanged documents when their stored vectors and required assets are present. The default `INGESTION_MAX_WORKERS=2` allows document processing to overlap while Office conversion, PDF rendering and index publication remain serialized. Keep Uvicorn at one worker.

### 3. Start chat

Choose one option. Both use port 8000.

**Docker Desktop**

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Compose mounts the screenshots directory read-only and keeps the embedding model cache in a named volume. For subsequent starts, use `docker compose up -d`. Stop the container with `docker compose down`.

**Native Python**

```powershell
uv run uvicorn chat_service.main:app --host 127.0.0.1 --port 8000 --workers 1
```

### 4. Ask a question

Open [Chat Swagger UI](http://localhost:8000/docs) or use a separate PowerShell terminal. Check that `ready_for_retrieval` is `true` before sending the question.

```powershell
$chat = "http://127.0.0.1:8000"
Invoke-RestMethod "$chat/health"

$body = @{
    user_id = "demo"
    message = "What is the fictional Q4 2026 revenue in the TechChefz Revenue worksheet?"
} | ConvertTo-Json

$result = Invoke-RestMethod -Method Post "$chat/chat" -ContentType "application/json" -Body $body
$result.answer
$result.source_nodes | ConvertTo-Json -Depth 12
```

The sample workbook records **INR 150 lakh** in row 5 of the `Revenue` sheet. Check the cited filename, sheet and row data to verify the answer. Use the same `user_id` to ask a follow-up such as “How does that compare with Q3?”

## API reference

### Chat

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check Atlas connectivity, vector count and index readiness |
| POST | `/chat` | Generate an answer with numbered citations |
| GET | `/history/{user_id}` | Read recent turns in chronological order. The optional `limit` defaults to 10 and accepts 1–50 |

A chat request requires only two fields.

```json
{
  "user_id": "demo",
  "message": "What services does TechChefz Digital offer?"
}
```

The response includes `user_id`, `message_id`, `answer`, `status` and `source_nodes`. Each citation number in the answer corresponds to a source's `citation_id`.

| Status | Meaning |
| --- | --- |
| `answered` | The service returned a cited answer |
| `partial` | The available evidence supports part of the request |
| `insufficient` | The service could not produce an answer with valid supporting citations |
| `greeting` | The service returned a conversational greeting |

Check the response status even when HTTP returns 200. Citation validation checks the references. Review the original evidence when accuracy matters.

### Ingestion

| Method | Path | Purpose | Swagger |
| --- | --- | --- | --- |
| GET | `/health` | Check Atlas access and API key presence | Visible |
| POST | `/retrieve` | Inspect ranked chunks and metadata for a question | Visible |
| GET | `/plan` | List source files and their processing routes | Hidden |
| GET | `/status` | Check stored file versions, vector counts and screenshot availability | Hidden |
| POST | `/init-index` | Create the vector index if needed and check readiness | Hidden |
| POST | `/ingest` | Process all files with `{}` or selected files with `{"files":["techchefz_company_overview.pdf"]}` | Hidden |

Use `POST /retrieve` to inspect the evidence before answer generation.

```json
{
  "question": "What services does TechChefz Digital offer?"
}
```

The four hidden routes remain callable over HTTP. Keep both services on localhost. The chat service uses `user_id` to group conversations. Shared deployments require separate authentication and access controls.

## Project structure

The two services follow the same layout. Each `main.py` creates a FastAPI application and delegates request handling to its API and service modules.

| Location | Contents |
| --- | --- |
| [ingestion_service/](ingestion_service/) | File discovery, conversion, classification, parsing and indexing |
| [chat_service/](chat_service/) | Question handling, retrieval, answer generation, citations and memory |
| [shared/](shared/) | Environment settings, database connections and vector store configuration |
| [data/documents/](data/documents/) | Sample input files |
| [tests/](tests/) | API, concurrency, retrieval and integration tests with fixtures |
| [docs/](docs/) | Atlas index definition and verification records |
| [scripts/](scripts/) | Sample document generation utilities |
| [Dockerfile](Dockerfile) and [docker-compose.yaml](docker-compose.yaml) | Chat image, local port mapping, screenshot mount and model cache |

### Key implementation files

| Task | Start here |
| --- | --- |
| Trace a file through ingestion | [ingestion_service.py](ingestion_service/services/ingestion_service.py) |
| Inspect visual and spreadsheet processing | [visual_pipeline.py](ingestion_service/services/visual_pipeline.py) · [excel_pipeline.py](ingestion_service/services/excel_pipeline.py) |
| Review chunking and index updates | [indexing_service.py](ingestion_service/services/indexing_service.py) |
| Follow a chat request | [chat.py](chat_service/api/v1/chat.py) · [chat_service.py](chat_service/services/chat_service.py) |
| Inspect vector search and citations | [retrieval_service.py](chat_service/services/retrieval_service.py) · [citations.py](chat_service/utils/citations.py) |
| Review conversation storage | [history_service.py](chat_service/services/history_service.py) |
| Change configuration defaults | [config.py](shared/core/config.py) |

## Storage and configuration

The default Atlas database is `enterprise_rag`. The [vector index definition](docs/vector_index.json) uses cosine similarity and supports source-type filtering.

| Collection | Stored data |
| --- | --- |
| `knowledge_vectors` | Text chunks, 384-dimensional vectors and citation metadata |
| `ingestion_manifest` | File fingerprints, completion status and indexed unit counts |
| `conversations` | Completed user turns, answers, timestamps and citations |

Both services must use the same embedding model and vector index. Keep `data/screenshots/` alongside the indexed documents when moving the project. Atlas stores the screenshot references, while the PNG files remain on disk.

## Testing

```powershell
uv run pytest -v
```

The automated suite covers document processing, concurrent ingestion, API validation, retrieval, citation checks and conversation history. It uses test doubles for external services. Run the following checks against your configured deployment to verify live behavior.

| Check | Expected result |
| --- | --- |
| Ask where TechChefz Digital is headquartered | Noida, India, with a reference to page 2 of the company overview |
| Ask about employee learning initiatives | Continuous learning and skill-sharing with a Word document citation |
| Ask the combined presentation and revenue question above | Both a visual source and spreadsheet rows |
| Open a visual citation link | The referenced page or slide loads |
| Query `/history/demo` after a follow-up | Both turns appear in chronological order |

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Port 8000 is occupied | Stop the existing chat process before starting the other runtime |
| Health returns 503 | Check the Atlas connection string, cluster status and IP access list |
| Retrieval is unavailable | Verify the configured collection contains vectors and the index is queryable |
| Chat returns `insufficient` | Inspect `POST /retrieve` for relevant chunks and review the selected sources |
| A screenshot link fails | Check the local screenshot path and Docker bind mount. Restore existing assets before reprocessing |
| Ingestion returns 207 | Review individual file results and retry failed files |
| Ingestion returns 409 | Wait for the current write operation to finish |

For container startup and request logs, run `docker compose logs --tail=100 chat`.
