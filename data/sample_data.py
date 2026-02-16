"""
Sample data generator for SAR Narrative Generator prototype.
Generates realistic-looking but synthetic customer, account, transaction, and alert data.
"""
import datetime
import random
import uuid
from database.db import SessionLocal, init_db
from database.models import Customer, Account, Transaction, Alert


def _random_id(prefix, length=6):
    return f"{prefix}-{uuid.uuid4().hex[:length].upper()}"


def _random_date(start_year=2025, end_year=2026):
    start = datetime.datetime(start_year, 1, 1)
    end = datetime.datetime(end_year, 2, 1)
    delta = (end - start).days
    return start + datetime.timedelta(days=random.randint(0, delta))


# --- Scenario 1: Classic money laundering (aggregation + international transfer) ---
def generate_scenario_1():
    """
    Customer receives ₹50 lakhs from 47 different accounts in one week,
    then immediately transfers it abroad.
    """
    customer_id = _random_id("CUST")
    account_no = _random_id("ACC")
    alert_id = _random_id("ALT")
    onboarding = datetime.datetime(2022, 3, 15)

    customer = Customer(
        customer_id=customer_id,
        full_name="Rajesh Kumar Sharma",
        date_of_birth="1978-06-12",
        nationality="India",
        occupation="Import/Export Business Owner",
        risk_rating="Medium",
        kyc_status="Verified",
        kyc_last_updated=datetime.datetime(2024, 8, 1),
        pep_status=False,
        address="45, MG Road, Andheri East, Mumbai, Maharashtra 400069",
        phone="+91-98200-XXXXX",
        email="r.sharma@example.com",
        onboarding_date=onboarding,
        source_of_funds="Business Income",
        expected_monthly_turnover=500000,  # 5 lakhs
    )

    account = Account(
        account_number=account_no,
        customer_id=customer_id,
        account_type="Current",
        currency="INR",
        balance=5230000,
        status="Active",
        opened_date=onboarding,
        branch="Mumbai - Andheri East",
    )

    # Generate 47 incoming credits from different sources over 7 days
    base_date = datetime.datetime(2026, 1, 5, 9, 0)
    sender_names = [
        "Amit Patel", "Sonal Verma", "Vikram Singh", "Priya Mehta",
        "Anand Joshi", "Deepak Gupta", "Neha Agarwal", "Suresh Reddy",
        "Kavita Nair", "Rahul Kapoor", "Meena Iyer", "Arun Bhatia",
        "Sunita Desai", "Manoj Tiwari", "Pooja Saxena", "Ravi Mishra",
        "Seema Chauhan", "Vijay Pandey", "Lakshmi Rao", "Ashok Malhotra",
        "Geeta Bansal", "Harish Shetty", "Nandini Pillai", "Prakash Jain",
        "Uma Shankar", "Rekha Domal", "Sanjay Kulkarni", "Devi Prasad",
        "Kiran Bajaj", "Ramesh Chandra", "Farhan Qureshi", "Alok Varma",
        "Swati Bhosle", "Nitin Lad", "Aarti Deshpande", "Gaurav Mane",
        "Bhavna Shukla", "Tarun Khurana", "Pallavi Gokhale", "Manish Dhawan",
        "Jyoti Raut", "Siddharth Mundra", "Rina Parekh", "Ajay Thakkar",
        "Divya Hegde", "Pankaj Solanki", "Nisha Oberoi",
    ]

    transactions = []
    total_credited = 0
    for i in range(47):
        amt = random.choice([100000, 110000, 95000, 120000, 105000, 115000, 90000, 130000])
        txn_date = base_date + datetime.timedelta(
            days=random.randint(0, 6),
            hours=random.randint(9, 18),
            minutes=random.randint(0, 59),
        )
        total_credited += amt
        transactions.append(Transaction(
            transaction_id=_random_id("TXN"),
            account_number=account_no,
            transaction_date=txn_date,
            transaction_type="Credit",
            amount=amt,
            currency="INR",
            counterparty_name=sender_names[i],
            counterparty_account=_random_id("ACC"),
            counterparty_bank=random.choice([
                "State Bank of India", "HDFC Bank", "ICICI Bank",
                "Axis Bank", "Punjab National Bank", "Bank of Baroda",
                "Kotak Mahindra Bank", "Yes Bank", "IndusInd Bank",
            ]),
            counterparty_country="India",
            channel=random.choice(["Online", "Branch", "UPI"]),
            purpose=random.choice([
                "Business Payment", "Loan Repayment", "Consultancy Fee",
                "Commission", "Invoice Payment",
            ]),
            is_international=False,
        ))

    # International transfer out (next day after last credit)
    intl_date = base_date + datetime.timedelta(days=8, hours=10, minutes=30)
    transactions.append(Transaction(
        transaction_id=_random_id("TXN"),
        account_number=account_no,
        transaction_date=intl_date,
        transaction_type="Transfer",
        amount=4800000,  # 48 lakhs
        currency="INR",
        counterparty_name="Global Trade Solutions FZE",
        counterparty_account="AE12345678901234",
        counterparty_bank="Emirates NBD",
        counterparty_country="UAE",
        channel="Wire",
        purpose="Payment for goods imported",
        is_international=True,
        swift_code="EABORAEAXXX",
    ))

    # Second international transfer
    transactions.append(Transaction(
        transaction_id=_random_id("TXN"),
        account_number=account_no,
        transaction_date=intl_date + datetime.timedelta(hours=3),
        transaction_type="Transfer",
        amount=200000,  # 2 lakhs
        currency="INR",
        counterparty_name="Horizon Enterprises Ltd",
        counterparty_account="SG9876543210",
        counterparty_bank="DBS Bank",
        counterparty_country="Singapore",
        channel="Wire",
        purpose="Trade settlement",
        is_international=True,
        swift_code="DBSSSGSGXXX",
    ))

    alert = Alert(
        alert_id=alert_id,
        customer_id=customer_id,
        alert_type="Multiple Source Aggregation + Rapid International Transfer",
        alert_date=intl_date,
        severity="Critical",
        description=(
            f"Customer received approximately ₹{total_credited/100000:.0f} lakhs from 47 different "
            f"accounts over 7 days, followed by immediate international wire transfers totaling "
            f"₹50 lakhs to UAE and Singapore. Activity is 10x the declared monthly turnover."
        ),
        status="Open",
        rule_triggered="RULE-ML-001: Multi-source aggregation; RULE-ML-003: Rapid cross-border transfer",
        transaction_ids=[t.transaction_id for t in transactions],
        data_points={
            "sources_count": 47,
            "total_credited": total_credited,
            "total_transferred_intl": 5000000,
            "countries": ["UAE", "Singapore"],
            "days_span": 8,
        },
    )

    return customer, account, transactions, alert


# --- Scenario 2: Structuring (smurfing) ---
def generate_scenario_2():
    """Customer making multiple cash deposits just below reporting threshold."""
    customer_id = _random_id("CUST")
    account_no = _random_id("ACC")
    alert_id = _random_id("ALT")
    onboarding = datetime.datetime(2023, 7, 22)

    customer = Customer(
        customer_id=customer_id,
        full_name="Meera Deshpande",
        date_of_birth="1985-11-03",
        nationality="India",
        occupation="Retail Shop Owner",
        risk_rating="Low",
        kyc_status="Verified",
        kyc_last_updated=datetime.datetime(2025, 1, 15),
        pep_status=False,
        address="12, Station Road, Pune, Maharashtra 411001",
        phone="+91-97650-XXXXX",
        email="meera.d@example.com",
        onboarding_date=onboarding,
        source_of_funds="Shop Revenue",
        expected_monthly_turnover=300000,  # 3 lakhs
    )

    account = Account(
        account_number=account_no,
        customer_id=customer_id,
        account_type="Savings",
        currency="INR",
        balance=1850000,
        status="Active",
        opened_date=onboarding,
        branch="Pune - Station Road",
    )

    # 15 cash deposits just below 9.5 lakhs over 3 weeks
    base_date = datetime.datetime(2026, 1, 10, 10, 0)
    transactions = []
    for i in range(15):
        amt = random.choice([900000, 920000, 940000, 880000, 910000, 930000, 890000])
        txn_date = base_date + datetime.timedelta(
            days=i + random.randint(0, 1),
            hours=random.randint(10, 16),
        )
        transactions.append(Transaction(
            transaction_id=_random_id("TXN"),
            account_number=account_no,
            transaction_date=txn_date,
            transaction_type="Credit",
            amount=amt,
            currency="INR",
            counterparty_name="Cash Deposit",
            counterparty_account=None,
            counterparty_bank=None,
            counterparty_country="India",
            channel="Branch",
            purpose="Business income deposit",
            is_international=False,
        ))

    total = sum(t.amount for t in transactions)

    alert = Alert(
        alert_id=alert_id,
        customer_id=customer_id,
        alert_type="Potential Structuring",
        alert_date=base_date + datetime.timedelta(days=16),
        severity="High",
        description=(
            f"15 cash deposits totaling ₹{total/100000:.0f} lakhs made in pattern "
            f"suggesting structuring. All deposits below ₹9.5 lakhs reporting threshold."
        ),
        status="Open",
        rule_triggered="RULE-STR-001: Structuring detection",
        transaction_ids=[t.transaction_id for t in transactions],
        data_points={
            "deposit_count": 15,
            "total_deposited": total,
            "average_amount": total / 15,
            "max_amount": max(t.amount for t in transactions),
            "days_span": 16,
        },
    )

    return customer, account, transactions, alert


# --- Scenario 3: Dormant account reactivation ---
def generate_scenario_3():
    """Long-dormant account suddenly receives and sends large amounts."""
    customer_id = _random_id("CUST")
    account_no = _random_id("ACC")
    alert_id = _random_id("ALT")
    onboarding = datetime.datetime(2019, 2, 10)

    customer = Customer(
        customer_id=customer_id,
        full_name="Vikrant Malhotra",
        date_of_birth="1970-04-25",
        nationality="India",
        occupation="Retired",
        risk_rating="Low",
        kyc_status="Expired",
        kyc_last_updated=datetime.datetime(2022, 5, 1),
        pep_status=False,
        address="78, Civil Lines, New Delhi 110001",
        phone="+91-98110-XXXXX",
        email="v.malhotra@example.com",
        onboarding_date=onboarding,
        source_of_funds="Pension",
        expected_monthly_turnover=50000,
    )

    account = Account(
        account_number=account_no,
        customer_id=customer_id,
        account_type="Savings",
        currency="INR",
        balance=150000,
        status="Active",
        opened_date=onboarding,
        branch="Delhi - Civil Lines",
    )

    transactions = []

    # Old transaction (1 year ago)
    transactions.append(Transaction(
        transaction_id=_random_id("TXN"),
        account_number=account_no,
        transaction_date=datetime.datetime(2025, 1, 15, 14, 0),
        transaction_type="Credit",
        amount=25000,
        currency="INR",
        counterparty_name="Pension Fund",
        counterparty_account="GOVT-PF-001",
        counterparty_bank="Reserve Bank of India",
        counterparty_country="India",
        channel="Online",
        purpose="Monthly pension",
        is_international=False,
    ))

    # Sudden burst of activity (recent)
    base_date = datetime.datetime(2026, 2, 1, 9, 0)
    large_senders = [
        ("Offshore Holdings BVI", "VG123456789", "FirstCaribbean Bank", "British Virgin Islands"),
        ("Dragon Trade HK Ltd", "HK9876543210", "HSBC Hong Kong", "Hong Kong"),
    ]

    for name, acc, bank, country in large_senders:
        transactions.append(Transaction(
            transaction_id=_random_id("TXN"),
            account_number=account_no,
            transaction_date=base_date + datetime.timedelta(hours=random.randint(0, 8)),
            transaction_type="Credit",
            amount=2500000,
            currency="INR",
            counterparty_name=name,
            counterparty_account=acc,
            counterparty_bank=bank,
            counterparty_country=country,
            channel="Wire",
            purpose="Investment returns",
            is_international=True,
            swift_code="SWIFT" + country[:2].upper(),
        ))

    # Immediate outward transfers
    for i in range(5):
        transactions.append(Transaction(
            transaction_id=_random_id("TXN"),
            account_number=account_no,
            transaction_date=base_date + datetime.timedelta(days=1, hours=10 + i),
            transaction_type="Transfer",
            amount=900000,
            currency="INR",
            counterparty_name=random.choice([
                "ABC Realty Pvt Ltd", "XYZ Jewellers", "PQR Auto Dealers",
                "LMN Construction", "DEF Investments",
            ]),
            counterparty_account=_random_id("ACC"),
            counterparty_bank=random.choice(["HDFC Bank", "ICICI Bank", "Axis Bank"]),
            counterparty_country="India",
            channel="Online",
            purpose=random.choice(["Property purchase", "Investment", "Business payment"]),
            is_international=False,
        ))

    alert = Alert(
        alert_id=alert_id,
        customer_id=customer_id,
        alert_type="Dormant Account Reactivation + International Inflows",
        alert_date=base_date + datetime.timedelta(days=2),
        severity="Critical",
        description=(
            "Account dormant since Jan 2025 suddenly received ₹50 lakhs from offshore entities "
            "(BVI, Hong Kong) followed by immediate domestic distribution. KYC is expired. "
            "Activity is 100x expected monthly turnover."
        ),
        status="Open",
        rule_triggered="RULE-DA-001: Dormant reactivation; RULE-ML-002: International inflow anomaly",
        transaction_ids=[t.transaction_id for t in transactions],
        data_points={
            "dormancy_days": 382,
            "international_credit_total": 5000000,
            "domestic_transfer_total": 4500000,
            "source_countries": ["British Virgin Islands", "Hong Kong"],
            "kyc_expired": True,
        },
    )

    return customer, account, transactions, alert


def seed_database():
    """Seed the database with all sample scenarios."""
    init_db()
    db = SessionLocal()

    try:
        # Check if already seeded
        existing = db.query(Customer).first()
        if existing:
            return "Database already seeded."

        scenarios = [
            generate_scenario_1(),
            generate_scenario_2(),
            generate_scenario_3(),
        ]

        for customer, account, transactions, alert in scenarios:
            db.add(customer)
            db.flush()
            db.add(account)
            db.flush()
            for txn in transactions:
                db.add(txn)
            db.flush()
            db.add(alert)

        db.commit()
        return f"Seeded {len(scenarios)} scenarios successfully."
    except Exception as e:
        db.rollback()
        return f"Seeding error: {str(e)}"
    finally:
        db.close()


def get_all_alerts():
    """Get all alerts from database."""
    db = SessionLocal()
    try:
        alerts = db.query(Alert).all()
        return [{
            "alert_id": a.alert_id,
            "customer_id": a.customer_id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "status": a.status,
            "description": a.description,
            "alert_date": a.alert_date.isoformat() if a.alert_date else None,
            "data_points": a.data_points,
            "rule_triggered": a.rule_triggered,
            "transaction_ids": a.transaction_ids,
        } for a in alerts]
    finally:
        db.close()


def get_case_data(alert_id: str):
    """Get all data for a specific alert/case."""
    db = SessionLocal()
    try:
        alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
        if not alert:
            return None

        customer = db.query(Customer).filter(
            Customer.customer_id == alert.customer_id
        ).first()

        accounts = db.query(Account).filter(
            Account.customer_id == alert.customer_id
        ).all()

        # Get transactions for all customer accounts
        account_numbers = [a.account_number for a in accounts]
        transactions = db.query(Transaction).filter(
            Transaction.account_number.in_(account_numbers)
        ).order_by(Transaction.transaction_date).all()

        def _serialize_date(d):
            if isinstance(d, datetime.datetime):
                return d.isoformat()
            return str(d) if d else None

        customer_dict = {
            "customer_id": customer.customer_id,
            "full_name": customer.full_name,
            "date_of_birth": customer.date_of_birth,
            "nationality": customer.nationality,
            "occupation": customer.occupation,
            "risk_rating": customer.risk_rating,
            "kyc_status": customer.kyc_status,
            "kyc_last_updated": _serialize_date(customer.kyc_last_updated),
            "pep_status": customer.pep_status,
            "address": customer.address,
            "phone": customer.phone,
            "email": customer.email,
            "onboarding_date": _serialize_date(customer.onboarding_date),
            "source_of_funds": customer.source_of_funds,
            "expected_monthly_turnover": customer.expected_monthly_turnover,
        }

        alert_dict = {
            "alert_id": alert.alert_id,
            "customer_id": alert.customer_id,
            "alert_type": alert.alert_type,
            "alert_date": _serialize_date(alert.alert_date),
            "severity": alert.severity,
            "description": alert.description,
            "status": alert.status,
            "rule_triggered": alert.rule_triggered,
            "transaction_ids": alert.transaction_ids,
            "data_points": alert.data_points,
        }

        transactions_list = [{
            "transaction_id": t.transaction_id,
            "account_number": t.account_number,
            "transaction_date": _serialize_date(t.transaction_date),
            "transaction_type": t.transaction_type,
            "amount": t.amount,
            "currency": t.currency,
            "counterparty_name": t.counterparty_name,
            "counterparty_account": t.counterparty_account,
            "counterparty_bank": t.counterparty_bank,
            "counterparty_country": t.counterparty_country,
            "channel": t.channel,
            "purpose": t.purpose,
            "is_international": t.is_international,
            "swift_code": t.swift_code,
        } for t in transactions]

        return {
            "customer": customer_dict,
            "accounts": [{
                "account_number": a.account_number,
                "account_type": a.account_type,
                "currency": a.currency,
                "balance": a.balance,
                "status": a.status,
                "branch": a.branch,
            } for a in accounts],
            "transactions": transactions_list,
            "alert": alert_dict,
        }
    finally:
        db.close()
