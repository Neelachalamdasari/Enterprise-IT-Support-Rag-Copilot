# ResolveAI — Self-Correcting Enterprise IT Support Copilot

**ResolveAI** is a full-stack Agentic RAG application built with **LangGraph, FastAPI, Pinecone, Groq, Hugging Face, and Tavily**. It resolves internal IT support queries using private company documentation first, grades retrieved evidence with strict schema enforcement before answering, and falls back to live web search with bounded query rewriting when internal knowledge is insufficient.

<!-- Uncomment once docs/screenshot.png is saved
![ResolveAI Web Interface](docs/screenshot.png)
-->

---

## Architecture & Workflow

Unlike linear RAG pipelines (`Retrieve -> Generate`), ResolveAI runs a **10-node stateful LangGraph workflow** with conditional branching to evaluate retrieval quality and dynamically control execution:

```mermaid
flowchart TD
    A[User Question] --> B{Route Question}
    B -->|Greeting / General| C[Direct Answer]
    B -->|IT / Policy Query| D[Retrieve Private KB - Pinecone]
    D --> E{Grade KB Evidence}
    E -->|Good| F[Generate Grounded KB Answer]
    E -->|Weak| G[Web Fallback - Tavily Search]
    G --> H{Grade Web Evidence}
    H -->|Good| I[Generate Web Answer + Warning]
    H -->|Weak & Retries < Max| J[Rewrite Query]
    J --> D
    H -->|Weak & Max Retries Reached| K[Insufficient Evidence Escalation]
```

### Key Engineering Decisions

- **Private-First Grounding:** Internal policies (VPN setup, password resets, MFA rules, service-desk runbooks) are queried first. Public web search only executes when the LLM grader scores internal evidence as `weak`.
- **Strict Schema Enforcement:** Routing and evidence-grading nodes use Groq's `json_schema` strict structured outputs (`strict=True`), resolving the JSON parsing failures observed under `json_mode` where models attempted to answer instead of grade.
- **Bounded Self-Correction:** A `max_retries=1` guard on query rewriting prevents infinite retry loops and bounds tail latency.
- **Low-Latency, Cost-Efficient Stack:** Pairs fast open-weight inference on **Groq** (`openai/gpt-oss-20b`) with local 384-dimensional **Hugging Face** embeddings (`sentence-transformers/all-MiniLM-L6-v2`) indexed in **Pinecone**, avoiding external embedding API calls.
- **Auditability & Transparency:** Every query, routing decision, and final source is logged to **SQLite** (`data/audit.db`) and displayed live in the UI's **Agent Trace** panel with clickable citations.
- **Self-Service Knowledge Ingestion:** Authorized staff can upload `.pdf`, `.docx`, `.md`, or `.txt` files directly from the web interface via an API-key-protected endpoint (`X-Admin-Key`).

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Agent Orchestration | LangGraph | 10-node stateful workflow with conditional routing & retry guards |
| LLM Inference | Groq (`openai/gpt-oss-20b`) | Routing, strict-schema evidence grading, query rewriting, generation |
| Embeddings | Hugging Face (`all-MiniLM-L6-v2`) | Local 384-dimensional vector embeddings |
| Vector Database | Pinecone | Namespaced private enterprise knowledge base (`top_k=4`) |
| External Search | Tavily Search API | Live web fallback (`max_results=5`) when private KB evidence is weak |
| Backend API | FastAPI + Uvicorn + Pydantic | REST endpoints, request validation, multipart file ingestion |
| Audit Storage | SQLite | Query, source, and LangGraph trace logging |
| Frontend | HTML, CSS, Vanilla JavaScript | Light/Dark UI, live trace viewer, copyable answers, admin upload modal |

---

## Project Structure

```text
Enterprise-IT-Support-Rag-Copilot/
├── app/
│   ├── api/
│   │   └── routes.py              # /api/health, /api/chat, /api/ingest
│   ├── core/
│   │   ├── config.py              # Pydantic settings & .env loader
│   │   └── logging.py             # Application logging setup
│   ├── rag/
│   │   ├── state.py               # LangGraph AgentState & Pydantic schemas
│   │   ├── vectorstore.py         # Local Hugging Face embeddings + Pinecone
│   │   └── workflow.py            # Compiled 10-node Agentic RAG graph
│   ├── services/
│   │   ├── audit.py               # SQLite query & trace logger
│   │   └── ingestion.py           # PDF/DOCX/MD/TXT loader & recursive chunker
│   └── main.py                    # FastAPI app, static files & template routes
├── data/
│   └── sample_kb/
│       ├── company_it_handbook.md
│       └── service_desk_runbook.md
├── static/
│   ├── css/style.css              # Light/Dark responsive theme styles
│   └── js/app.js                  # Chat, live trace, copy & upload modal logic
├── templates/
│   └── index.html                 # Web interface
├── eval.py                        # 50-query checkpointed routing & latency benchmark
├── eval_results.jsonl             # Query-by-query benchmark output & traces
├── ingest_sample_kb.py            # Batch ingestion script for sample KB docs
├── requirements.txt
└── run.py                         # Uvicorn server launcher (port 8080)
```

---

## Quickstart

### 1. Clone & Install Dependencies

```bash
git clone [https://github.com/](https://github.com/)<your-username>/<your-repo-name>.git
cd <your-repo-name>
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the project root:

```env
# Groq LLM credentials
GROQ_API_KEY="gsk_your_groq_api_key_here"
GROQ_MODEL=openai/gpt-oss-20b

# Tavily Web Search Fallback
TAVILY_API_KEY="tvly-your_tavily_api_key_here"

# Pinecone Vector Database
PINECONE_API_KEY="pcsk_your_pinecone_api_key_here"
PINECONE_INDEX_NAME=fde-it-support-rag
PINECONE_NAMESPACE=company-it-kb

# Local Embeddings (384-dim)
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Admin Ingestion Endpoint Protection
ADMIN_API_KEY="change-me"
APP_ENV=development
```

| Variable | Description | Required |
|---|---|---|
| `GROQ_API_KEY` | Groq API key (`gsk_...`) used by `ChatGroq` | Yes |
| `GROQ_MODEL` | Groq model ID (default: `openai/gpt-oss-20b`) | Optional |
| `TAVILY_API_KEY` | Tavily API key (`tvly-...`) for web fallback | Yes |
| `PINECONE_API_KEY` | Pinecone API key (`pcsk_...`) | Yes |
| `PINECONE_INDEX_NAME` | Target Pinecone index (default: `fde-it-support-rag`) | Optional |
| `PINECONE_NAMESPACE` | Pinecone namespace (default: `company-it-kb`) | Optional |
| `EMBEDDING_MODEL` | Hugging Face embedding model (default: `sentence-transformers/all-MiniLM-L6-v2`) | Optional |
| `ADMIN_API_KEY` | Secret key for `X-Admin-Key` header on `/api/ingest` | Optional |

### 3. Index Sample Knowledge Base

```bash
python ingest_sample_kb.py
```

### 4. Run the Application

```bash
python run.py
```

- **Web UI:** `http://127.0.0.1:8080`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8080/docs`

---

## Evaluation Benchmark

Reproducible via the checkpointed, resumable `python eval.py` script across **50 test queries** exercising all 10 LangGraph nodes and all 4 terminal paths (measured after one-time embedding model warm-up):

| Query Path | Queries Tested | Source Accuracy | Avg Batch Latency | Notes |
|---|---|---|---|---|
| **Private KB (`private_kb`)** | 20 | 100.0% (20/20) | 10.24s | 2.31s–4.78s unthrottled warm latency (~3.13s avg on #1–#4, #10–#13) |
| **Web Fallback (`web_search`)** | 15 | 100.0% (15/15) | 27.13s | Graded weak KB evidence and fell back to Tavily search |
| **Direct Chat (`direct`)** | 10 | 100.0% (10/10) | 1.61s | 0.98s–2.72s range; bypassed Pinecone and Tavily |
| **Out-of-Scope (`insufficient_evidence`)** | 5 | 100.0% (5/5) | 42.12s | All 5 triggered `rewrite_query` retry before safe escalation |
| **Overall** | **50** | **100.0% (50/50)** | **16.77s** (median **15.73s**) | **5/50 query rewrites**; 0 schema parsing errors (`json_schema` strict mode) |

> *Evaluation note: This is a curated 50-query suite testing clear policy lookups, external vendor troubleshooting, casual chat, and unanswerable internal questions. Higher batch averages on multi-hop paths reflect Groq free-tier rate-limit pacing/backoff (10 RPM / 100 RPD / 8K TPM as of Dec 2026); the run completed across 3 daily quota windows via `eval_results.jsonl` checkpointing.*

---

## API Reference

### `GET /api/health`
Returns service health status and application name.

### `POST /api/chat`
Runs the compiled LangGraph workflow and logs the result to SQLite.

**Request:**
```json
{
  "question": "How do I connect to the company VPN?"
}
```

**Response:**
```json
{
  "answer": "Based on the company's private knowledge base...",
  "source_used": "private_kb",
  "trace": [
    "Router → KB",
    "Private KB retrieval → 4 chunks",
    "KB evidence grade → GOOD",
    "Answer generation → PRIVATE KB"
  ],
  "citations": [
    {
      "title": "company_it_handbook.md",
      "url": "",
      "type": "private_kb"
    }
  ],
  "rewritten_query": "How do I connect to the company VPN?"
}
```

### `POST /api/ingest`
Uploads, parses, chunks (`900` chars / `120` overlap), embeds, and indexes a document into Pinecone.

- **Header:** `X-Admin-Key: <ADMIN_API_KEY>`
- **Form Field:** `file` (`.pdf`, `.docx`, `.md`, or `.txt`)