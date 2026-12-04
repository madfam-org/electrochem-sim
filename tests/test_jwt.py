from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from services.api import auth_service
from services.api.janua_auth import verify_janua_token
from services.api.main import app


@pytest.mark.parametrize("token", ["malformed", "one.two.three"])
def test_malformed_bearer_token_is_rejected(token):
    client = TestClient(app)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert verify_janua_token(token) is None


def test_access_token_round_trip(monkeypatch):
    user = SimpleNamespace(
        id="usr_fixture",
        username="fixture-user",
        email="fixture@example.com",
        full_name="Fixture User",
        role="user",
        is_active=True,
        is_superuser=False,
    )

    def get_user(_db, user_id):
        assert user_id == user.id
        return user

    monkeypatch.setattr(auth_service.AuthService, "get_user_by_id", get_user)
    client = TestClient(app)
    token = auth_service.create_access_token({"sub": user.id})
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["username"] == user.username
