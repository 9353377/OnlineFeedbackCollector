import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as app_module  # noqa: E402


@pytest.fixture
def client():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    app_module.app.config.update(DATABASE=path, TESTING=True, RATE_LIMIT_ENABLED=False, API_KEY="k123")
    app_module.init_db()
    with app_module.app.test_client() as c:
        yield c
    os.remove(path)


GOOD = {"name": "Asha Rao", "email": "asha@example.com", "rating": 5, "comments": "Really helpful sessions."}


def login(client):
    with client.session_transaction() as s:
        s["_csrf"] = "tok"
    return client.post("/admin-login", data={"username": "admin", "password": "admin123", "_csrf": "tok"})


def test_pages_load(client):
    assert client.get("/").status_code == 200
    assert client.get("/admin-login").status_code == 200


def test_submit_json_and_form(client):
    r = client.post("/submit-feedback", json=GOOD)
    assert r.status_code == 201 and r.get_json()["ok"]
    r = client.post("/submit-feedback", data=GOOD)
    assert r.status_code == 302


def test_validation_rejects_bad_input(client):
    bad = dict(GOOD, email="nope", rating=9, comments="x")
    r = client.post("/submit-feedback", json=bad)
    assert r.status_code == 400
    assert set(r.get_json()["errors"]) == {"email", "rating", "comments"}


def test_honeypot_stores_nothing(client):
    client.post("/submit-feedback", json=dict(GOOD, website="spam.example"))
    login(client)
    assert client.get("/api/feedback").get_json()["count"] == 0


def test_admin_requires_login(client):
    assert client.get("/admin-dashboard").status_code == 302
    assert client.get("/export-csv").status_code == 302
    assert client.get("/api/feedback").status_code == 401


def test_wrong_password(client):
    with client.session_transaction() as s:
        s["_csrf"] = "tok"
    r = client.post("/admin-login", data={"username": "admin", "password": "bad", "_csrf": "tok"})
    assert r.status_code == 200 and b"Wrong username" in r.data


def test_dashboard_stats_filter_export_api_delete(client):
    for rating in (5, 4, 1):
        client.post("/submit-feedback", json=dict(GOOD, rating=rating, comments="=SUM(A1) rating %d" % rating))
    assert login(client).status_code == 302

    page = client.get("/admin-dashboard")
    assert page.status_code == 200 and b"Total feedback" in page.data
    assert b"3.33" in page.data  # (5+4+1)/3 average

    assert b"1 entry" in client.get("/admin-dashboard?rating=1").data

    csv_resp = client.get("/export-csv")
    assert csv_resp.mimetype == "text/csv"
    body = csv_resp.get_data(as_text=True)
    assert body.splitlines()[0] == "id,name,email,rating,comments,date_submitted"
    assert "'=SUM(A1)" in body  # formula injection neutralised

    api = client.get("/api/feedback").get_json()
    assert api["count"] == 3 and api["summary"]["average_rating"] == 3.33

    with client.session_transaction() as s:
        s["_csrf"] = "tok"
    assert client.post("/admin/delete/1", data={"_csrf": "tok"}).status_code == 302
    assert client.get("/api/feedback").get_json()["count"] == 2


def test_api_key_access(client):
    client.post("/submit-feedback", json=GOOD)
    assert client.get("/api/feedback", headers={"X-API-Key": "k123"}).status_code == 200
    assert client.get("/api/feedback", headers={"X-API-Key": "wrong"}).status_code == 401


def test_delete_needs_csrf(client):
    client.post("/submit-feedback", json=GOOD)
    login(client)
    assert client.post("/admin/delete/1", data={}).status_code == 400
