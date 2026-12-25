"""Core REST API integration tests: auth merge, manifest, sync idempotency, reset, heatmap, feedback, notify."""

from __future__ import annotations

import gzip
import hashlib
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from softexam_server.models import PublishRelease, SeasonArchive, User, UserDailyActivity, UserQuestionProgress


def _login_user(client, code: str = "dev_alice", **extra):
    payload = {"code": code, **extra}
    resp = client.post("/api/v1/auth/wx-login", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_endpoint(test_env):
    client, _, _ = test_env
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "sqlite"
    assert body["chapters_count"] == 15
    assert body["questions_count"] == 3
    assert body["knowledge_chunks_count"] == 4


def test_wx_login_atomic_guest_merge_and_idempotency(test_env):
    client, app, _ = test_env
    today = date.today().isoformat()

    first = _login_user(
        client,
        code="dev_guest_merger",
        nickname="备考同学",
        merge_id="merge_once_001",
        guest_progress=[
            {
                "question_uid": "q_ch04_test_bcnf_0001",
                "wrong_count": 2,
                "correct_streak": 1,
                "is_flagged": True,
                "is_mastered": False,
                "last_answer": {"52": "C"},
                "last_is_correct": False,
            },
            {
                "question_uid": "q_unknown_stale_9999",
                "wrong_count": 1,
                "correct_streak": 0,
            },
        ],
        guest_daily_activity=[
            {
                "study_date": today,
                "solved_count": 12,
                "correct_count": 9,
                "mock_score": 48,
                "top_chapter_id": 4,
            }
        ],
    )
    assert first["access_token"]
    assert first["merged_summary"]["progress_merged"] == 1
    assert first["merged_summary"]["progress_skipped_unknown"] == 1
    assert first["merged_summary"]["activity_merged"] == 1
    assert first["merged_summary"]["skipped_duplicate_merge"] is False

    # Retry with same merge_id -> must NOT double-count!
    second = _login_user(
        client,
        code="dev_guest_merger",
        merge_id="merge_once_001",
        guest_progress=[
            {
                "question_uid": "q_ch04_test_bcnf_0001",
                "wrong_count": 2,
                "correct_streak": 1,
                "is_flagged": True,
            }
        ],
        guest_daily_activity=[
            {
                "study_date": today,
                "solved_count": 12,
                "correct_count": 9,
                "mock_score": 48,
                "top_chapter_id": 4,
            }
        ],
    )
    assert second["merged_summary"]["skipped_duplicate_merge"] is True
    assert second["merged_summary"]["progress_merged"] == 0

    with app.state.db_manager.SessionLocal() as db:
        prog = db.get(UserQuestionProgress, (first["user"]["id"], "q_ch04_test_bcnf_0001"))
        assert prog is not None
        assert prog.wrong_count == 2
        assert prog.is_flagged is True
        act = db.get(UserDailyActivity, (first["user"]["id"], date.fromisoformat(today)))
        assert act is not None
        assert act.solved_count == 12
        assert act.mock_score == 48


def test_sync_manifest_size_budget_and_canary_routing(test_env):
    client, app, settings = test_env

    # 1. Guest / regular user gets production release (< 3 KB)
    prod_resp = client.get("/api/v1/sync/manifest")
    assert prod_resp.status_code == 200
    assert len(prod_resp.content) < 3072
    prod_data = prod_resp.json()
    assert prod_data["channel"] == "production"
    assert prod_data["globalVersion"] == "2026.05.1"
    assert len(prod_data["chapters"]) == 2
    assert prod_data["vocab"]["cardCount"] == 2

    # 2. Canary OpenID header gets canary release automatically
    canary_header_resp = client.get(
        "/api/v1/sync/manifest", headers={"X-User-OpenID": "dev_openid_canary"}
    )
    assert canary_header_resp.status_code == 200
    assert canary_header_resp.json()["channel"] == "canary"
    assert canary_header_resp.json()["globalVersion"] == "2026.05.2-canary"

    # 3. Logged-in canary user via Bearer JWT gets canary release
    canary_login = _login_user(client, code="dev_canary")
    canary_jwt_resp = client.get(
        "/api/v1/sync/manifest",
        headers={"Authorization": f"Bearer {canary_login['access_token']}"},
    )
    assert canary_jwt_resp.status_code == 200
    assert canary_jwt_resp.json()["channel"] == "canary"

    # 4. Pack download matches sha256 & blocks path traversal
    ch04_sha = next(c["sha256"] for c in prod_data["chapters"] if c["chapterId"] == 4)
    dl_resp = client.get("/api/v1/sync/packs/ch04_v1.json.gz")
    assert dl_resp.status_code == 200
    assert hashlib.sha256(dl_resp.content).hexdigest() == ch04_sha

    # 4b. Decoded JSON mode for WeChat Mini Program wx.request compatibility
    decoded_resp = client.get("/api/v1/sync/packs/ch04_v1.json.gz?decoded=1")
    assert decoded_resp.status_code == 200
    assert decoded_resp.headers["x-pack-gzip-sha256"] == ch04_sha
    assert decoded_resp.headers["x-pack-json-sha256"] == hashlib.sha256(decoded_resp.content).hexdigest()
    assert decoded_resp.json()["chapter_id"] == 4

    bad_dl = client.get("/api/v1/sync/packs/..%2Fmanifest.json")
    assert bad_dl.status_code in (400, 404)

    # 5. Even with ALL 15 chapters populated, manifest stays < 3 KB
    full_15 = {
        "globalVersion": "2026.05.15",
        "minClientVersion": "1.0.0",
        "releaseNotes": "15章全量发布",
        "chapters": [
            {
                "chapterId": i,
                "version": 1,
                "questionCount": 80 + i,
                "sha256": f"{i:02x}" * 32,
                "bundleUrl": f"https://cdn.example.com/rk/p/ch{i:02d}_v1.json.gz",
            }
            for i in range(1, 16)
        ],
        "vocab": {
            "version": 1,
            "cardCount": 503,
            "sha256": "ff" * 32,
            "bundleUrl": "https://cdn.example.com/rk/p/vocab_v1.json.gz",
        },
    }
    with app.state.db_manager.SessionLocal() as db:
        for rel in db.scalars(select(PublishRelease).where(PublishRelease.channel == "production")):
            rel.is_active = False
        db.add(
            PublishRelease(
                channel="production",
                global_version="2026.05.15",
                min_client_version="1.0.0",
                release_notes="15章全量发布",
                manifest_payload=full_15,
                is_active=True,
            )
        )
        db.commit()

    full_resp = client.get("/api/v1/sync/manifest?channel=production")
    assert full_resp.status_code == 200
    assert len(full_resp.json()["chapters"]) == 15
    assert len(full_resp.content) < 3072, f"15-chapter manifest exceeded 3KB: {len(full_resp.content)}B"


def test_progress_sync_idempotency_and_reset_season(test_env):
    client, app, _ = test_env
    auth = _login_user(client, code="dev_syncer")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    today = date.today().isoformat()

    events = [
        {
            "client_event_id": "evt_001",
            "event_type": "answer",
            "question_uid": "q_ch04_test_bcnf_0001",
            "is_correct": False,
            "selected_answer": {"52": "B"},
            "is_flagged": True,
            "study_date": today,
        },
        {
            "client_event_id": "evt_002",
            "event_type": "answer",
            "question_uid": "q_ch10_test_cmmi_0001",
            "is_correct": True,
            "selected_answer": {"29": "C"},
            "study_date": today,
        },
        {
            "client_event_id": "evt_003",
            "event_type": "mock_submit",
            "mock_score": 56,
            "chapter_id": 10,
            "solved_delta": 75,
            "correct_delta": 56,
            "study_date": today,
        },
    ]

    r1 = client.post("/api/v1/progress/sync", headers=headers, json={"events": events})
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["accepted_count"] == 3
    assert d1["duplicate_event_ids"] == []
    assert len(d1["server_progress"]) == 2

    # Replay the EXACT same offline batch -> 100% idempotent!
    r2 = client.post("/api/v1/progress/sync", headers=headers, json={"events": events})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["accepted_count"] == 0
    assert set(d2["duplicate_event_ids"]) == {"evt_001", "evt_002", "evt_003"}

    by_uid = {item["question_uid"]: item for item in d2["server_progress"]}
    assert by_uid["q_ch04_test_bcnf_0001"]["wrong_count"] == 1
    assert by_uid["q_ch04_test_bcnf_0001"]["is_flagged"] is True
    assert by_uid["q_ch10_test_cmmi_0001"]["correct_streak"] == 1

    # Cross-season retake reset: archives snapshot, preserves 15-chapter weak profile, clears queue
    reset_resp = client.post(
        "/api/v1/progress/reset-season",
        headers=headers,
        json={"season_label": "2026-H1", "clear_daily_activity": False},
    )
    assert reset_resp.status_code == 200, reset_resp.text
    reset_data = reset_resp.json()
    assert reset_data["archived_progress_count"] == 2
    assert len(reset_data["weak_chapter_profile"]) == 15
    assert reset_data["weak_chapter_profile"]["4"]["wrong_total"] == 1
    assert reset_data["weak_chapter_profile"]["4"]["weakness_score"] > reset_data["weak_chapter_profile"]["10"]["weakness_score"]

    # Active progress queue must now be empty while User retains weak_chapter_profile
    with app.state.db_manager.SessionLocal() as db:
        remaining = db.scalars(
            select(UserQuestionProgress).where(UserQuestionProgress.user_id == auth["user"]["id"])
        ).all()
        assert remaining == []
        user = db.get(User, auth["user"]["id"])
        assert user is not None
        assert user.weak_chapter_profile["4"]["wrong_total"] == 1
        archives = db.scalars(
            select(SeasonArchive).where(SeasonArchive.user_id == auth["user"]["id"])
        ).all()
        assert len(archives) == 1


def test_heatmap_full_365_days_under_3kb_gzip(test_env):
    client, app, _ = test_env
    auth = _login_user(client, code="dev_heatmap_user")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    user_id = auth["user"]["id"]

    # Populate ALL 365 consecutive days with realistic varying activity + 18 gold-frame mock days
    rng = random.Random(42)
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=364)

    with app.state.db_manager.SessionLocal() as db:
        for offset in range(365):
            d = start + timedelta(days=offset)
            solved = rng.randint(5, 75)
            correct = rng.randint(3, solved)
            mock_score = rng.randint(42, 68) if offset % 20 == 0 else None
            top_ch = rng.randint(1, 15)
            db.add(
                UserDailyActivity(
                    user_id=user_id,
                    study_date=d,
                    solved_count=solved,
                    correct_count=correct,
                    mock_score=mock_score,
                    top_chapter_id=top_ch,
                )
            )
        db.commit()

    resp = client.get("/api/v1/progress/heatmap?range=rolling_365", headers=headers)
    assert resp.status_code == 200, resp.text
    raw_bytes = resp.content
    gz_bytes = gzip.compress(raw_bytes)
    assert len(gz_bytes) < 3072, (
        f"365-day full heatmap gzipped size {len(gz_bytes)}B exceeded 3KB limit!"
    )

    data = resp.json()
    assert data["range"] == "rolling_365"
    assert data["activeDays"] == 365
    assert data["longestStreak"] == 365
    assert data["currentStreak"] == 365
    assert data["mockDaysCount"] == 19
    assert len(data["days"]) == 365

    # Also verify year=YYYY filter
    yr_resp = client.get(f"/api/v1/progress/heatmap?year={today.year}", headers=headers)
    assert yr_resp.status_code == 200
    assert yr_resp.json()["range"] == f"year_{today.year}"


def test_feedback_and_subscribe_endpoints(test_env):
    client, _, _ = test_env

    # Guest can submit errata feedback without login
    fb_guest = client.post(
        "/api/v1/feedback/report",
        json={
            "question_uid": "q_ch04_test_bcnf_0001",
            "report_type": "analysis_unclear",
            "detail": "希望能补充3NF与BCNF的反例对比说明",
            "suggested_answer": "D",
        },
    )
    assert fb_guest.status_code == 201, fb_guest.text
    assert fb_guest.json()["status"] == "pending"

    # Non-existent question returns 404
    fb_missing = client.post(
        "/api/v1/feedback/report",
        json={
            "question_uid": "q_does_not_exist",
            "report_type": "typo",
            "detail": "错别字",
        },
    )
    assert fb_missing.status_code == 404

    # Subscribe quota requires auth & accumulates cleanly
    unauth_sub = client.post(
        "/api/v1/notify/subscribe",
        json={"template_id": "tpl_ebbinghaus_review", "count_delta": 1},
    )
    assert unauth_sub.status_code == 401

    auth = _login_user(client, code="dev_sub_user")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    s1 = client.post(
        "/api/v1/notify/subscribe",
        headers=headers,
        json={"template_id": "tpl_ebbinghaus_review", "count_delta": 1},
    )
    assert s1.status_code == 200
    assert s1.json()["remaining_count"] == 1

    s2 = client.post(
        "/api/v1/notify/subscribe",
        headers=headers,
        json={"template_id": "tpl_ebbinghaus_review", "count_delta": 2},
    )
    assert s2.status_code == 200
    assert s2.json()["remaining_count"] == 3
