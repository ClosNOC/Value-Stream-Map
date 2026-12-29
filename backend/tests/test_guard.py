"""Who may talk to the program (docs/Security.md)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vsm.api import guard
from vsm.api.app import create_app
from vsm.api.guard import KEY_HEADER, Access
from vsm.launch import listen
from vsm.persistence.store import Store

@pytest.fixture()
def access():
    return Access()


@pytest.fixture()
def locked(store, tmp_path, access):
    (tmp_path / "index.html").write_text("<p>the page</p>", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("secret", encoding="utf-8")
    return TestClient(create_app(store, web_dir=tmp_path, access=access), base_url="http://127.0.0.1:8321")


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8321", "localhost.evil.example", "127.0.0.1.evil.example",
                                  "x@127.0.0.1", "127.0.0.1/x", "", "0.0.0.0:8321", "192.168.1.5"])
def test_a_name_that_is_not_this_computer_is_refused(client, host):
    assert client.get("/api/models", headers={"host": host}).status_code == 421


@pytest.mark.parametrize("headers", [{"origin": "https://evil.example"}, {"origin": "null"},
                                     {"origin": "http://localhost:3000"}, {"origin": "https://localhost"},
                                     {"sec-fetch-site": "cross-site"}, {"sec-fetch-site": "same-site"}])
def test_another_website_can_neither_read_nor_change_anything(client, headers):
    assert client.get("/api/models", headers=headers).status_code == 403
    assert client.post("/api/models/x/archive", headers=headers).status_code == 403
    assert client.get("/api/models", headers={"origin": "http://localhost", "sec-fetch-site": "same-origin"}).status_code == 200


def test_nothing_opens_without_the_key(locked, access):
    assert locked.get("/api/models").status_code == 401 and locked.get("/api/session").status_code == 401
    assert locked.get("/api/models", headers={KEY_HEADER: "wrong"}).status_code == 401
    assert locked.get("/api/models", headers={KEY_HEADER: access.code}).status_code == 401
    assert locked.get("/api/models", params={"key": access.key}).status_code == 401
    assert locked.get("/api/models", cookies={"vsm_key": access.key}).status_code == 401
    assert locked.get("/api/models", headers={KEY_HEADER: access.key}).status_code == 200


def test_the_code_works_once_and_not_for_long(locked, access, monkeypatch):
    assert locked.post("/api/session", json={"code": "wrong"}).status_code == 401
    r = locked.post("/api/session", json={"code": access.code})
    assert r.json() == {"key": access.key} and "set-cookie" not in r.headers
    assert locked.post("/api/session", json={"code": access.code}).status_code == 401
    late = Access()
    monkeypatch.setattr(guard.time, "monotonic", lambda: late._until + 1)
    assert late.redeem(late.code) is None
    assert Access().key != access.key  # another run, another key


def test_the_page_folder_is_all_that_is_served(locked):
    assert "the page" in locked.get("/").text
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%5csecret.txt", "/%2e%2e%2fsecret.txt"):
        assert "secret" not in locked.get(path).text


def test_every_answer_tells_the_browser_to_be_strict(locked):
    for path in ("/", "/api/models", "/api/health"):
        h = locked.get(path).headers
        assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and h["referrer-policy"] == "no-referrer"
        assert "access-control-allow-origin" not in h
    assert locked.get("/api/models").headers["cache-control"] == "no-store"
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert TestClient(create_app(Store("sqlite://")), base_url="http://localhost").get(path).status_code == 404


def test_a_file_that_is_far_too_large_is_refused(client, monkeypatch):
    monkeypatch.setattr(guard, "MAX_BODY", 1000)
    assert client.post("/api/import", content=b"x" * 1001).status_code == 413
    assert client.post("/api/import", content=(b"x" * 400 for _ in range(5))).status_code == 413  # no length given


def _map(steps=1, **step):
    nodes = [{"id": f"s{i}", "type": "Activity", "name": f"Step {i}", **step} for i in range(steps)]
    edges = [{"id": f"e{i}", "type": "WorkFlow", "source": f"s{i}", "target": f"s{i + 1}"} for i in range(steps - 1)]
    return {"format": "vsm-model", "format_version": 1, "name": "Bad", "value_stream": {
        "name": "Bad", "request": "r", "deliverable": "d", "customer": "c"}, "graph": {"nodes": nodes, "edges": edges}}


@pytest.mark.parametrize("value", ["1e400", "1e308", "1e10", "1e-300", "NaN", "-Infinity"])
def test_a_number_nobody_can_mean_is_refused_and_nothing_breaks(client, value):
    import json
    text = json.dumps(_map(lead_time={"value": 7777, "unit": "day"})).replace("7777", value)
    before = len(client.get("/api/models").json())
    assert client.post("/api/import", content=text, headers={"content-type": "application/json"}).status_code in (400, 422)
    assert len(client.get("/api/models").json()) == before
    assert client.get("/api/company").status_code == client.get("/api/company/export").status_code == 200


def test_the_largest_numbers_that_are_allowed_can_be_shown(client):
    r = client.post("/api/import", json=_map(20, lead_time={"value": 1e9, "unit": "day"}, process_time={"value": 1e-9, "unit": "min"}))
    assert r.status_code == 201 and client.get(f"/api/versions/{r.json()['version_id']}").status_code == 200
    client.post(f"/api/models/{r.json()['model_id']}/archive")


def test_a_map_with_far_too_many_steps_is_refused(client):
    r = client.post("/api/import", json=_map(1001))
    assert r.status_code == 422 and "1000" in r.text


def test_a_map_that_cannot_be_worked_out_is_not_stored(client, monkeypatch):
    from vsm.api import app
    monkeypatch.setattr(app, "analyze", lambda *_: 1 / 0)
    before = len(client.get("/api/models").json())
    sent = {"format": "vsm-company", "format_version": 1, "name": "x", "streams": [{"key": "a", "document": _map()}]}
    assert client.post("/api/import", json=_map()).status_code == 422
    assert client.post("/api/company/import", json=sent).status_code == 422
    assert len(client.get("/api/models").json()) == before


def test_it_listens_on_this_computer_only_and_moves_when_the_port_is_taken():
    a = listen(0)
    port = a.getsockname()[1]
    a.listen()
    b = listen(port)
    assert a.getsockname()[0] == b.getsockname()[0] == "127.0.0.1" and b.getsockname()[1] != port
    a.close()
    b.close()


def test_feedback_is_kept_until_it_is_taken_out(client):
    assert client.post("/api/feedback", json={"kind": "idea", "page": "Home", "text": "  "}).status_code == 422
    assert client.post("/api/feedback", json={"kind": "spam", "page": "Home", "text": "x"}).status_code == 422
    assert client.post("/api/feedback", json={"kind": "confusing", "page": "Home", "text": " Where do I start? "}).status_code == 204
    [f] = client.get("/api/feedback").json()
    assert (f["kind"], f["page"], f["text"]) == ("confusing", "Home", "Where do I start?") and f["at"].endswith("+00:00")
    assert client.delete(f"/api/feedback/{f['id']}").status_code == 204
    assert client.get("/api/feedback").json() == []


def test_the_maps_are_still_there_after_a_restart(tmp_path):
    url = f"sqlite:///{(tmp_path / 'a' / 'maps.db').as_posix()}"
    first = Store(url)
    first.create_schema()
    first.add_feedback("good", "Home", "Kept")
    first.engine.dispose()
    second = Store(url)
    second.create_schema()
    assert [f["text"] for f in second.list_feedback()] == ["Kept"]
    second.engine.dispose()


def test_two_people_saving_at_once_lose_nothing(store):
    from concurrent.futures import ThreadPoolExecutor
    before = len(store.audit_log(100_000))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: store.record("t", "test", str(n)), range(200)))
    assert len(store.audit_log(100_000)) == before + 200
