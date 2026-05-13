"""Database models for the EPtrade container booking management system.

This module defines all SQLModel tables and utility functions for the Reflex
application that interfaces with the EPtrade (亿通) platform.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

import bcrypt
import reflex as rx
from sqlmodel import Field, SQLModel, create_engine, select


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def utc_now() -> datetime:
    """Return the current UTC datetime."""
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


# ---------------------------------------------------------------------------
# User model
# ---------------------------------------------------------------------------

class User(SQLModel, table=True):
    """Application user with role-based access control."""

    __tablename__ = "user"  # type: ignore[assignment]

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, min_length=1, max_length=100)
    password_hash: str = Field(min_length=1)
    role: str = Field(default="user", max_length=20)  # "admin" or "user"
    is_active: bool = Field(default=True)
    created_at: Optional[datetime] = Field(default_factory=utc_now)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


# ---------------------------------------------------------------------------
# Booking model
# ---------------------------------------------------------------------------

class Booking(SQLModel, table=True):
    """Container booking record synced from / fetched via EPtrade."""

    __tablename__ = "booking"  # type: ignore[assignment]

    id: Optional[int] = Field(default=None, primary_key=True)
    booking_no: str = Field(index=True, max_length=50)
    ctn_type: str = Field(default="", max_length=20)   # e.g. "40HIGH", "20GP"
    ctn_qty: str = Field(default="", max_length=10)    # e.g. "1", "2"

    # Extracted from operate.do (empty string initially)
    bill_id: str = Field(default="", max_length=100)

    need_apply: bool = Field(default=False)

    # Application status
    apply_status: str = Field(default="not_needed", max_length=20)
    #  - "pending" | "success" | "fail" | "not_needed"

    operate_status: str = Field(default="", max_length=20)        # "" | "success" | "fail"
    find_bill_info_status: str = Field(default="", max_length=20)  # "" | "success" | "fail"

    find_ctnrs_rows_count: int = Field(default=-1)
    find_applies_rows_count: int = Field(default=-1)

    apply_response: str = Field(default="", max_length=2000)   # Response summary
    error_msg: str = Field(default="", max_length=2000)        # Error message

    # Internal JSON string of apply items
    apply_items_json: str = Field(default="", max_length=4000)
    # Internal bill_id used during apply
    bill_id_internal: str = Field(default="", max_length=100)

    created_at: Optional[datetime] = Field(default_factory=utc_now)
    updated_at: Optional[datetime] = Field(default_factory=utc_now)

    # ---- helpers for JSON field ----

    def get_apply_items(self) -> list[dict]:
        """Parse and return the apply items as a list of dicts."""
        if not self.apply_items_json:
            return []
        try:
            return json.loads(self.apply_items_json)
        except json.JSONDecodeError:
            return []

    def set_apply_items(self, items: list[dict]) -> None:
        """Serialise *items* into the internal JSON column."""
        self.apply_items_json = json.dumps(items, ensure_ascii=False)

    def touch_updated(self) -> None:
        """Refresh the ``updated_at`` timestamp."""
        self.updated_at = utc_now()


# ---------------------------------------------------------------------------
# EPtrade (亿通) account configuration
# ---------------------------------------------------------------------------

class EtpConfig(SQLModel, table=True):
    """Credentials and metadata for the EPtrade platform login."""

    __tablename__ = "etp_config"  # type: ignore[assignment]

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(max_length=100, description="EPtrade login username")
    password: str = Field(max_length=200, description="EPtrade login password (encrypted)")
    is_active: bool = Field(default=True, description="Whether this account is currently active")
    last_login_at: Optional[datetime] = Field(default=None, description="Last successful login timestamp")
    created_at: Optional[datetime] = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# ApplyLog model
# ---------------------------------------------------------------------------

class ApplyLog(SQLModel, table=True):
    """Audit log of every apply (申报) operation performed on a booking."""

    __tablename__ = "apply_log"  # type: ignore[assignment]

    id: Optional[int] = Field(default=None, primary_key=True)
    booking_id: int = Field(foreign_key="booking.id", index=True)
    booking_no: str = Field(max_length=50)
    result: str = Field(max_length=20)   # "success" | "fail"
    message: str = Field(default="", max_length=4000)
    created_at: Optional[datetime] = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# Database bootstrapping
# ---------------------------------------------------------------------------

def _get_db_url() -> str:
    """Return the database URL (from Reflex config or default SQLite)."""
    try:
        cfg = rx.config.get_config()
        if cfg and hasattr(cfg, "db_url") and cfg.db_url:
            return str(cfg.db_url)
    except Exception:
        pass
    import os
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f"sqlite:///{os.path.join(base_dir, 'msk_app.db')}"


def create_db_and_tables() -> None:
    """Create all SQLModel tables in the configured database."""
    db_url = _get_db_url()
    engine = create_engine(db_url, echo=False)
    SQLModel.metadata.create_all(engine)


def _get_engine():
    """Return a SQLAlchemy engine."""
    return create_engine(_get_db_url(), echo=False)


def create_default_admin() -> None:
    """Ensure the default admin user exists (username: admin, password: admin123).

    Safe to call multiple times – it will create the user only if the
    ``admin`` account is not already present.
    """
    from sqlmodel import Session

    engine = _get_engine()
    with Session(engine) as session:
        stmt = select(User).where(User.username == "admin")
        existing = session.exec(stmt).first()
        if existing is not None:
            return  # admin already exists – nothing to do

        admin = User(
            username="admin",
            password_hash=hash_password("admin123"),
            role="admin",
            is_active=True,
        )
        session.add(admin)
        session.commit()


# ---------------------------------------------------------------------------
# Convenience initialiser
# ---------------------------------------------------------------------------

def init_db() -> None:
    """One-shot helper: create tables **and** seed the default admin user.

    Typical usage in a Reflex app entry-point::

        from msk_app.models import init_db
        init_db()
    """
    create_db_and_tables()
    create_default_admin()
