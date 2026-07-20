"""
User repository — data access layer for User model.

Repositories handle raw database operations only. No business logic,
no password hashing, no token generation — that belongs in services.
"""

import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Data access methods for the User model."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, email: str, hashed_password: str, role: str = "user") -> User:
        """Insert a new user into the database."""
        user = User(
            email=email,
            hashed_password=hashed_password,
            role=role,
        )
        self.db.add(user)
        await self.db.flush()  # flush to get the generated ID without committing
        await self.db.refresh(user)
        return user

    async def get_by_email(self, email: str) -> Optional[User]:
        """Look up a user by email address."""
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        """Look up a user by UUID."""
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def count(self) -> int:
        """Count total users (for admin stats)."""
        from sqlalchemy import func
        result = await self.db.execute(
            select(func.count()).select_from(User)
        )
        return result.scalar_one()
