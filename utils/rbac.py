"""
Role-Based Access Control (RBAC) for SAR Narrative Generator.
"""
import bcrypt
import datetime
from database.db import SessionLocal
from database.models import User
from config import ROLES


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))


def create_default_users():
    """Create default users for the prototype."""
    db = SessionLocal()
    try:
        existing = db.query(User).first()
        if existing:
            return

        defaults = [
            ("analyst1", "analyst123", "Priya Analyst", "analyst"),
            ("senior1", "senior123", "Arun Senior", "senior_analyst"),
            ("officer1", "officer123", "Sneha Officer", "compliance_officer"),
            ("auditor1", "auditor123", "Raj Auditor", "auditor"),
        ]

        for username, password, full_name, role in defaults:
            user = User(
                username=username,
                password_hash=hash_password(password),
                full_name=full_name,
                role=role,
            )
            db.add(user)

        db.commit()
    finally:
        db.close()


def authenticate(username: str, password: str):
    """Authenticate a user. Returns user dict or None."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.username == username,
            User.is_active == True,
        ).first()

        if user and verify_password(password, user.password_hash):
            return {
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
                "permissions": ROLES.get(user.role, {}),
            }
        return None
    finally:
        db.close()


def check_permission(user: dict, permission: str) -> bool:
    """Check if a user has a specific permission."""
    if not user:
        return False
    return user.get("permissions", {}).get(permission, False)
