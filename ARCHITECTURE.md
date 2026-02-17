# SAR Narrative Generator — Architecture Overview

## 1. Project Summary

The **SAR Narrative Generator** is a prototype application that automates the creation of Suspicious Activity Reports (SARs) for financial institutions. It combines rule-based transaction analysis, a RAG (Retrieval-Augmented Generation) pipeline, and LLM-powered narrative generation to produce regulatory-compliant SAR narratives with a full audit trail.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Streamlit Web UI                             │
│                          (app.py)                                   │
│   ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐ │
│   │ Generate  │ │  Review  │ │  Audit   │ │ Settings │ │  Login  │ │
│   │   SAR    │ │ & Approve│ │  Trail   │ │  & RAG   │ │  (RBAC) │ │
│   └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬────┘ │
└────────┼────────────┼────────────┼────────────┼────────────┼───────┘
         │            │            │            │            │
    ┌────▼────────────▼────────────▼────────────▼────────────▼───────┐
    │                        Engine Layer                             │
    │  ┌──────────────┐ ┌──────────────┐ ┌──────────────────────┐    │
    │  │   Analysis    │ │  Narrative   │ │     Audit Trail      │    │
    │  │   Engine      │ │  Generator   │ │     Manager          │    │
    │  │ (analysis.py) │ │(narrative.py)│ │   (audit.py)         │    │
    │  └──────┬───────┘ └──────┬───────┘ └──────────┬───────────┘    │
    │         │                │                    │                 │
    │         │         ┌──────▼───────┐            │                │
    │         │         │ RAG Pipeline │            │                │
    │         │         │  (rag.py)    │            │                │
    │         │         └──────┬───────┘            │                │
    └─────────┼────────────────┼────────────────────┼────────────────┘
              │                │                    │
    ┌─────────▼────────────────▼────────────────────▼────────────────┐
    │                      Data Layer                                 │
    │  ┌──────────────┐ ┌──────────────┐ ┌────────────────────────┐  │
    │  │   SQLite DB   │ │  ChromaDB    │ │   Knowledge Base       │  │
    │  │ (SQLAlchemy)  │ │ (Vector Store│ │   (Markdown docs)      │  │
    │  │              │ │  Embeddings) │ │                        │  │
    │  └──────────────┘ └──────────────┘ └────────────────────────┘  │
    └────────────────────────────────────────────────────────────────┘
              │
    ┌─────────▼──────────────────────────────────────────────────────┐
    │                     External Services                           │
    │  ┌──────────────────────────────────────────────────────────┐  │
    │  │   Ollama (Local LLM — llama3.1:8b)                       │  │
    │  │   Runs on localhost:11434                                 │  │
    │  └──────────────────────────────────────────────────────────┘  │
    └────────────────────────────────────────────────────────────────┘
```

---

## 3. Technology Stack

| Layer              | Technology                          | Purpose                                       |
|--------------------|-------------------------------------|-----------------------------------------------|
| **Frontend/UI**    | Streamlit 1.41+                     | Interactive web UI, forms, data display        |
| **Backend**        | Python 3.13                         | Application logic, orchestration               |
| **LLM**           | Ollama (llama3.1:8b)                | Local LLM for narrative text generation        |
| **RAG - Vectors**  | ChromaDB                            | Persistent vector store for document embeddings|
| **RAG - Embeddings** | sentence-transformers (all-MiniLM-L6-v2) | Converts text chunks into dense vectors  |
| **Database**       | SQLite + SQLAlchemy 2.0             | Persistent storage for all entities            |
| **Auth**           | bcrypt                              | Password hashing for RBAC                      |
| **Visualization**  | Plotly + Pandas                     | Charts and data tables in the UI               |
| **HTTP Client**    | Requests                            | Communication with Ollama API                  |

---

## 4. Directory Structure

```
SAR-Narrative-Prototype/
│
├── app.py                    # Streamlit application entry point (all pages/UI)
├── config.py                 # Centralized configuration (env-configurable)
├── requirements.txt          # Python dependencies
│
├── engine/                   # Core business logic
│   ├── analysis.py           # Rule-based suspicious pattern detection (8 rules)
│   ├── narrative.py          # LLM prompt building + Ollama/template generation
│   ├── rag.py                # RAG pipeline (chunking, embedding, retrieval)
│   └── audit.py              # Audit trail manager (logs every action to DB)
│
├── database/                 # Data persistence layer
│   ├── db.py                 # SQLAlchemy engine, session factory, init_db()
│   └── models.py             # ORM models (User, Customer, Account, Transaction,
│                             #              Alert, SARReport, AuditLog)
│
├── data/                     # Sample/seed data
│   └── sample_data.py        # 3 synthetic scenarios for demo/testing
│
├── utils/                    # Utilities
│   └── rbac.py               # Role-based access control, user management
│
├── knowledge_base/           # RAG knowledge base documents
│   ├── sar_regulatory_guidance.md
│   ├── aml_typologies.md
│   ├── example_sar_narratives.md
│   ├── indian_aml_regulations.md
│   └── investigation_procedures.md
│
├── .chroma_db/               # ChromaDB persistent storage (auto-generated)
└── sar_generator.db          # SQLite database (auto-generated)
```

---

## 5. Component Deep Dive

### 5.1 Streamlit UI (`app.py`)

The single-page Streamlit app manages all user interaction through a sidebar navigation:

- **Login Page** — bcrypt-authenticated login with role-based session
- **Generate SAR** — Select a scenario/alert → run analysis → generate narrative
- **Review & Approve** — View, edit, approve, or reject generated SARs (role-gated)
- **Audit Trail** — Searchable log of every action (data access, analysis, generation, edits)
- **Settings** — RAG pipeline status/controls, Ollama connection test, DB stats

### 5.2 Analysis Engine (`engine/analysis.py`)

A rule-based pattern detection engine that evaluates transactions against **8 detection rules**:

| # | Rule                      | What It Detects                                          |
|---|---------------------------|----------------------------------------------------------|
| 1 | Structuring               | Amounts just below the ₹10L reporting threshold          |
| 2 | Rapid Movement            | Funds received and moved out within 24 hours             |
| 3 | High Volume               | Unusually high transaction count in a period              |
| 4 | Round Amounts             | Suspiciously round transaction amounts                    |
| 5 | Cross-Border              | International transfers, especially to high-risk countries|
| 6 | Multiple Sources          | Funds aggregated from many different senders              |
| 7 | Velocity Spike            | Transaction volume ≥ 3× the customer's normal pattern    |
| 8 | Dormant Reactivation      | Inactive account (180+ days) suddenly becomes active      |

Each rule evaluation is logged to the audit trail with reasoning and matched data points. The engine also performs customer risk assessment and AML typology matching.

### 5.3 Narrative Generator (`engine/narrative.py`)

Generates SAR narratives using a **two-tier approach**:

1. **Primary — Ollama LLM** (`llama3.1:8b`): Sends a structured prompt (system prompt + case data + RAG context) to a locally-hosted Ollama instance. The system prompt enforces unbiased, factual, regulatory-compliant language.

2. **Fallback — Template Engine**: If Ollama is unavailable, a deterministic template fills in the SAR structure using the analysis results directly. This guarantees the app always produces output.

**Prompt structure** (when RAG is active):
```
[System Prompt] → Compliance analyst persona, bias guardrails
[RAG Context]   → Relevant regulatory/typology references from knowledge base
[Case Data]     → Customer profile, transactions, analysis results, alert details
```

### 5.4 RAG Pipeline (`engine/rag.py`)

The Retrieval-Augmented Generation pipeline enriches LLM prompts with domain-specific knowledge:

```
Knowledge Base (.md files)
        │
        ▼
  ┌─────────────┐
  │  Load & Chunk │ ← Splits on markdown headings, ~1000 char chunks, 200 char overlap
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │   Embed      │ ← all-MiniLM-L6-v2 (384-dim vectors)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │  ChromaDB    │ ← Persistent cosine-similarity vector store
  │  Store       │
  └──────┬──────┘
         │  At query time:
         ▼
  ┌─────────────┐
  │  Retrieve    │ ← Multi-query strategy: case context + per-pattern queries
  └──────┬──────┘
         ▼
  Formatted context injected into LLM prompt
```

**Key design decisions:**
- **Lazy initialization** — The embedding model and index are loaded on first use, not at startup
- **File-hash change detection** — Rebuilds only when knowledge base files change
- **Multi-angle retrieval** — Queries from both overall case context and each detected pattern
- **Graceful degradation** — If dependencies are missing, RAG is silently disabled

### 5.5 Audit Trail (`engine/audit.py`)

Every action in the system is logged to the `audit_logs` table:

- **Data access** — Which fields of which records were accessed, and why
- **Rule evaluation** — Which rules matched, which didn't, with reasoning
- **RAG retrieval** — How many chunks were retrieved, context length
- **Generation** — Model used, method (LLM/template), narrative length
- **Edits & Approvals** — Who changed what, with before/after diffs

Each entry includes a `session_id` to correlate all actions within a single SAR generation workflow.

### 5.6 Database Models (`database/models.py`)

Seven SQLAlchemy ORM models on SQLite:

| Model         | Purpose                                            |
|---------------|----------------------------------------------------|
| `User`        | Authentication and RBAC (analyst, senior, officer)  |
| `Customer`    | KYC data, risk rating, PEP status                   |
| `Account`     | Bank accounts linked to customers                   |
| `Transaction` | Individual financial transactions                   |
| `Alert`       | System-generated alerts tied to customers            |
| `SARReport`   | Generated SAR narratives with status workflow        |
| `AuditLog`    | Immutable audit trail entries                        |

### 5.7 RBAC (`utils/rbac.py`)

Four roles with distinct permissions:

| Role                | Generate | Edit | Approve | Audit | Manage Users |
|---------------------|----------|------|---------|-------|--------------|
| `analyst`           | ✅       | ✅   | ❌      | ✅    | ❌           |
| `senior_analyst`    | ✅       | ✅   | ✅      | ✅    | ❌           |
| `compliance_officer`| ✅       | ✅   | ✅      | ✅    | ✅           |
| `auditor`           | ❌       | ❌   | ❌      | ✅    | ❌           |

---

## 6. Data Flow — SAR Generation

```
User selects alert/scenario
        │
        ▼
┌───────────────────┐
│  Load case data    │  Customer, accounts, transactions, alert
│  from SQLite       │  (logged to audit trail)
└────────┬──────────┘
         ▼
┌───────────────────┐
│  Analysis Engine   │  Run 8 detection rules
│  (rule-based)      │  → patterns, risk factors, typologies
└────────┬──────────┘  (each rule logged to audit trail)
         ▼
┌───────────────────┐
│  RAG Retrieval     │  Query ChromaDB with case context
│  (if enabled)      │  → regulatory/typology reference chunks
└────────┬──────────┘  (logged to audit trail)
         ▼
┌───────────────────┐
│  Build LLM Prompt  │  System prompt + RAG context + case data
└────────┬──────────┘
         ▼
┌───────────────────┐
│  Generate          │  Ollama LLM  ──or──  Template fallback
│  Narrative         │
└────────┬──────────┘  (logged to audit trail)
         ▼
┌───────────────────┐
│  Store SAR Report  │  Save to sar_reports table (status: Draft)
│  in SQLite         │
└────────┬──────────┘
         ▼
   Display to user with RAG status alert
```

---

## 7. Configuration (`config.py`)

All settings are environment-variable configurable:

| Variable                 | Default                  | Description                          |
|--------------------------|--------------------------|--------------------------------------|
| `OLLAMA_BASE_URL`        | `http://localhost:11434` | Ollama API endpoint                  |
| `OLLAMA_MODEL`           | `llama3.1:8b`            | LLM model name                       |
| `RAG_ENABLED`            | `true`                   | Enable/disable RAG pipeline          |
| `RAG_EMBEDDING_MODEL`    | `all-MiniLM-L6-v2`      | Sentence-transformer model           |
| `RAG_CHUNK_SIZE`         | `1000`                   | Characters per chunk                 |
| `RAG_CHUNK_OVERLAP`      | `200`                    | Overlap between chunks               |
| `RAG_TOP_K`              | `6`                      | Chunks retrieved per query           |
| `DATABASE_URL`           | `sqlite:///sar_generator.db` | Database connection string       |
| `REPORTING_THRESHOLD`    | `1000000` (₹10L)         | Regulatory reporting threshold       |

---

## 8. Hosting Environment Support

The system is designed to be deployment-aware with four pre-configured hosting profiles:

- **On-Premises** — No external API calls; fully local processing
- **AWS Cloud** — AWS KMS encryption, configurable region
- **Azure Cloud** — Azure AD integration, encrypted at rest
- **Multi-Cloud** — Cross-cloud sync with additional encryption

The hosting environment context is injected into the LLM system prompt to ensure generated narratives respect data residency and infrastructure constraints.

---

## 9. How to Run

```bash
# Install dependencies (global Python)
pip install -r requirements.txt

# Start Ollama (separate terminal) — optional, template fallback exists
ollama serve
ollama pull llama3.1:8b

# Run the application
python3 -m streamlit run app.py
```

The app auto-initializes the database and seeds sample data on first run. The RAG index builds lazily on first SAR generation.
