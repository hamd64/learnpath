"""Tests for the landing page."""

from fastapi.testclient import TestClient


def test_index_returns_ok(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
