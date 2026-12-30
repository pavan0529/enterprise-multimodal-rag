# Verification

## Automated tests

All 54 automated tests passed in a Linux Python 3.12 test environment. The pinned LangGraph, LlamaIndex and MongoDB adapter dependencies were installed with the exported lock constraints. The test environment included CPU PyTorch rather than GPU wheels. See test-output.txt for the test names and execution result (local absolute paths shortened).

Coverage includes:
- Existing source fingerprints, exact Excel cells and preserved visual page numbers.
- Native ingestion routing and document-level thread pool behavior, ordered publication, repeated-file skips, failure isolation, cache synchronization and worker-local clients.
- FastAPI request contracts and minimal ingestion Swagger.
- Actual LlamaIndex MongoDB adapter serialization and filtered source-node query engines against in-memory MongoDB doubles.
- Actual LangGraph routing, mixed-source responses, bounded retry, no-evidence fallback and citation numbering validation.
- Persisted chat turns, LlamaIndex bounded memory, follow-up queries, user isolation and history API.
- Error sanitization, local-origin enforcement and same-user concurrent request protection.
- End-to-end offline PDF and XLSX ingestion into shared vector collections, chat retrieval with mixed sources, exact Q4 sample raw cells, visual asset path and persisted history. The integration test uses mocked provider responses, in-memory Atlas and mock embeddings; it does not claim a live LLM generated factual answers.

## Real local embedding verification

BAAI/bge-small-en-v1.5 was downloaded and loaded using CPU PyTorch 2.16.0+cpu. Both a document and query embedding were verified to have 384 dimensions and approximately unit L2 norm. The verification was repeated using the cached model with offline mode enabled. No paid AI inference call was made.

## Integration evidence and remaining live checks

Previous native Windows ingestion evidence for the four TechChefz fixtures showed all four completed with six document units and six vectors. The sample documents and document fingerprint profile have been preserved. The current version includes concurrency but was not run against the user's live Atlas or Office applications. No user credentials were accessed and no live database records were changed.

| Requirement | Implementation and status |
|---|---|
| Two independent services | Verified package boundaries; shared database contracts |
| Visual conversion and classification | Native pywin32, PyMuPDF, Claude adapter; offline regression tests |
| Excel without screenshots | Exact openpyxl rows plus LlamaParse; verified offline |
| Unified Atlas vector index | LlamaIndex adapter, 384-dimensional BGE; verified with driver double |
| Document concurrency | Five offline concurrency tests passed |
| Agentic chat and routing | LangGraph and Claude structured output; mocked provider tests passed |
| History | Separate conversations collection with bounded LlamaIndex memory; persistence tests passed |
| Hybrid source citations | Visual paths and Excel raw rows verified in real adapter integration with mocks |
| Local Docker | Chat-only Dockerfile, CPU dependency resolution and Compose static checks passed; Docker daemon unavailable for container build/run |
| Live user verification | Atlas connectivity, Claude/LlamaCloud key/credits, Office COM and live mixed prompts must be tested on the configured Windows machine |

The local backend scope uses native Office conversion instead of headless Linux Office, local screenshot files instead of cloud object storage, and does not include a frontend or cloud deployment. It is not a public authenticated production service. The code validates citation references and requires evidence but LLM factual accuracy still needs live evaluation. The synthetic revenue figures are illustrative only.
