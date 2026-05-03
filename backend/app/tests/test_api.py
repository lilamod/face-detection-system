"""Integration tests for the three primary API endpoints."""

import pytest
import pytest_asyncio
from httpx import AsyncClient

from app.tests.conftest import make_jpeg


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ingest_invalid_content_type(client: AsyncClient):
    """Non-image content-type must be rejected with 415."""
    r = await client.post(
        "/api/v1/ingest/test-session",
        content=b"not-an-image",
        headers={"content-type": "text/plain"},
    )
    assert r.status_code == 415


@pytest.mark.asyncio
async def test_ingest_empty_body(client: AsyncClient):
    r = await client.post(
        "/api/v1/ingest/test-session",
        content=b"",
        headers={"content-type": "image/jpeg"},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_ingest_valid_frame(client: AsyncClient):
    """Valid JPEG frame must be accepted (202) and return JSON."""
    jpeg = make_jpeg()
    r = await client.post(
        "/api/v1/ingest/sess-001?frame_number=0",
        content=jpeg,
        headers={"content-type": "image/jpeg"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["session_id"] == "sess-001"
    assert "roi" in body


@pytest.mark.asyncio
async def test_roi_endpoint_empty_session(client: AsyncClient):
    """No ROIs yet → should return empty list (not 404)."""
    r = await client.get("/api/v1/roi/nonexistent-session")
    assert r.status_code == 200
    assert r.json()["count"] == 0


@pytest.mark.asyncio
async def test_roi_latest_404(client: AsyncClient):
    r = await client.get("/api/v1/roi/no-such-session/latest")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_ingest_session_id_validation(client: AsyncClient):
    """Session IDs with illegal characters must be rejected."""
    jpeg = make_jpeg()
    r = await client.post(
        "/api/v1/ingest/bad session!",
        content=jpeg,
        headers={"content-type": "image/jpeg"},
    )
    assert r.status_code == 422  # FastAPI validation error


@pytest.mark.asyncio
async def test_stream_endpoint_responds(client: AsyncClient):
    """Stream endpoint must return 200 with correct content-type."""
    # We can't easily consume streaming in httpx test client but we can
    # verify the response headers.
    async with client.stream("GET", "/api/v1/stream/sess-stream") as r:
        assert r.status_code == 200
        assert "multipart/x-mixed-replace" in r.headers["content-type"]
