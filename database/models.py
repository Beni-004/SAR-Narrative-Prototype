"""
Database models for SAR Narrative Generator.
All entities: Customer, Account, Transaction, Alert, SARReport, AuditLog, User.
"""
import datetime
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Text,
    Boolean, ForeignKey, JSON, Enum as SAEnum
)
from sqlalchemy.orm import relationship
from database.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(200), nullable=False)
    role = Column(String(50), nullable=False, default="analyst")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(String(50), unique=True, nullable=False)
    full_name = Column(String(200), nullable=False)
    date_of_birth = Column(String(20))
    nationality = Column(String(100))
    occupation = Column(String(200))
    risk_rating = Column(String(20), default="Medium")  # Low, Medium, High
    kyc_status = Column(String(50), default="Verified")  # Verified, Pending, Expired
    kyc_last_updated = Column(DateTime)
    pep_status = Column(Boolean, default=False)  # Politically Exposed Person
    address = Column(Text)
    phone = Column(String(30))
    email = Column(String(200))
    onboarding_date = Column(DateTime)
    source_of_funds = Column(String(200))
    expected_monthly_turnover = Column(Float, default=0)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    accounts = relationship("Account", back_populates="customer")


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_number = Column(String(50), unique=True, nullable=False)
    customer_id = Column(String(50), ForeignKey("customers.customer_id"), nullable=False)
    account_type = Column(String(50))  # Savings, Current, NRE, NRO
    currency = Column(String(10), default="INR")
    balance = Column(Float, default=0)
    status = Column(String(20), default="Active")
    opened_date = Column(DateTime)
    branch = Column(String(100))

    customer = relationship("Customer", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(String(50), unique=True, nullable=False)
    account_number = Column(String(50), ForeignKey("accounts.account_number"), nullable=False)
    transaction_date = Column(DateTime, nullable=False)
    transaction_type = Column(String(50))  # Credit, Debit, Transfer
    amount = Column(Float, nullable=False)
    currency = Column(String(10), default="INR")
    counterparty_name = Column(String(200))
    counterparty_account = Column(String(100))
    counterparty_bank = Column(String(200))
    counterparty_country = Column(String(100))
    channel = Column(String(50))  # Branch, Online, ATM, Wire
    purpose = Column(String(200))
    is_international = Column(Boolean, default=False)
    swift_code = Column(String(20))
    reference_number = Column(String(100))

    account = relationship("Account", back_populates="transactions")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_id = Column(String(50), unique=True, nullable=False)
    customer_id = Column(String(50), ForeignKey("customers.customer_id"), nullable=False)
    alert_type = Column(String(100), nullable=False)
    alert_date = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    severity = Column(String(20), default="Medium")  # Low, Medium, High, Critical
    description = Column(Text)
    status = Column(String(30), default="Open")  # Open, Under Review, Escalated, Closed
    rule_triggered = Column(String(200))
    transaction_ids = Column(JSON)  # List of related transaction IDs
    assigned_to = Column(String(100))
    data_points = Column(JSON)  # Structured data about what triggered the alert


class SARReport(Base):
    __tablename__ = "sar_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sar_id = Column(String(50), unique=True, nullable=False)
    alert_id = Column(String(50), ForeignKey("alerts.alert_id"), nullable=False)
    customer_id = Column(String(50), ForeignKey("customers.customer_id"), nullable=False)
    status = Column(String(30), default="Draft")  # Draft, Under Review, Approved, Filed, Rejected
    narrative = Column(Text)
    generated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    generated_by = Column(String(100))  # User or "system"
    edited_by = Column(String(100))
    edited_at = Column(DateTime)
    approved_by = Column(String(100))
    approved_at = Column(DateTime)
    filing_date = Column(DateTime)
    suspicious_activity_type = Column(String(200))
    total_amount_involved = Column(Float)
    date_range_start = Column(DateTime)
    date_range_end = Column(DateTime)
    analysis_summary = Column(JSON)  # Structured analysis results
    version = Column(Integer, default=1)
    previous_version_id = Column(Integer)
    hosting_environment = Column(String(50))
    llm_model_used = Column(String(100))


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC), nullable=False)
    sar_id = Column(String(50), nullable=True)
    alert_id = Column(String(50), nullable=True)
    user = Column(String(100), nullable=False)
    action = Column(String(100), nullable=False)
    category = Column(String(50))  # data_access, analysis, generation, edit, approval
    details = Column(JSON)
    data_points_used = Column(JSON)  # Which data fields were accessed
    rules_matched = Column(JSON)    # Which rules/patterns were triggered
    reasoning = Column(Text)        # Why a decision was made
    component = Column(String(100)) # Which system component
    ip_address = Column(String(50))
    session_id = Column(String(100))
