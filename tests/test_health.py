"""
Tests for the health check endpoint.

These tests verify that the /health endpoint responds correctly.
In the test environment, we don't have real Redis/Qdrant, so we
test against the app with mocked infrastructure dependencies.
"""

import pytest
from httpx import AsyncClient


class TestHealthEndpoint:
    """Tests for GET /health."""

    @pytest.mark.asyncio
    async def test_health_returns_200(self, client: AsyncClient):
        """Health endpoint should respond with 200 even if some services are degraded."""
        response = await client.get("/health")
        # Health endpoint should always return 200 (it reports status in the body)
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "timestamp" in data
        assert "services" in data
