# SAR Narrative Generator with Audit Trail

A functioning prototype that generates Suspicious Activity Report (SAR) narratives with complete audit trail transparency.

## Features

- **Alert Queue**: View transaction alerts requiring SAR review
- **SAR Generation**: AI-powered (Ollama/Llama) or template-based narrative generation
- **8 Pattern Detection Rules**: Structuring, rapid movement, high volume, round amounts, cross-border, multi-source aggregation, velocity spikes, dormant reactivation
- **AML Typology Matching**: Auto-maps patterns to known money laundering typologies
- **Complete Audit Trail**: Every data access, rule evaluation, and decision is logged with reasoning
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
  audit.py              # Audit trail manager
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

## Sample Scenarios

1. **Money Laundering - Aggregation**: ₹50 lakhs from 47 sources in 7 days, then international wire transfers to UAE/Singapore
2. **Structuring**: 15 cash deposits just below reporting threshold over 3 weeks
3. **Dormant Reactivation**: Account inactive 1 year, suddenly receives ₹50 lakhs from offshore entities (BVI, Hong Kong)
