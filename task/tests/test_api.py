"""HTTP API 契约、缓存命中与写后失效。"""

from __future__ import annotations

from task.tests.conftest import make_client


def test_health_and_unknown_patient_404(client, solution):
    assert client.get("/health").status_code == 200
    resp = client.get("/api/v1/patients/999999/summary")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "patient_not_found"


def test_summary_endpoint_matches_database(client, db_engine, solution):
    from task.tests.support import oracle_summary
    from sqlalchemy import text

    resp = client.get("/api/v1/patients/1/summary")
    assert resp.status_code == 200
    body = resp.json()
    with db_engine.connect() as conn:
        expected = oracle_summary(conn, 1)
    assert body["id"] == 1
    assert (body["obs_count"], body["last_obs_ts"]) == expected


def test_batch_endpoint_returns_items_and_missing(client):
    resp = client.post(
        "/api/v1/patients/summaries",
        json={"patient_ids": [1, 2, 3, 999999, 2]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body["items"]) == {"1", "2", "3"}
    assert body["missing_ids"] == [999999]
    assert body["items"]["2"]["id"] == 2


def test_batch_endpoint_empty_payload(client):
    resp = client.post("/api/v1/patients/summaries", json={"patient_ids": []})
    assert resp.status_code == 200
    assert resp.json() == {"items": {}, "missing_ids": []}


def test_post_observation_201_and_summary_updated(client):
    before = client.get("/api/v1/patients/1/summary").json()
    resp = client.post(
        "/api/v1/observations",
        json={
            "observation_id": 900001,
            "patient_id": 1,
            "encounter_id": 1,
            "code": "HR",
            "value": 71.5,
            "unit": "bpm",
            "observed_at": "2099-01-01T00:00:00Z",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "recorded"
    assert body["summary"]["obs_count"] == before["obs_count"] + 1
    assert body["summary"]["last_obs_ts"] == "2099-01-01T00:00:00Z"

    after = client.get("/api/v1/patients/1/summary").json()
    assert after["obs_count"] == before["obs_count"] + 1
    assert after["last_obs_ts"] == "2099-01-01T00:00:00Z"


def test_post_observation_unknown_patient_404(client):
    resp = client.post(
        "/api/v1/observations",
        json={
            "observation_id": 900002,
            "patient_id": 999999,
            "encounter_id": 1,
            "code": "HR",
            "value": 71.5,
            "unit": "bpm",
            "observed_at": "2099-01-01T00:00:00Z",
        },
    )
    assert resp.status_code == 404


def test_post_observation_unknown_encounter_400(client):
    resp = client.post(
        "/api/v1/observations",
        json={
            "observation_id": 900003,
            "patient_id": 1,
            "encounter_id": 999999,
            "code": "HR",
            "value": 71.5,
            "unit": "bpm",
            "observed_at": "2099-01-01T00:00:00Z",
        },
    )
    assert resp.status_code == 400


def test_detail_endpoint_bounded_recent(db_engine, solution, settings):
    client = make_client(db_engine, solution, settings_obj=settings)
    resp = client.get("/api/v1/patients/2/detail")
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["id"] == 2
    assert len(body["recent_observations"]) == settings.recent_obs_limit


def test_summary_and_detail_cache_keys_do_not_collide(db_engine, solution, settings):
    client = make_client(db_engine, solution, settings_obj=settings)
    summary = client.get("/api/v1/patients/5/summary")
    assert summary.status_code == 200
    assert "recent_observations" not in summary.json()

    detail = client.get("/api/v1/patients/5/detail")
    assert detail.status_code == 200
    body = detail.json()
    assert body["summary"]["id"] == 5
    assert len(body["recent_observations"]) == settings.recent_obs_limit

    summary_again = client.get("/api/v1/patients/5/summary")
    assert summary_again.status_code == 200
    assert "recent_observations" not in summary_again.json()
    assert summary_again.json()["id"] == 5


def test_summary_cache_hit_avoids_db_and_write_invalidates(db_engine, solution, settings, counter):
    client = make_client(db_engine, solution, settings_obj=settings)
    counter.reset()
    first = client.get("/api/v1/patients/4/summary")
    assert first.status_code == 200
    first_queries = counter.count
    assert first_queries >= 1

    counter.reset()
    second = client.get("/api/v1/patients/4/summary")
    assert second.status_code == 200
    assert second.json() == first.json()
    assert counter.count == 0  # 命中缓存，0 条 SQL

    before_count = first.json()["obs_count"]
    post = client.post(
        "/api/v1/observations",
        json={
            "observation_id": 900004,
            "patient_id": 4,
            "encounter_id": 7,
            "code": "HR",
            "value": 80.0,
            "unit": "bpm",
            "observed_at": "2099-02-02T00:00:00Z",
        },
    )
    assert post.status_code == 201

    counter.reset()
    third = client.get("/api/v1/patients/4/summary")
    assert third.status_code == 200
    assert third.json()["obs_count"] == before_count + 1
    assert counter.count >= 1  # 写后失效，必须回源
