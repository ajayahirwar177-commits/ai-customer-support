"""
Authentication service — business logic for signup, login, and token refresh.

This is where the "intelligence" lives:
- Password validation and hashing
- Token generation and verification
- Error handling for duplicate emails, wrong passwords, etc.

The service depends on UserRepository (data access) and security utils,
making it fully unit-testable with mocked dependencies.
"""

import uuid
from typing import Tuple

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.repositories.user import UserRepository
from app.models.user import User


class AuthService:
    """Handles authentication business logic."""

    def __init__(self, db: AsyncSession):
        self.repo = UserRepository(db)

    async def signup(self, email: str, password: str) -> Tuple[User, str, str]:
        """
        Register a new user.

        Returns: (user, access_token, refresh_token)
        Raises: HTTPException 409 if email already exists
        """
        # Check for duplicate email
        existing = await self.repo.get_by_email(email)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        # Hash password and create user
        hashed = hash_password(password)
        user = await self.repo.create(email=email, hashed_password=hashed)

        # Generate tokens
        token_data = {"sub": str(user.id), "role": user.role}
        access_token = create_access_token(token_data)
        refresh_token = create_refresh_token(token_data)

        return user, access_token, refresh_token

    async def login(self, email: str, password: str) -> Tuple[User, str, str]:
        """
        Authenticate a user with email and password.

        Returns: (user, access_token, refresh_token)
        Raises: HTTPException 401 if credentials are invalid
        """
        user = await self.repo.get_by_email(email)
        if not user or not verify_password(password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated",
            )

        token_data = {"sub": str(user.id), "role": user.role}
        access_token = create_access_token(token_data)
        refresh_token = create_refresh_token(token_data)

        return user, access_token, refresh_token

    async def refresh(self, refresh_token: str) -> Tuple[str, str]:
        """
        Exchange a valid refresh token for a new access + refresh token pair.

        Returns: (new_access_token, new_refresh_token)
        Raises: HTTPException 401 if refresh token is invalid or expired
        """
        payload = decode_token(refresh_token)
        if not payload or payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
            )

        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )

        # Verify user still exists and is active
        user = await self.repo.get_by_id(uuid.UUID(user_id))
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or deactivated",
            )

        token_data = {"sub": str(user.id), "role": user.role}
        new_access = create_access_token(token_data)
        new_refresh = create_refresh_token(token_data)

        return new_access, new_refresh
