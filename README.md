# SAR Narrative Generator with Audit Trail

A functioning prototype that generates Suspicious Activity Report (SAR) narratives with complete audit trail transparency.

## Features

- **Alert Queue**: View transaction alerts requiring SAR review
- **SAR Generation**: AI-powered (Ollama/Llama) or template-based narrative generation
- **8 Pattern Detection Rules**: Structuring, rapid movement, high volume, round amounts, cross-border, multi-source aggregation, velocity spikes, dormant reactivation
- **AML Typology Matching**: Auto-maps patterns to known money laundering typologies
- **Complete Audit Trail**: Every data access, rule evaluation, and decision is logged with reasoning
- **RAG Pipeline**: Retrieval-Augmented Generation using a curated AML/SAR knowledge base for more accurate, regulation-aware narratives
- **Human-in-the-Loop**: Edit, approve, or reject generated narratives
- **RBAC**: Role-based access (Analyst, Senior Analyst, Compliance Officer, Auditor)
- **Environment-Aware**: Configurable for on-premises, cloud, or multi-cloud
- **3 Sample Scenarios**: Pre-loaded realistic cases including the ₹50 lakh aggregation example

## How to Run

### Prerequisites
- **Python 3.10+** installed
- **(Optional) Ollama** installed for AI-powered narratives — download from https://ollama.ai

### Step 1: Install dependencies
Open a terminal in the project folder and run:
```bash
pip install -r requirements.txt
```

### Step 2 (Optional): Set up Ollama for AI narratives
If you want the LLM to generate narratives (instead of the template engine), open a **separate terminal** and run:
```bash
ollama pull llama3.1:8b
ollama serve
```
> **Note:** If you see `bind: Only one usage of each socket address` — Ollama is already running. That's fine, skip this step.
>
> If you skip Ollama entirely, the app still works — it falls back to a built-in template engine that produces complete regulatory-format SAR narratives.

### Step 3: Start the application
```bash
streamlit run app.py
```
The app opens in your browser at **http://localhost:8501**.

### Step 4: Log in
Use any of the demo credentials below to log in and start generating SARs.

### Troubleshooting
| Problem | Fix |
|---|---|
| `streamlit` not found | Run `pip install -r requirements.txt` again |
| Ollama `bind` error | Ollama is already running — ignore the error |
| Port 8501 in use | Run `streamlit run app.py --server.port 8502` |
| Blank page in browser | Wait a few seconds and refresh |

## Demo Credentials

| Username   | Password    | Role               | Permissions                    |
|-----------|-------------|--------------------|---------------------------------|
| analyst1  | analyst123  | Analyst            | Generate, Edit                  |
| senior1   | senior123   | Senior Analyst     | Generate, Edit, Approve         |
| officer1  | officer123  | Compliance Officer | Full access                     |
| auditor1  | auditor123  | Auditor            | View audit trail only           |

## Architecture

```
app.py                  # Streamlit UI
config.py               # Configuration & thresholds
database/
  db.py                 # SQLite/SQLAlchemy setup
  models.py             # Data models (Customer, Account, Transaction, Alert, SAR, AuditLog)
engine/
  analysis.py           # Rule-based pattern detection (8 rules)
  narrative.py          # Narrative generation (Ollama + template fallback)
  rag.py                # RAG pipeline (ChromaDB + sentence-transformers)
  audit.py              # Audit trail manager
knowledge_base/         # SAR/AML reference documents for RAG
  sar_regulatory_guidance.md
  aml_typologies.md
  example_sar_narratives.md
  indian_aml_regulations.md
  investigation_procedures.md
data/
  sample_data.py        # 3 pre-built scenarios with sample data
utils/
  rbac.py               # Role-based access control
```

## LLM Configuration

The system tries Ollama first (local LLM), then falls back to a structured template engine.

### Using Ollama (recommended for full AI generation):
```bash
# Install Ollama: https://ollama.ai
ollama pull llama3.1:8b   # or mistral:7b
ollama serve              # Starts on localhost:11434
```

### Template Fallback
If Ollama is not running, the system automatically uses a structured template engine that produces complete, regulatory-format SAR narratives based on the analysis results.

## RAG Pipeline

The RAG (Retrieval-Augmented Generation) pipeline enriches LLM-generated narratives by injecting relevant regulatory guidance, AML typologies, and example narratives into the prompt.

### How It Works

1. **Knowledge Base**: Curated markdown documents covering SAR regulations, AML typologies, Indian PMLA/FIU requirements, example narratives, and investigation procedures are stored in `knowledge_base/`.

2. **Indexing**: On first run, documents are split into overlapping chunks (~1000 chars), embedded using `sentence-transformers` (`all-MiniLM-L6-v2`), and stored in a local ChromaDB vector database.

3. **Retrieval**: When generating a SAR, the pipeline builds a query from the detected patterns, typologies, and case details, then retrieves the most relevant knowledge-base chunks (default: top 6).

4. **Augmentation**: Retrieved context is injected into the LLM prompt as regulatory reference material, helping the model produce more accurate, regulation-aware narratives.

### RAG Configuration

All RAG settings are configurable via environment variables or `config.py`:

| Variable | Default | Description |
|---|---|---|
| `RAG_ENABLED` | `true` | Enable/disable RAG pipeline |
| `RAG_EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence-transformers model for embeddings |
| `RAG_CHUNK_SIZE` | `1000` | Characters per chunk |
| `RAG_CHUNK_OVERLAP` | `200` | Overlap between chunks |
| `RAG_TOP_K` | `6` | Number of chunks to retrieve per query |
| `RAG_COLLECTION_NAME` | `sar_knowledge_base` | ChromaDB collection name |

### Adding Knowledge Base Documents

To expand the knowledge base, add `.md` or `.txt` files to the `knowledge_base/` directory, then click **Rebuild RAG Index** in the Settings page. The pipeline will automatically detect new or changed files and re-index.

### Dependencies

The RAG pipeline requires `chromadb` and `sentence-transformers` (included in `requirements.txt`). The embedding model (~90 MB) is downloaded automatically on first run.

## Sample Scenarios

1. **Money Laundering - Aggregation**: ₹50 lakhs from 47 sources in 7 days, then international wire transfers to UAE/Singapore
2. **Structuring**: 15 cash deposits just below reporting threshold over 3 weeks
3. **Dormant Reactivation**: Account inactive 1 year, suddenly receives ₹50 lakhs from offshore entities (BVI, Hong Kong)
