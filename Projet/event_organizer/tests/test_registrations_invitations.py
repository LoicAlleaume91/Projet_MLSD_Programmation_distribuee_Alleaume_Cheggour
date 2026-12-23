"""Regression: registrations service starts and sends an invitation."""
import importlib
import os
import sys
from pathlib import Path

import jwt
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "services" / "registrations"

def test_invitations_work_after_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + str(tmp_path / "registrations.sqlite"))
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("EVENTS_URL", "http://events:8000")
    monkeypatch.syspath_prepend(str(SERVICE))
    # This isolated module import reproduces the real uvicorn startup.
    for key in list(sys.modules):
        if key == "app" or key.startswith("app."):
            del sys.modules[key]
    app_module = importlib.import_module("app.main")
    client = TestClient(app_module.app)
    assert client.get("/health").json() == {"status": "ok"}
    class FakeResponse:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return [1]
    monkeypatch.setattr(app_module.httpx, "get", lambda *args, **kwargs: FakeResponse())
    token = jwt.encode({"sub": "1"}, "test-secret", algorithm="HS256")
    response = client.post("/invitations/123", json={"invitee_id": 2}, headers={"Authorization": "Bearer " + token})
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    duplicate = client.post("/invitations/123", json={"invitee_id": 2}, headers={"Authorization": "Bearer " + token})
    assert duplicate.status_code == 409
