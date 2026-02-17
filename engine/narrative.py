"""
SAR Narrative Generator - generates regulatory-format SAR narratives.
Supports Ollama (local LLM) with template-based fallback.
"""
import datetime
import json
import requests
from typing import Dict, Any
from config import (
    OLLAMA_BASE_URL, OLLAMA_MODEL, USE_TEMPLATE_FALLBACK,
    CURRENCY_SYMBOL, HOSTING_ENVIRONMENTS, RAG_ENABLED
)
from engine.audit import AuditTrail
try:
    from engine.rag import get_rag_pipeline, RAG_DEPENDENCIES_AVAILABLE
except ImportError:
    get_rag_pipeline = None
    RAG_DEPENDENCIES_AVAILABLE = False


SYSTEM_PROMPT = """You are an expert compliance analyst specializing in writing Suspicious Activity Reports (SARs) for financial institutions. You must:

1. Be UNBIASED and NON-DISCRIMINATORY in your analysis. Do not make assumptions based on names, nationalities, religions, or demographics.
2. Focus ONLY on factual transaction patterns, behavioral indicators, and objective risk factors.
3. Write in formal regulatory language suitable for filing with financial intelligence units (FIU).
4. Structure the narrative clearly with: Subject Information, Activity Description, Suspicious Indicators, and Conclusion.
5. Reference specific transaction amounts, dates, and patterns as evidence.
6. Avoid speculation - state observable facts and let the patterns speak.
7. Use precise language - "the account received" not "he received".
8. Include relevant AML typology references where patterns match.

HOSTING ENVIRONMENT CONTEXT: {environment_context}

IMPORTANT: Your output scope is LIMITED to SAR narrative generation. Do not provide legal advice, investigative recommendations beyond the SAR scope, or opinions on guilt/innocence."""


def _build_prompt(customer: dict, transactions: list, analysis: dict,
                  alert: dict, environment: str = "on-premises",
                  rag_context: str = "") -> str:
    """Build the full prompt for the LLM, optionally augmented with RAG context."""
    env_context = HOSTING_ENVIRONMENTS.get(environment, HOSTING_ENVIRONMENTS["on-premises"])

    # Transaction summary
    credits = [t for t in transactions if t.get("transaction_type") == "Credit"]
    debits = [t for t in transactions if t.get("transaction_type") in ("Debit", "Transfer")]
    intl = [t for t in transactions if t.get("is_international")]

    txn_summary = f"""
TRANSACTION SUMMARY:
- Total transactions: {len(transactions)}
- Total credits: {len(credits)} totaling {CURRENCY_SYMBOL}{sum(t.get('amount',0) for t in credits):,.2f}
- Total debits/transfers: {len(debits)} totaling {CURRENCY_SYMBOL}{sum(t.get('amount',0) for t in debits):,.2f}
- International transfers: {len(intl)}
- Date range: {analysis.get('date_range', {}).get('start', 'N/A')} to {analysis.get('date_range', {}).get('end', 'N/A')}
- Unique counterparties (credits): {len(set(t.get('counterparty_name','') for t in credits if t.get('counterparty_name')))}
"""

    # Pattern details
    patterns_text = "\nDETECTED PATTERNS:\n"
    for p in analysis.get("patterns_detected", []):
        patterns_text += f"- {p['pattern']}: {p['description']}\n"

    # Typology matches
    typology_text = "\nMATCHED TYPOLOGIES:\n"
    for t in analysis.get("typology_matches", []):
        typology_text += f"- {t['typology']} (Confidence: {t['confidence']}): {t['description']}\n"

    # Customer risk factors
    risk_text = "\nCUSTOMER RISK FACTORS:\n"
    for r in analysis.get("customer_risk_factors", []):
        risk_text += f"- {r['factor']} (Weight: {r['weight']})\n"

    # Key transactions (top 10 by amount)
    key_txns = sorted(transactions, key=lambda x: x.get("amount", 0), reverse=True)[:10]
    key_txns_text = "\nKEY TRANSACTIONS:\n"
    for t in key_txns:
        intl_flag = " [INTERNATIONAL]" if t.get("is_international") else ""
        key_txns_text += (
            f"- {t.get('transaction_date', 'N/A')}: {t.get('transaction_type', 'N/A')} "
            f"{CURRENCY_SYMBOL}{t.get('amount', 0):,.2f} "
            f"{'from' if t.get('transaction_type')=='Credit' else 'to'} "
            f"{t.get('counterparty_name', 'Unknown')}{intl_flag}\n"
        )

    # Inject RAG context if available
    rag_block = ""
    if rag_context:
        rag_block = f"""\n{rag_context}\n
IMPORTANT: Use the regulatory references and typology descriptions above to enrich your
narrative with precise regulatory language, correct typology classifications, and
applicable reporting requirements. Cite specific regulations where relevant.\n"""

    prompt = f"""Generate a complete SAR narrative report based on the following case data.
{rag_block}
SUBJECT INFORMATION:
- Customer ID: {customer.get('customer_id', 'N/A')}
- Name: {customer.get('full_name', 'N/A')}
- Occupation: {customer.get('occupation', 'N/A')}
- Risk Rating: {customer.get('risk_rating', 'N/A')}
- KYC Status: {customer.get('kyc_status', 'N/A')}
- PEP Status: {'Yes' if customer.get('pep_status') else 'No'}
- Account opened: {customer.get('onboarding_date', 'N/A')}
- Source of funds declared: {customer.get('source_of_funds', 'N/A')}
- Expected monthly turnover: {CURRENCY_SYMBOL}{customer.get('expected_monthly_turnover', 0):,.2f}

ALERT INFORMATION:
- Alert ID: {alert.get('alert_id', 'N/A')}
- Alert Type: {alert.get('alert_type', 'N/A')}
- Severity: {alert.get('severity', 'N/A')}
- Description: {alert.get('description', 'N/A')}

{txn_summary}
{key_txns_text}
{patterns_text}
{typology_text}
{risk_text}

OVERALL RISK ASSESSMENT: {analysis.get('overall_risk', 'N/A')} (Score: {analysis.get('severity_score', 0)})

Please generate a formal SAR narrative with the following sections:
1. SUBJECT IDENTIFICATION AND ACCOUNT INFORMATION
2. DESCRIPTION OF SUSPICIOUS ACTIVITY
3. TRANSACTION ANALYSIS AND PATTERNS
4. SUSPICIOUS INDICATORS AND RISK FACTORS
5. TYPOLOGY ASSESSMENT
6. CONCLUSION AND RECOMMENDATION
"""
    return prompt


def generate_with_ollama(prompt: str, system_prompt: str) -> tuple:
    """Generate narrative using Ollama local LLM."""
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "system": system_prompt,
                "stream": False,
                "options": {
                    "temperature": 0.3,
                    "top_p": 0.9,
                    "num_predict": 4096,
                }
            },
            timeout=120,
        )
        if response.status_code == 200:
            result = response.json()
            return result.get("response", ""), OLLAMA_MODEL
        else:
            return None, None
    except Exception as e:
        return None, None


def generate_with_template(customer: dict, transactions: list,
                           analysis: dict, alert: dict) -> tuple:
    """Fallback: Generate narrative using structured template."""
    credits = [t for t in transactions if t.get("transaction_type") == "Credit"]
    debits = [t for t in transactions if t.get("transaction_type") in ("Debit", "Transfer")]
    intl = [t for t in transactions if t.get("is_international")]
    date_range = analysis.get("date_range", {})

    unique_sources = list(set(
        t.get("counterparty_name", "Unknown") for t in credits if t.get("counterparty_name")
    ))

    patterns = analysis.get("patterns_detected", [])
    typologies = analysis.get("typology_matches", [])
    risk_factors = analysis.get("customer_risk_factors", [])

    narrative = f"""SUSPICIOUS ACTIVITY REPORT (SAR)
{'='*60}
Generated: {datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')}
Alert Reference: {alert.get('alert_id', 'N/A')}

1. SUBJECT IDENTIFICATION AND ACCOUNT INFORMATION
{'-'*60}
This report pertains to suspicious activity identified in the account(s) associated with the following subject:

- Subject Name: {customer.get('full_name', 'N/A')}
- Customer ID: {customer.get('customer_id', 'N/A')}
- Occupation: {customer.get('occupation', 'N/A')}
- Date of Birth: {customer.get('date_of_birth', 'N/A')}
- Nationality: {customer.get('nationality', 'N/A')}
- Customer Risk Rating: {customer.get('risk_rating', 'N/A')}
- KYC Verification Status: {customer.get('kyc_status', 'N/A')}
- PEP Status: {'Politically Exposed Person - YES' if customer.get('pep_status') else 'No'}
- Declared Source of Funds: {customer.get('source_of_funds', 'N/A')}
- Expected Monthly Turnover: {CURRENCY_SYMBOL}{customer.get('expected_monthly_turnover', 0):,.2f}
- Account Opening Date: {customer.get('onboarding_date', 'N/A')}

2. DESCRIPTION OF SUSPICIOUS ACTIVITY
{'-'*60}
Alert Type: {alert.get('alert_type', 'N/A')}
Alert Severity: {alert.get('severity', 'N/A')}
Alert Description: {alert.get('description', 'N/A')}

During the review period from {date_range.get('start', 'N/A')[:10] if date_range.get('start') else 'N/A'} to {date_range.get('end', 'N/A')[:10] if date_range.get('end') else 'N/A'} ({date_range.get('days_span', 0)} days), the following activity was observed in the subject's account(s):

The account received a total of {len(credits)} credit transactions amounting to {CURRENCY_SYMBOL}{sum(t.get('amount', 0) for t in credits):,.2f} from {len(unique_sources)} unique sources. During the same period, {len(debits)} debit/transfer transactions totaling {CURRENCY_SYMBOL}{sum(t.get('amount', 0) for t in debits):,.2f} were initiated from the account."""

    if intl:
        countries = list(set(t.get("counterparty_country", "Unknown") for t in intl))
        narrative += f"""

Of particular note, {len(intl)} international transfer(s) were made to the following jurisdictions: {', '.join(countries)}, totaling {CURRENCY_SYMBOL}{sum(t.get('amount', 0) for t in intl):,.2f}."""

    narrative += f"""

3. TRANSACTION ANALYSIS AND PATTERNS
{'-'*60}
A detailed analysis of the transaction activity revealed the following patterns:
"""
    for i, p in enumerate(patterns, 1):
        narrative += f"""
{i}. {p['pattern']}: {p['description']}"""

    if not patterns:
        narrative += "\nNo specific automated patterns were triggered; however, the overall activity profile warrants review."

    # Key transactions
    key_txns = sorted(transactions, key=lambda x: x.get("amount", 0), reverse=True)[:5]
    narrative += f"""

Key Transactions Identified:
"""
    for t in key_txns:
        intl_flag = " (INTERNATIONAL)" if t.get("is_international") else ""
        narrative += f"""  - {str(t.get('transaction_date', 'N/A'))[:10]}: {t.get('transaction_type', 'N/A')} of {CURRENCY_SYMBOL}{t.get('amount', 0):,.2f} {'from' if t.get('transaction_type')=='Credit' else 'to'} {t.get('counterparty_name', 'Unknown')}{intl_flag}
"""

    narrative += f"""
4. SUSPICIOUS INDICATORS AND RISK FACTORS
{'-'*60}
The following risk indicators were identified during the analysis:
"""
    all_indicators = []
    for p in patterns:
        all_indicators.append(f"Transaction Pattern: {p['pattern']} - {p['description']}")
    for r in risk_factors:
        all_indicators.append(f"Customer Risk Factor: {r['factor']} (Weight: {r['weight']})")

    for i, ind in enumerate(all_indicators, 1):
        narrative += f"  {i}. {ind}\n"

    if not all_indicators:
        narrative += "  No specific risk indicators triggered.\n"

    narrative += f"""
The activity deviates significantly from the declared expected monthly turnover of {CURRENCY_SYMBOL}{customer.get('expected_monthly_turnover', 0):,.2f}, with actual activity totaling {CURRENCY_SYMBOL}{analysis.get('total_suspicious_amount', 0):,.2f}.

5. TYPOLOGY ASSESSMENT
{'-'*60}"""
    for t in typologies:
        narrative += f"""
Matched Typology: {t['typology']}
Confidence Level: {t['confidence']}
Assessment: {t['description']}
"""

    if not typologies:
        narrative += "\nNo specific AML typology matches were identified.\n"

    narrative += f"""
6. CONCLUSION AND RECOMMENDATION
{'-'*60}
Based on the analysis of the transaction activity and associated risk factors, the overall risk assessment for this case is: {analysis.get('overall_risk', 'N/A')} (Severity Score: {analysis.get('severity_score', 0)}).

The suspicious activity identified in the subject's account(s) warrants the filing of a Suspicious Activity Report. The transaction patterns described above, when considered in conjunction with the subject's profile and risk factors, are indicative of potential {'money laundering activity' if any(t.get('typology','').startswith('Money Laundering') for t in typologies) else 'suspicious financial activity'} that requires further investigation by the appropriate authorities.

It is recommended that this case be escalated for further investigation and that the SAR be filed with the Financial Intelligence Unit (FIU-IND) within the prescribed timeline.

{'='*60}
END OF REPORT
"""
    return narrative, "template-engine-v1"


class NarrativeGenerator:
    """Generates SAR narratives with full audit trail."""

    def __init__(self, audit: AuditTrail):
        self.audit = audit

    def generate(self, customer: dict, transactions: list,
                 analysis: dict, alert: dict,
                 environment: str = "on-premises") -> dict:
        """
        Generate a SAR narrative. Tries Ollama first, falls back to template.
        Returns dict with narrative, model used, and generation metadata.
        """
        env_context = HOSTING_ENVIRONMENTS.get(environment, HOSTING_ENVIRONMENTS["on-premises"])
        system = SYSTEM_PROMPT.format(environment_context=json.dumps(env_context))

        # --- RAG Retrieval ---
        rag_context = ""
        rag_chunks_used = 0
        if RAG_ENABLED and RAG_DEPENDENCIES_AVAILABLE:
            try:
                rag = get_rag_pipeline()
                rag_context = rag.retrieve_for_case(
                    customer, transactions, analysis, alert
                )
                # Count chunks for audit
                rag_chunks_used = rag_context.count("[Reference ") if rag_context else 0

                self.audit.log(
                    action="rag_context_retrieved",
                    category="generation",
                    details={
                        "chunks_retrieved": rag_chunks_used,
                        "context_length": len(rag_context),
                        "rag_enabled": True,
                    },
                    reasoning=f"Retrieved {rag_chunks_used} knowledge-base chunks "
                              f"({len(rag_context)} chars) via RAG pipeline to augment prompt",
                    component="rag_pipeline",
                    alert_id=alert.get("alert_id"),
                )
            except Exception as e:
                self.audit.log(
                    action="rag_retrieval_failed",
                    category="generation",
                    details={"error": str(e)},
                    reasoning=f"RAG retrieval failed: {e}. Proceeding without RAG context.",
                    component="rag_pipeline",
                    alert_id=alert.get("alert_id"),
                )

        prompt = _build_prompt(
            customer, transactions, analysis, alert, environment,
            rag_context=rag_context,
        )

        # Log the generation attempt
        self.audit.log(
            action="narrative_generation_started",
            category="generation",
            details={
                "environment": environment,
                "transaction_count": len(transactions),
                "patterns_detected": len(analysis.get("patterns_detected", [])),
                "rag_augmented": bool(rag_context),
                "rag_chunks": rag_chunks_used,
            },
            reasoning=f"Starting narrative generation with available LLM backend"
                      f"{' (RAG-augmented)' if rag_context else ''}",
            component="narrative_generator",
            alert_id=alert.get("alert_id"),
        )

        # Try Ollama first
        narrative, model = generate_with_ollama(prompt, system)

        if narrative:
            self.audit.log_generation(
                model=model,
                prompt_summary=f"Full SAR prompt with {len(transactions)} transactions, "
                               f"{len(analysis.get('patterns_detected',[]))} patterns",
                narrative_length=len(narrative),
                alert_id=alert.get("alert_id"),
            )
            return {
                "narrative": narrative,
                "model": model,
                "method": "ollama",
                "prompt_length": len(prompt),
                "narrative_length": len(narrative),
                "rag_augmented": bool(rag_context),
                "rag_chunks": rag_chunks_used,
            }

        # Fallback to template
        if USE_TEMPLATE_FALLBACK:
            self.audit.log(
                action="llm_fallback_to_template",
                category="generation",
                details={"reason": "Ollama unavailable or returned error"},
                reasoning="Ollama LLM not available; using structured template engine as fallback",
                component="narrative_generator",
                alert_id=alert.get("alert_id"),
            )

            narrative, model = generate_with_template(customer, transactions, analysis, alert)

            self.audit.log_generation(
                model=model,
                prompt_summary=f"Template-based generation for {len(transactions)} transactions",
                narrative_length=len(narrative),
                alert_id=alert.get("alert_id"),
            )

            return {
                "narrative": narrative,
                "model": model,
                "method": "template",
                "prompt_length": 0,
                "narrative_length": len(narrative),
                "rag_augmented": False,
                "rag_chunks": 0,
            }

        return {
            "narrative": "ERROR: No LLM backend available and template fallback is disabled.",
            "model": "none",
            "method": "error",
            "prompt_length": len(prompt),
            "narrative_length": 0,
            "rag_augmented": False,
            "rag_chunks": 0,
        }
