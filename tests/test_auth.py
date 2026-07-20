"""
Tests for authentication endpoints.

Tests the full auth flow: signup → login → token usage → refresh.
Uses a real test database to verify actual SQL operations.
"""

import pytest
from httpx import AsyncClient


class TestSignup:
    """Tests for POST /auth/signup."""

    @pytest.mark.asyncio
    async def test_signup_success(self, client: AsyncClient):
        """New user signup should return tokens."""
        response = await client.post(
            "/auth/signup",
            json={
                "email": "newuser@example.com",
                "password": "securepassword123",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_signup_duplicate_email(self, client: AsyncClient):
        """Signup with an already-used email should return 409."""
        # First signup
        await client.post(
            "/auth/signup",
            json={
                "email": "duplicate@example.com",
                "password": "securepassword123",
            },
        )
        # Second signup with same email
        response = await client.post(
            "/auth/signup",
            json={
                "email": "duplicate@example.com",
                "password": "differentpassword",
            },
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_signup_weak_password(self, client: AsyncClient):
        """Signup with a short password should return 422 (validation error)."""
        response = await client.post(
            "/auth/signup",
            json={
                "email": "weakpw@example.com",
                "password": "short",
            },
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_signup_invalid_email(self, client: AsyncClient):
        """Signup with invalid email format should return 422."""
        response = await client.post(
            "/auth/signup",
            json={
                "email": "not-an-email",
                "password": "securepassword123",
            },
        )
        assert response.status_code == 422


class TestLogin:
    """Tests for POST /auth/login."""

    @pytest.mark.asyncio
    async def test_login_success(self, client: AsyncClient):
        """Login with correct credentials should return tokens."""
        # First, create the user
        await client.post(
            "/auth/signup",
            json={
                "email": "logintest@example.com",
                "password": "securepassword123",
            },
        )
        # Then login
        response = await client.post(
            "/auth/login",
            json={
                "email": "logintest@example.com",
                "password": "securepassword123",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient):
        """Login with wrong password should return 401."""
        # Create user first
        await client.post(
            "/auth/signup",
            json={
                "email": "wrongpw@example.com",
                "password": "correctpassword",
            },
        )
        # Try wrong password
        response = await client.post(
            "/auth/login",
            json={
                "email": "wrongpw@example.com",
                "password": "wrongpassword",
            },
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Login with a non-existent email should return 401."""
        response = await client.post(
            "/auth/login",
            json={
                "email": "nobody@example.com",
                "password": "anypassword",
            },
        )
        assert response.status_code == 401


class TestRefresh:
    """Tests for POST /auth/refresh."""

    @pytest.mark.asyncio
    async def test_refresh_success(self, client: AsyncClient):
        """Valid refresh token should return new token pair."""
        # Signup to get tokens
        signup_response = await client.post(
            "/auth/signup",
            json={
                "email": "refreshtest@example.com",
                "password": "securepassword123",
            },
        )
        refresh_token = signup_response.json()["refresh_token"]

        # Use refresh token
        response = await client.post(
            "/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data

    @pytest.mark.asyncio
    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Invalid refresh token should return 401."""
        response = await client.post(
            "/auth/refresh",
            json={"refresh_token": "invalid-token-string"},
        )
        assert response.status_code == 401


class TestAuthMe:
    """Tests for GET /auth/me (protected endpoint)."""

    @pytest.mark.asyncio
    async def test_get_me_authenticated(self, client: AsyncClient, auth_headers):
        """Authenticated user should get their profile."""
        response = await client.get("/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "email" in data
        assert "role" in data
        assert data["role"] == "user"

    @pytest.mark.asyncio
    async def test_get_me_unauthenticated(self, client: AsyncClient):
        """Unauthenticated request should return 403."""
        response = await client.get("/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_invalid_token(self, client: AsyncClient):
        """Invalid token should return 401."""
        response = await client.get(
            "/auth/me",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401
