"""
Analysis Engine - Rule-based suspicious activity pattern detection.
Produces structured analysis with full audit trail of which rules matched and why.
"""
import datetime
from typing import List, Dict, Any
from config import PATTERN_THRESHOLDS, CURRENCY_SYMBOL
from engine.audit import AuditTrail


class AnalysisEngine:
    """
    Analyzes transactions and customer data to detect suspicious patterns.
    Every rule evaluation is logged to the audit trail.
    """

    def __init__(self, audit: AuditTrail):
        self.audit = audit
        self.thresholds = PATTERN_THRESHOLDS

    def analyze(self, customer: dict, accounts: list, transactions: list,
                alert: dict) -> dict:
        """
        Run full analysis suite on a case.
        Returns structured analysis results with all matched patterns.
        """
        # Log data access
        self.audit.log_data_access(
            data_source="customer",
            fields=list(customer.keys()),
            record_count=1,
            purpose="SAR analysis - customer profile review",
            alert_id=alert.get("alert_id"),
        )
        self.audit.log_data_access(
            data_source="transactions",
            fields=["transaction_id", "amount", "date", "type", "counterparty"],
            record_count=len(transactions),
            purpose="SAR analysis - transaction pattern detection",
            alert_id=alert.get("alert_id"),
        )

        results = {
            "patterns_detected": [],
            "risk_indicators": [],
            "total_suspicious_amount": 0,
            "transaction_count": len(transactions),
            "date_range": self._get_date_range(transactions),
            "customer_risk_factors": [],
            "typology_matches": [],
            "severity_score": 0,
        }

        # Run all pattern checks
        checks = [
            self._check_structuring(transactions, alert),
            self._check_rapid_movement(transactions, alert),
            self._check_high_volume(transactions, alert),
            self._check_round_amounts(transactions, alert),
            self._check_cross_border(transactions, alert),
            self._check_multiple_sources(transactions, alert),
            self._check_velocity_spike(customer, transactions, alert),
            self._check_dormant_reactivation(customer, transactions, alert),
        ]

        for check_result in checks:
            if check_result["matched"]:
                results["patterns_detected"].append(check_result)
                results["severity_score"] += check_result.get("severity_weight", 1)

        # Customer risk factors
        results["customer_risk_factors"] = self._assess_customer_risk(customer, alert)

        # Calculate total suspicious amount
        results["total_suspicious_amount"] = sum(
            t.get("amount", 0) for t in transactions
        )

        # Match to AML typologies
        results["typology_matches"] = self._match_typologies(results)

        # Overall risk rating
        results["overall_risk"] = self._calculate_risk_rating(results)

        self.audit.log_analysis(
            rule_name="overall_analysis_complete",
            matched=len(results["patterns_detected"]) > 0,
            evidence={
                "patterns_count": len(results["patterns_detected"]),
                "severity_score": results["severity_score"],
                "overall_risk": results["overall_risk"],
            },
            reasoning=f"Analysis complete: {len(results['patterns_detected'])} patterns detected, "
                      f"severity score {results['severity_score']}, "
                      f"overall risk: {results['overall_risk']}",
            alert_id=alert.get("alert_id"),
        )

        return results

    def _check_structuring(self, transactions: list, alert: dict) -> dict:
        """Check for structuring (splitting transactions to avoid reporting thresholds)."""
        threshold = self.thresholds["structuring_threshold"]
        credits = [t for t in transactions if t.get("transaction_type") == "Credit"]

        # Look for multiple credits just below threshold
        near_threshold = [t for t in credits if 0.8 * threshold <= t.get("amount", 0) <= threshold]
        matched = len(near_threshold) >= 3
        evidence = {
            "near_threshold_count": len(near_threshold),
            "threshold": threshold,
            "amounts": [t.get("amount") for t in near_threshold[:10]],
        }

        self.audit.log_analysis(
            rule_name="structuring_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Found {len(near_threshold)} transactions near the {CURRENCY_SYMBOL}{threshold:,.0f} "
                      f"reporting threshold. {'SUSPICIOUS: Potential structuring pattern.' if matched else 'Below trigger threshold.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Structuring / Smurfing",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 3,
            "description": f"{len(near_threshold)} transactions found near reporting threshold of {CURRENCY_SYMBOL}{threshold:,.0f}",
        }

    def _check_rapid_movement(self, transactions: list, alert: dict) -> dict:
        """Check for rapid movement of funds (in and out quickly)."""
        hours_threshold = self.thresholds["rapid_movement_hours"]
        credits = sorted(
            [t for t in transactions if t.get("transaction_type") == "Credit"],
            key=lambda x: x.get("transaction_date", "")
        )
        debits = sorted(
            [t for t in transactions if t.get("transaction_type") in ("Debit", "Transfer")],
            key=lambda x: x.get("transaction_date", "")
        )

        rapid_pairs = []
        for credit in credits:
            cdate = credit.get("transaction_date")
            if isinstance(cdate, str):
                try:
                    cdate = datetime.datetime.fromisoformat(cdate)
                except (ValueError, TypeError):
                    continue
            for debit in debits:
                ddate = debit.get("transaction_date")
                if isinstance(ddate, str):
                    try:
                        ddate = datetime.datetime.fromisoformat(ddate)
                    except (ValueError, TypeError):
                        continue
                if cdate and ddate:
                    diff = abs((ddate - cdate).total_seconds()) / 3600
                    if diff <= hours_threshold and debit.get("amount", 0) >= credit.get("amount", 0) * 0.8:
                        rapid_pairs.append({
                            "credit_amount": credit.get("amount"),
                            "debit_amount": debit.get("amount"),
                            "hours_apart": round(diff, 1),
                        })

        matched = len(rapid_pairs) >= 1
        evidence = {"rapid_pairs": rapid_pairs[:5], "threshold_hours": hours_threshold}

        self.audit.log_analysis(
            rule_name="rapid_movement_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Found {len(rapid_pairs)} instances of funds moving in and out within {hours_threshold} hours. "
                      f"{'SUSPICIOUS: Classic layering behavior.' if matched else 'No rapid movement detected.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Rapid Movement of Funds",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 3,
            "description": f"Funds received and moved out within {hours_threshold} hours in {len(rapid_pairs)} instances",
        }

    def _check_high_volume(self, transactions: list, alert: dict) -> dict:
        """Check for unusually high volume of transactions."""
        threshold = self.thresholds["high_volume_count"]

        # Group by day
        daily_counts = {}
        for t in transactions:
            date_str = str(t.get("transaction_date", ""))[:10]
            daily_counts[date_str] = daily_counts.get(date_str, 0) + 1

        high_days = {d: c for d, c in daily_counts.items() if c >= threshold}
        matched = len(high_days) >= 1

        evidence = {"daily_counts": daily_counts, "high_volume_days": high_days, "threshold": threshold}

        self.audit.log_analysis(
            rule_name="high_volume_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"{len(high_days)} days with ≥{threshold} transactions found. "
                      f"{'SUSPICIOUS: Abnormal transaction frequency.' if matched else 'Volume within normal range.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "High Transaction Volume",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 2,
            "description": f"{len(high_days)} days with {threshold}+ transactions detected",
        }

    def _check_round_amounts(self, transactions: list, alert: dict) -> dict:
        """Check for suspiciously round amounts."""
        round_txns = []
        for t in transactions:
            amt = t.get("amount", 0)
            if amt >= 100000 and amt % 100000 == 0:
                round_txns.append({"amount": amt, "id": t.get("transaction_id")})

        matched = len(round_txns) >= 3
        evidence = {"round_transactions": round_txns[:10], "count": len(round_txns)}

        self.audit.log_analysis(
            rule_name="round_amount_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Found {len(round_txns)} transactions with perfectly round amounts (multiples of ₹1,00,000). "
                      f"{'SUSPICIOUS: Round amounts suggest layering.' if matched else 'Insufficient pattern.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Round Amount Transactions",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 1,
            "description": f"{len(round_txns)} transactions with round amounts",
        }

    def _check_cross_border(self, transactions: list, alert: dict) -> dict:
        """Check for international/cross-border transfers."""
        intl_txns = [t for t in transactions if t.get("is_international", False)]
        countries = list(set(t.get("counterparty_country", "Unknown") for t in intl_txns))

        matched = len(intl_txns) >= 1
        evidence = {
            "international_count": len(intl_txns),
            "countries_involved": countries,
            "total_international_amount": sum(t.get("amount", 0) for t in intl_txns),
        }

        self.audit.log_analysis(
            rule_name="cross_border_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Found {len(intl_txns)} international transactions to {len(countries)} countries. "
                      f"Countries: {', '.join(countries)}. "
                      f"{'SUSPICIOUS: Cross-border movement adds risk.' if matched else 'No international activity.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Cross-Border Transfers",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 2,
            "description": f"{len(intl_txns)} international transfers to {', '.join(countries)}",
        }

    def _check_multiple_sources(self, transactions: list, alert: dict) -> dict:
        """Check for funds received from many different sources."""
        threshold = self.thresholds["multiple_sources_threshold"]
        credits = [t for t in transactions if t.get("transaction_type") == "Credit"]
        unique_sources = list(set(
            t.get("counterparty_name", "Unknown") for t in credits
            if t.get("counterparty_name")
        ))

        matched = len(unique_sources) >= threshold
        evidence = {
            "unique_sources": len(unique_sources),
            "source_names": unique_sources[:15],
            "threshold": threshold,
            "total_credited": sum(t.get("amount", 0) for t in credits),
        }

        self.audit.log_analysis(
            rule_name="multiple_sources_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Credits received from {len(unique_sources)} unique sources (threshold: {threshold}). "
                      f"{'SUSPICIOUS: Aggregation from multiple sources suggests collection activity.' if matched else 'Below threshold.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Multiple Source Aggregation",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 3,
            "description": f"Funds received from {len(unique_sources)} different sources",
        }

    def _check_velocity_spike(self, customer: dict, transactions: list, alert: dict) -> dict:
        """Check if transaction velocity significantly exceeds expected pattern."""
        multiplier = self.thresholds["velocity_spike_multiplier"]
        expected_monthly = customer.get("expected_monthly_turnover", 0)
        actual_total = sum(t.get("amount", 0) for t in transactions)

        if expected_monthly > 0:
            ratio = actual_total / expected_monthly
            matched = ratio >= multiplier
        else:
            ratio = 0
            matched = actual_total > 5000000  # Default high threshold

        evidence = {
            "expected_monthly": expected_monthly,
            "actual_total": actual_total,
            "ratio": round(ratio, 1),
            "multiplier_threshold": multiplier,
        }

        self.audit.log_analysis(
            rule_name="velocity_spike_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Transaction total {CURRENCY_SYMBOL}{actual_total:,.0f} is {ratio:.1f}x the expected "
                      f"monthly turnover of {CURRENCY_SYMBOL}{expected_monthly:,.0f}. "
                      f"{'SUSPICIOUS: Significant velocity spike.' if matched else 'Within expected range.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Transaction Velocity Spike",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 2,
            "description": f"Activity is {ratio:.1f}x the expected monthly turnover",
        }

    def _check_dormant_reactivation(self, customer: dict, transactions: list, alert: dict) -> dict:
        """Check if a previously dormant account suddenly became active."""
        dormant_days = self.thresholds["dormant_account_days"]

        # Sort by date
        sorted_txns = sorted(transactions, key=lambda x: str(x.get("transaction_date", "")))
        if len(sorted_txns) < 2:
            matched = False
            gap_days = 0
        else:
            dates = []
            for t in sorted_txns:
                d = t.get("transaction_date")
                if isinstance(d, str):
                    try:
                        d = datetime.datetime.fromisoformat(d)
                    except (ValueError, TypeError):
                        continue
                if d:
                    dates.append(d)

            if len(dates) >= 2:
                # Check for large gaps between transactions
                max_gap = max(
                    (dates[i+1] - dates[i]).days
                    for i in range(len(dates)-1)
                )
                gap_days = max_gap
                matched = max_gap >= dormant_days
            else:
                gap_days = 0
                matched = False

        evidence = {"max_gap_days": gap_days, "threshold_days": dormant_days}

        self.audit.log_analysis(
            rule_name="dormant_reactivation_detection",
            matched=matched,
            evidence=evidence,
            reasoning=f"Maximum gap between transactions: {gap_days} days (threshold: {dormant_days}). "
                      f"{'SUSPICIOUS: Account reactivation after dormancy.' if matched else 'No dormancy pattern.'}",
            alert_id=alert.get("alert_id"),
        )

        return {
            "pattern": "Dormant Account Reactivation",
            "matched": matched,
            "evidence": evidence,
            "severity_weight": 2,
            "description": f"Account showed {gap_days}-day inactivity gap before reactivation",
        }

    def _assess_customer_risk(self, customer: dict, alert: dict) -> list:
        """Assess customer-level risk factors."""
        factors = []

        if customer.get("pep_status"):
            factors.append({"factor": "Politically Exposed Person (PEP)", "weight": "High"})
        if customer.get("risk_rating") == "High":
            factors.append({"factor": "High-risk customer rating", "weight": "High"})
        if customer.get("kyc_status") != "Verified":
            factors.append({"factor": f"KYC status: {customer.get('kyc_status', 'Unknown')}", "weight": "Medium"})
        if customer.get("nationality") and customer.get("nationality") != "India":
            factors.append({"factor": f"Non-domestic nationality: {customer.get('nationality')}", "weight": "Low"})

        self.audit.log_analysis(
            rule_name="customer_risk_assessment",
            matched=len(factors) > 0,
            evidence={"risk_factors": factors, "customer_id": customer.get("customer_id")},
            reasoning=f"Customer risk assessment: {len(factors)} risk factors identified - "
                      + ", ".join(f["factor"] for f in factors) if factors else "No additional risk factors.",
            alert_id=alert.get("alert_id"),
        )

        return factors

    def _match_typologies(self, results: dict) -> list:
        """Match detected patterns to known AML/CFT typologies."""
        typologies = []
        patterns = [p["pattern"] for p in results["patterns_detected"]]

        if "Multiple Source Aggregation" in patterns and "Cross-Border Transfers" in patterns:
            typologies.append({
                "typology": "Money Laundering - Collection & Layering",
                "confidence": "High",
                "description": "Funds aggregated from multiple domestic sources then transferred internationally, "
                               "consistent with collection and layering stage of money laundering.",
            })
        if "Rapid Movement of Funds" in patterns:
            typologies.append({
                "typology": "Money Laundering - Layering",
                "confidence": "Medium",
                "description": "Rapid movement of funds through the account suggests layering to obscure the "
                               "origin of funds.",
            })
        if "Structuring / Smurfing" in patterns:
            typologies.append({
                "typology": "Structuring to Evade Reporting",
                "confidence": "High",
                "description": "Multiple transactions structured just below reporting thresholds, indicating "
                               "deliberate attempt to evade regulatory reporting.",
            })
        if "Transaction Velocity Spike" in patterns and "Dormant Account Reactivation" in patterns:
            typologies.append({
                "typology": "Account Takeover / Mule Account",
                "confidence": "Medium",
                "description": "Dormant account suddenly reactivated with high-velocity transactions, "
                               "consistent with mule account or account takeover patterns.",
            })
        if not typologies and results["patterns_detected"]:
            typologies.append({
                "typology": "Unusual Transaction Activity",
                "confidence": "Low",
                "description": "Activity does not match specific known typologies but exhibits unusual patterns "
                               "warranting further investigation.",
            })

        return typologies

    def _calculate_risk_rating(self, results: dict) -> str:
        """Calculate overall risk rating."""
        score = results["severity_score"]
        if score >= 8:
            return "Critical"
        elif score >= 5:
            return "High"
        elif score >= 3:
            return "Medium"
        elif score >= 1:
            return "Low"
        return "Minimal"

    def _get_date_range(self, transactions: list) -> dict:
        """Get the date range of transactions."""
        dates = []
        for t in transactions:
            d = t.get("transaction_date")
            if isinstance(d, str):
                try:
                    d = datetime.datetime.fromisoformat(d)
                except (ValueError, TypeError):
                    continue
            if d:
                dates.append(d)

        if dates:
            return {
                "start": min(dates).isoformat(),
                "end": max(dates).isoformat(),
                "days_span": (max(dates) - min(dates)).days,
            }
        return {"start": None, "end": None, "days_span": 0}
