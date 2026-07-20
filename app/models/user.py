"""
User SQLAlchemy ORM model.

Represents authenticated users with role-based access control.
Roles: 'user' (default) and 'admin' (elevated privileges).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class User(Base):
    """
    User account model.

    Fields:
    - id: UUID primary key (generated server-side)
    - email: unique, indexed for fast login lookups
    - hashed_password: bcrypt hash, never stores plaintext
    - role: 'user' or 'admin' — controls access to admin endpoints
    - is_active: soft-delete flag (deactivated users can't log in)
    - created_at: account creation timestamp (UTC)
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(
        String(20),
        default="user",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
