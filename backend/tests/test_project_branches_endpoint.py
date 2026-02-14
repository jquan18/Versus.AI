from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_list_branches_requires_auth():
    resp = client.get("/api/projects/123/branches")
    assert resp.status_code in (401, 403)
