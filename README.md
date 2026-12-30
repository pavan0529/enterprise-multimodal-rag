# Enterprise Multimodal RAG — A Conversational Assistant for Business Documents

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LlamaIndex](https://img.shields.io/badge/LlamaIndex-RAG-475569)
![MongoDB Atlas](https://img.shields.io/badge/MongoDB-Atlas-116149?logo=mongodb&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-54%20passed-brightgreen)

Enterprise Multimodal RAG is a conversational backend for asking questions about PDFs, PowerPoint presentations, Word documents and Excel workbooks. Each cited answer links a claim to its supporting page, slide or spreadsheet rows.

Two independent FastAPI services handle document ingestion and chat. The ingestion service builds a searchable knowledge base in MongoDB Atlas. The chat service retrieves relevant evidence, generates answers with Claude Haiku and saves conversation history for follow-up questions.

> **Project scope**  
> The backend runs locally with a Windows ingestion service and a chat service that runs in Docker or directly in Python. The TechChefz sample files contain fictional revenue and investment figures for testing.

## Table of contents

- [Features](#features)
- [Technology stack](#technology-stack)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [API reference](#api-reference)
- [Chatbot demonstration](#chatbot-demonstration)
- [Knowledge base and data storage](#knowledge-base-and-data-storage)
- [Testing](#testing)
- [Security and limitations](#security-and-limitations)

## Features

| Feature | Description |
| --- | --- |
| Document ingestion | Processes PDF, PPTX, DOCX and XLSX files from a local directory. |
| Visual citations | Preserves page and slide numbers with screenshots of useful content. |
| Spreadsheet citations | Returns worksheet names, row ranges and original cell values. |
| Mixed-source questions | Searches visual documents and spreadsheets separately when a question requires both. |
| Semantic search | Finds related passages using local embeddings and Atlas Vector Search. |
| Concurrent processing | Overlaps independent parsing tasks while keeping Office conversion and index publication sequential. |
| Incremental indexing | Skips unchanged files when their vectors and required screenshots are available. |
| Conversation memory | Uses recent turns from the same user to interpret follow-up questions. |
| Evidence checks | Checks citation IDs and reports partial or insufficient evidence when needed. |

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python 3.11, FastAPI, Uvicorn | Independent ingestion and chat APIs |
| Pydantic | Request validation and response schemas |
| Microsoft Office, pywin32 | Native Word and PowerPoint conversion on Windows |
| PyMuPDF, openpyxl | Page rendering and structured Excel extraction |
| LlamaCloud / LlamaParse | Markdown extraction from selected pages and spreadsheet batches |
| Anthropic Claude Haiku | Page classification, query planning and answer generation |
| LlamaIndex | Chunking, indexing, retrieval and bounded conversation memory |
| LangGraph | Query routing and a bounded retrieval retry |
| Hugging Face — `BAAI/bge-small-en-v1.5` | Local CPU embeddings with 384 dimensions |
| MongoDB Atlas, PyMongo | Vector search, document manifests and conversation storage |
| Docker Compose | Chat container, screenshot mount and model cache |
| uv, pytest | Dependency management and automated testing |

## Project structure

```text
enterprise-multimodal-rag/
├── ingestion_service/
│   ├── main.py                             # Ingestion API entry point
│   ├── api/v1/ingestion.py                 # File management and retrieval endpoints
│   ├── core/application.py                 # FastAPI setup and error handling
│   ├── models/                             # Document and knowledge unit types
│   ├── prompts/                            # Visual classification instructions
│   ├── schemas/                            # Ingestion request and response models
│   ├── services/
│   │   ├── ingestion_service.py            # Document scheduling and worker pool
│   │   ├── visual_pipeline.py              # Page preparation and filtering
│   │   ├── excel_pipeline.py               # Worksheet batches and exact row data
│   │   ├── classifier_service.py           # Claude page classification
│   │   ├── parser_service.py               # LlamaParse integration
│   │   └── indexing_service.py             # Chunking, embeddings and index updates
│   ├── tools/                              # Spreadsheet utilities
│   └── utils/                              # Office conversion, screenshots and caching
├── chat_service/
│   ├── main.py                             # Chat API entry point
│   ├── api/v1/                             # Health, chat and history endpoints
│   ├── core/application.py                 # FastAPI setup and screenshot serving
│   ├── models/                             # Query plans and conversation state
│   ├── prompts/                            # Planning and answer instructions
│   ├── schemas/                            # Chat, citation and health models
│   ├── services/
│   │   ├── chat_service.py                 # Request handling and turn persistence
│   │   ├── retrieval_service.py            # Atlas vector search and source filters
│   │   ├── model_service.py                # Claude API integration
│   │   └── history_service.py              # Conversation storage and memory
│   ├── tools/                              # Source selection and retrieval helpers
│   └── utils/citations.py                  # Evidence preparation and citation checks
├── shared/
│   ├── core/config.py                      # Environment settings and defaults
│   └── db/                                 # Atlas connection and vector store
├── data/documents/                         # Sample business documents
├── docs/                                   # Index definition and verification records
├── scripts/                                # Sample document utilities
├── tests/                                  # Automated tests and fixtures
├── .env.example                            # Configuration template
├── .gitignore                              # Local file exclusions
├── Dockerfile                              # Chat service image
├── docker-compose.yaml                     # Container settings and storage mounts
├── pyproject.toml                          # Project dependencies
├── uv.lock                                 # Locked dependency versions
├── requirements.txt                        # Exported dependency constraints
├── requirements-chat.txt                   # Chat container dependencies
├── pytest.ini                              # Test configuration
└── README.md                               # Project documentation
```

The tree highlights the main files. Package initialisers and generated runtime directories are omitted for readability.

## Getting started

### Prerequisites

- Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Windows with desktop Word and PowerPoint for Office file conversion
- MongoDB Atlas with Vector Search, database permissions and network access
- Anthropic API access for Claude Haiku and a LlamaCloud API key for document parsing
- Docker Desktop for the containerised chat option

The commands below use Windows PowerShell. If you already have a working installation, preserve your `.env` and the entire `data/` directory. You can start chat directly when your index and screenshots are available.

### 1. Clone and install

```powershell
git clone https://github.com/pavan0529/enterprise-multimodal-rag.git
Set-Location enterprise-multimodal-rag
uv sync --python 3.11 --locked
```

### 2. Configure environment variables

Create a local configuration file from [.env.example](.env.example) if one does not already exist.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set the following values locally. The chat container only requires the Atlas and Anthropic credentials.

```dotenv
MONGODB_URI=your_atlas_connection_string
ANTHROPIC_API_KEY=your_anthropic_api_key
LLAMA_CLOUD_API_KEY=your_llamacloud_api_key
```

### 3. Start the ingestion service

Place supported files in [data/documents/](data/documents/). Four TechChefz sample files are included. The financial figures are fictional.

Start the ingestion service in a PowerShell terminal.

```powershell
uv run uvicorn ingestion_service.main:app --host 127.0.0.1 --port 8001 --workers 1
```

### 4. Initialise the index and process documents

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

### 5. Start the chat service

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

### 6. Verify the services

| Service | Swagger UI | Health check |
| --- | --- | --- |
| Ingestion | [localhost:8001/docs](http://localhost:8001/docs) | [GET /health](http://localhost:8001/health) |
| Chat | [localhost:8000/docs](http://localhost:8000/docs) | [GET /health](http://localhost:8000/health) |

Check that chat health reports `ready_for_retrieval: true`. The first knowledge query may take longer while the BGE model downloads. Once indexing is complete, chat can run independently of the ingestion process.

## API reference

| Service | Method | Endpoint | Description |
| --- | --- | --- | --- |
| Chat | GET | `/health` | Checks Atlas connectivity, vector availability and index readiness. |
| Chat | POST | `/chat` | Returns a generated answer and cited sources. |
| Chat | GET | `/history/{user_id}` | Retrieves recent turns in chronological order. |
| Ingestion | GET | `/health` | Checks Atlas connectivity and the presence of API keys. |
| Ingestion | POST | `/retrieve` | Returns ranked passages, scores and source metadata. |

### POST /chat

**Request body**

```json
{
  "user_id": "demo",
  "message": "Where is TechChefz Digital headquartered?"
}
```

**Example response excerpt**

```json
{
  "user_id": "demo",
  "answer": "TechChefz Digital is headquartered in Noida, India [1].",
  "status": "answered",
  "source_nodes": [
    {
      "citation_id": 1,
      "file_name": "techchefz_company_overview.pdf",
      "source_type": "visual",
      "page_number": 2
    }
  ]
}
```

The full response includes a unique `message_id`. Match each number in the answer to a `citation_id` in `source_nodes`. Visual sources include screenshot availability and a URL. Spreadsheet sources include `sheet_name`, `row_start`, `row_end` and `row_data`.

| Status | Meaning |
| --- | --- |
| `answered` | The service returned a cited answer |
| `partial` | The available evidence supports part of the request |
| `insufficient` | The service could not produce an answer with valid supporting citations |
| `greeting` | The service returned a conversational greeting |

Check the response status even when HTTP returns 200. Citation validation checks the references. Review the original evidence when accuracy matters.

### GET /history/{user_id}

```powershell
Invoke-RestMethod "http://localhost:8000/history/demo?limit=10" | ConvertTo-Json -Depth 12
```

The default limit is 10 turns. Supported values range from 1 to 50.

### POST /retrieve

Use the ingestion API on port 8001 to inspect the passages retrieved for a question before generating an answer.

```json
{
  "question": "What services does TechChefz Digital offer?"
}
```

### Ingestion management

These routes are available through direct HTTP requests and hidden from Swagger UI.

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/plan` | Lists files and their processing routes. |
| GET | `/status` | Checks file versions, vector counts and screenshot assets. |
| POST | `/init-index` | Creates the vector index if needed and checks readiness. |
| POST | `/ingest` | Accepts `{}` for all files or `{"files":["techchefz_company_overview.pdf"]}` for a selection. |

## Chatbot demonstration

Use [POST /chat](http://localhost:8000/docs) with a consistent user ID during a conversation.

| Feature | Example message |
| --- | --- |
| PDF lookup | Where is TechChefz Digital headquartered? |
| Presentation search | What capabilities are listed on the business strategy slide? |
| Word document search | How does TechChefz encourage employee learning and teamwork? |
| Excel lookup | What is the fictional Q4 2026 revenue in the TechChefz Revenue worksheet? |
| Mixed sources | What capabilities are listed in the business strategy presentation, and what is the fictional Q4 revenue in the TechChefz workbook? |
| Insufficient evidence | What is the exact number of employees in the Noida office? |

### Multi-turn example

Send the following messages one at a time with `user_id` set to `demo`.

1. **What was the fictional Q4 revenue in the TechChefz Revenue worksheet?** The sample value is INR 150 lakh.
2. **How does that compare with Q3?** Q3 was INR 130 lakh, so Q4 was INR 20 lakh higher.
3. **Which quarter had the lowest revenue?** Q1 was the lowest at INR 100 lakh.

Inspect the citations for the workbook name and original rows. Then open [the conversation history](http://localhost:8000/history/demo) to review the saved turns.

## Knowledge base and data storage

### Sample documents

| File | Content |
| --- | --- |
| [Company overview](data/documents/techchefz_company_overview.pdf) | Headquarters, services and industries |
| [Business strategy](data/documents/techchefz_business_strategy.pptx) | Capabilities, international presence and sample revenue chart |
| [Employee culture](data/documents/techchefz_employee_culture.docx) | Workplace values, training and collaboration |
| [Sample revenue](data/documents/techchefz_sample_revenue.xlsx) | Fictional quarterly revenue and market investments |

### Retrieval settings

| Setting | Default |
| --- | --- |
| Embedding dimensions | 384 |
| Chunk size / overlap | 384 / 48 tokens |
| Ingestion retrieval limit | 5 passages |
| Chat retrieval limit | 4 passages per search |
| Conversation context | Up to 10 recent turns within a 2,000-token budget |
| Vector index | `knowledge_vector_index` |

### MongoDB collections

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

The [recorded test run](docs/test-output.txt) covered ingestion, concurrency, retrieval, citation validation, API contracts and conversation history.

| Result | Count |
| --- | ---: |
| Passed | 54 |
| Failed | 0 |

The suite uses test doubles for external providers and Atlas. The test badge reflects the recorded run. For a live check, submit a mixed-source question and verify both the screenshot link and the spreadsheet rows.

## Security and limitations

- Keep `.env`, API keys, generated screenshots and private source documents out of version control.
- Only process documents approved for external AI services. Provider requests may incur charges.
- Bind the APIs to localhost. Hidden management routes remain accessible over HTTP, and `user_id` identifies conversation history without authenticating the caller.
- Citation checks verify source references. Review the underlying evidence before relying on a generated answer.
