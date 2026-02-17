"""
Configuration for SAR Narrative Generator.
"""
import os

# --- LLM Configuration ---
# Ollama settings (primary)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")  # or mistral:7b

# Fallback: set to True to use template-based generation when Ollama is unavailable
USE_TEMPLATE_FALLBACK = True

# --- RAG Configuration ---
RAG_ENABLED = os.getenv("RAG_ENABLED", "true").lower() in ("true", "1", "yes")
RAG_KNOWLEDGE_BASE_DIR = os.getenv(
    "RAG_KNOWLEDGE_BASE_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base"),
)
RAG_CHROMA_PERSIST_DIR = os.getenv(
    "RAG_CHROMA_PERSIST_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chroma_db"),
)
RAG_COLLECTION_NAME = os.getenv("RAG_COLLECTION_NAME", "sar_knowledge_base")
RAG_EMBEDDING_MODEL = os.getenv("RAG_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
RAG_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "1000"))
RAG_CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "200"))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "6"))

# --- Database ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///sar_generator.db")

# --- Application ---
APP_TITLE = "SAR Narrative Generator"
APP_VERSION = "1.0.0-prototype"

# --- Regulatory ---
CURRENCY_SYMBOL = "₹"
REPORTING_THRESHOLD = 1000000  # 10 lakhs
HIGH_RISK_THRESHOLD = 5000000  # 50 lakhs

# --- RBAC Roles ---
ROLES = {
    "analyst": {
        "can_generate": True,
        "can_edit": True,
        "can_approve": False,
        "can_view_audit": True,
        "can_manage_users": False,
    },
    "senior_analyst": {
        "can_generate": True,
        "can_edit": True,
        "can_approve": True,
        "can_view_audit": True,
        "can_manage_users": False,
    },
    "compliance_officer": {
        "can_generate": True,
        "can_edit": True,
        "can_approve": True,
        "can_view_audit": True,
        "can_manage_users": True,
    },
    "auditor": {
        "can_generate": False,
        "can_edit": False,
        "can_approve": False,
        "can_view_audit": True,
        "can_manage_users": False,
    },
}

# --- Hosting Environment ---
HOSTING_ENVIRONMENTS = {
    "on-premises": {
        "description": "On-premises data center",
        "data_residency": "Local jurisdiction only",
        "constraints": "No external API calls; all processing local",
    },
    "cloud-aws": {
        "description": "AWS Cloud",
        "data_residency": "Configurable per region",
        "constraints": "Data encrypted in transit and at rest via AWS KMS",
    },
    "cloud-azure": {
        "description": "Microsoft Azure",
        "data_residency": "Configurable per region",
        "constraints": "Data encrypted; Azure AD for auth",
    },
    "multi-cloud": {
        "description": "Multi-cloud deployment",
        "data_residency": "Depends on primary region",
        "constraints": "Cross-cloud data sync requires additional encryption",
    },
}

# --- Suspicious Pattern Thresholds ---
PATTERN_THRESHOLDS = {
    "structuring_threshold": 950000,       # Just below reporting threshold
    "rapid_movement_hours": 24,            # Funds moved within X hours
    "high_volume_count": 10,               # Unusual number of transactions
    "round_amount_tolerance": 0.01,        # % tolerance for round amounts
    "dormant_account_days": 180,           # Days of inactivity before flagged
    "cross_border_flag": True,             # Flag international transfers
    "velocity_spike_multiplier": 3.0,      # X times normal volume
    "multiple_sources_threshold": 5,       # Funds from many sources
}
