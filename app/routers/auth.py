"""
Authentication router — signup, login, and token refresh endpoints.

These are the only public (unauthenticated) endpoints besides /health.
All business logic is delegated to AuthService — the router only
handles HTTP concerns (request parsing, response formatting).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.schemas.auth import (
    SignupRequest,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import AuthService
from app.middleware.auth import get_current_user
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/signup", response_model=TokenResponse, status_code=201)
async def signup(
    request: SignupRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user account.

    Returns access and refresh tokens on successful registration.
    """
    service = AuthService(db)
    user, access_token, refresh_token = await service.signup(
        email=request.email,
        password=request.password,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate with email and password.

    Returns access and refresh tokens on successful login.
    """
    service = AuthService(db)
    user, access_token, refresh_token = await service.login(
        email=request.email,
        password=request.password,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Exchange a valid refresh token for new tokens.

    The old refresh token is invalidated (rotation).
    """
    service = AuthService(db)
    access_token, refresh_token = await service.refresh(
        refresh_token=request.refresh_token,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    user: User = Depends(get_current_user),
):
    """Get the current authenticated user's profile."""
    return UserResponse.model_validate(user)
