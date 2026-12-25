"""Step 4 integration tests: Admin API, split-screen preview, 2-stage dedup import,
Canary->Production->Rollback (5-release retention), feedback thank-you notifications,
and 20:00 Ebbinghaus WeChat subscription reminders with daily cap."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pymupdf
from PIL import Image
from sqlalchemy import select

from softexam_server.jobs.reminders import run_ebbinghaus_reminders
from softexam_server.models import (
    Question,
    RagExplainCache,
    SubscribeQuota,
    User,
    UserQuestionProgress,
)

ADMIN_HEADERS = {"X-Admin-Key": "test-admin-secret"}


def _login_user(client, code: str = "dev_alice", **extra):
    resp = client.post("/api/v1/auth/wx-login", json={"code": code, **extra})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_admin_auth_and_console_ui(test_env):
    client, _, _ = test_env

    # Admin UI HTML is accessible and includes Enter / E / S shortcuts
    ui_resp = client.get("/admin")
    assert ui_resp.status_code == 200
    assert "左右分屏" in ui_resp.text
    assert 'ev.key === "Enter"' in ui_resp.text
    assert 'ev.key === "e"' in ui_resp.text
    assert 'ev.key === "s"' in ui_resp.text

    # Missing or wrong Admin key rejected with 401
    assert client.get("/api/v1/admin/questions").status_code == 401
    assert (
        client.get("/api/v1/admin/questions", headers={"X-Admin-Key": "wrong-key"}).status_code
        == 401
    )

    # Both X-Admin-Key and Authorization: Bearer ADMIN_API_KEY accepted
    r1 = client.get("/api/v1/admin/questions", headers=ADMIN_HEADERS)
    assert r1.status_code == 200
    assert r1.json()["total"] == 3

    r2 = client.get(
        "/api/v1/admin/questions",
        headers={"Authorization": "Bearer test-admin-secret"},
    )
    assert r2.status_code == 200
    assert r2.json()["total"] == 3


def test_admin_source_preview_pdf_asset_fallback_and_graceful_missing(test_env):
    client, app, settings = test_env
    uid = "q_ch04_test_bcnf_0001"

    # 1. Missing raw PDF & no local asset -> graceful 404 JSON message
    r_miss = client.get(f"/api/v1/admin/questions/{uid}/source-preview", headers=ADMIN_HEADERS)
    assert r_miss.status_code == 404
    assert "源 PDF 未找到" in r_miss.json()["detail"]

    # 2. Fallback to extracted diagram asset when raw PDF is absent
    asset_rel = "assets/ch04/diagram_fallback.png"
    asset_path = settings.packs_dir.parent / asset_rel
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), color=(24, 120, 220)).save(asset_path, format="PNG")
    with app.state.db_manager.SessionLocal() as db:
        q = db.get(Question, uid)
        assert q is not None
        q.diagram_urls = [asset_rel]
        db.commit()

    r_asset = client.get(f"/api/v1/admin/questions/{uid}/source-preview", headers=ADMIN_HEADERS)
    assert r_asset.status_code == 200
    assert r_asset.headers["x-preview-source"] == "asset"
    assert r_asset.headers["content-type"] == "image/png"
    assert len(r_asset.content) > 50

    # 3. Real read-only chapter PDF takes precedence and renders PNG & WebP
    ch04_dir = settings.raw_data_dir / "4数据库（固定6分）"
    ch04_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = ch04_dir / "数据库真题.pdf"
    doc = pymupdf.open()
    for pno in range(1, 15):
        page = doc.new_page()
        page.insert_text((72, 72), f"Softexam Ch04 Question Page {pno}")
    doc.save(str(pdf_path))
    doc.close()

    r_pdf_png = client.get(
        f"/api/v1/admin/questions/{uid}/source-preview?page=12&format=png",
        headers=ADMIN_HEADERS,
    )
    assert r_pdf_png.status_code == 200
    assert r_pdf_png.headers["x-preview-source"] == "pdf"
    assert r_pdf_png.headers["x-preview-page"] == "12"
    assert r_pdf_png.headers["content-type"] == "image/png"
    assert r_pdf_png.content[:4] == b"\x89PNG"

    r_pdf_webp = client.get(
        f"/api/v1/admin/questions/{uid}/source-preview?page=12&format=webp",
        headers=ADMIN_HEADERS,
    )
    assert r_pdf_webp.status_code == 200
    assert r_pdf_webp.headers["content-type"] == "image/webp"
    assert r_pdf_webp.content[:4] == b"RIFF"


def test_admin_patch_question_preserves_uid_and_invalidates_rag_cache(test_env):
    client, app, _ = test_env
    uid = "q_ch04_test_bcnf_0001"

    # Prime RAG explain cache first
    rag_r1 = client.post("/api/v1/rag/explain", json={"question_uid": uid, "followup": "default"})
    assert rag_r1.status_code == 200
    assert rag_r1.json()["cache_hit"] is False

    # Patch stem & status
    patch_resp = client.patch(
        f"/api/v1/admin/questions/{uid}",
        headers=ADMIN_HEADERS,
        json={
            "shared_stem": "若关系模式R中每个非平凡函数依赖的决定因素均包含候选码，则R最高属于（52）范式。",
            "status": "published",
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    updated = patch_resp.json()
    assert updated["uid"] == uid
    assert updated["version"] == 2
    assert updated["status"] == "published"

    # RagExplainCache should have been invalidated by content edit
    with app.state.db_manager.SessionLocal() as db:
        cached = db.get(RagExplainCache, (uid, "default"))
        assert cached is None


def test_admin_import_exact_hash_and_vector_near_duplicate_detection(test_env):
    client, app, _ = test_env

    # 1. Exact duplicate of q_ch04_test_bcnf_0001 (only differing in whitespace/exam prefix/punctuation)
    # 2. Near-duplicate of q_ch04_test_bcnf_0001 (cosine > 0.93 -> must land in draft with suspected_duplicate flag)
    # 3. Completely brand-new Ch04 question -> published
    payload = {
        "chapter_id": 4,
        "source_name": "2025外部真题库",
        "questions": [
            {
                "topic_name": "规范化与BCNF",
                "shared_stem": "2023年下半年 第52题 若关系模式R中每一个决定因素都包含候选码，则R最高属于(99)范式？",
                "sub_questions": [
                    {
                        "label": "52",
                        "options": ["1NF", "2NF", "3NF", "BCNF"],
                        "answer": "D",
                        "analysis": "重复测试",
                    }
                ],
            },
            {
                "topic_name": "规范化与BCNF",
                "shared_stem": "若关系模式R中每一个决定因素都包含候选码，则关系模式R最高属于（52）范式。",
                "sub_questions": [
                    {
                        "label": "52",
                        "options": ["1NF", "2NF", "3NF", "BCNF"],
                        "answer": "D",
                        "analysis": "疑似重复测试",
                    }
                ],
            },
            {
                "topic_name": "索引与B+树",
                "shared_stem": "在关系数据库物理设计中，B+树索引的所有叶子节点通过指针顺序链接，这最有利于提高（60）查询效率。",
                "sub_questions": [
                    {
                        "label": "60",
                        "options": ["范围查询", "哈希定位", "全文倒排", "事务日志回滚"],
                        "answer": "A",
                        "analysis": "B+树叶子节点有序链表非常适合区间范围扫描。",
                    }
                ],
            },
        ],
    }

    resp = client.post("/api/v1/admin/import", headers=ADMIN_HEADERS, json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["received_count"] == 3
    assert data["exact_duplicate_count"] == 1
    assert data["exact_duplicates"][0]["matched_uid"] == "q_ch04_test_bcnf_0001"
    assert data["suspected_duplicate_count"] == 1
    assert data["suspected_duplicates"][0]["matched_uid"] == "q_ch04_test_bcnf_0001"
    assert data["suspected_duplicates"][0]["similarity"] > 0.93
    assert data["imported_count"] == 2
    assert data["draft_count"] == 1
    assert data["published_count"] == 1

    # Verify the suspected duplicate actually landed in draft with quality_flag
    with app.state.db_manager.SessionLocal() as db:
        draft_qs = db.scalars(select(Question).where(Question.status == "draft")).all()
        assert len(draft_qs) == 1
        assert any(f.startswith("suspected_duplicate:") for f in draft_qs[0].quality_flags)


def test_publish_canary_production_rollback_and_5_snapshot_retention(test_env):
    client, app, settings = test_env

    # Create a user with active progress bound to immutable question_uid
    auth = _login_user(client, code="dev_progress_keeper")
    user_headers = {"Authorization": f"Bearer {auth['access_token']}"}
    sync_r = client.post(
        "/api/v1/progress/sync",
        headers=user_headers,
        json={
            "events": [
                {
                    "client_event_id": "evt_keep_001",
                    "event_type": "answer",
                    "question_uid": "q_ch04_test_bcnf_0001",
                    "is_correct": False,
                    "is_flagged": True,
                }
            ]
        },
    )
    assert sync_r.status_code == 200

    # 1. Publish a Canary release -> only canary OpenID sees it; production stays at 2026.05.1
    pub_canary = client.post(
        "/api/v1/admin/publish",
        headers=ADMIN_HEADERS,
        json={
            "mode": "canary",
            "target_version": "2026.05.10-canary",
            "release_notes": "灰度测试版",
        },
    )
    assert pub_canary.status_code == 200, pub_canary.text
    assert pub_canary.json()["channel"] == "canary"
    assert pub_canary.json()["manifest_bytes"] < 3072

    m_prod = client.get("/api/v1/sync/manifest")
    assert m_prod.json()["globalVersion"] == "2026.05.1"
    m_canary = client.get(
        "/api/v1/sync/manifest", headers={"X-User-OpenID": "dev_openid_canary"}
    )
    assert m_canary.json()["globalVersion"] == "2026.05.10-canary"

    # 2. Publish 6 sequential Production versions to verify retention of latest 5 prod disk snapshots
    for seq in range(2, 8):
        ver = f"2026.05.{seq}"
        res = client.post(
            "/api/v1/admin/publish",
            headers=ADMIN_HEADERS,
            json={
                "mode": "production",
                "target_version": ver,
                "release_notes": f"生产发布 {ver}",
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["global_version"] == ver
        assert res.json()["manifest_bytes"] < 3072

    rels = client.get("/api/v1/admin/releases", headers=ADMIN_HEADERS).json()
    assert rels["active_production_version"] == "2026.05.7"
    assert rels["active_canary_version"] == "2026.05.10-canary"
    # Latest 5 production versions (2026.05.7 .. 2026.05.3) + active canary on disk; 2026.05.2 pruned
    prod_snaps_on_disk = [s for s in rels["retained_disk_snapshots"] if "canary" not in s]
    assert len(prod_snaps_on_disk) == 5
    assert "2026.05.2" not in prod_snaps_on_disk
    assert "2026.05.7" in prod_snaps_on_disk
    assert "2026.05.3" in prod_snaps_on_disk

    # 3. 3-second atomic rollback to previous version (2026.05.6) and verify ZERO progress loss
    rb = client.post(
        "/api/v1/admin/publish",
        headers=ADMIN_HEADERS,
        json={"mode": "rollback", "target_version": "2026.05.5", "channel": "production"},
    )
    assert rb.status_code == 200, rb.text
    rb_data = rb.json()
    assert rb_data["mode"] == "rollback"
    assert rb_data["global_version"] == "2026.05.5"
    assert rb_data["previous_version"] == "2026.05.7"
    assert rb_data["elapsed_ms"] < 3000

    assert client.get("/api/v1/sync/manifest?channel=production").json()["globalVersion"] == "2026.05.5"

    # Verify user progress is 100% untouched after rollback
    with app.state.db_manager.SessionLocal() as db:
        prog = db.get(UserQuestionProgress, (auth["user"]["id"], "q_ch04_test_bcnf_0001"))
        assert prog is not None
        assert prog.wrong_count == 1
        assert prog.is_flagged is True


def test_feedback_resolve_sends_thank_you_notification_and_mark_read(test_env):
    client, _, _ = test_env
    auth = _login_user(client, code="dev_reporter")
    user_headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # User submits feedback report
    fb = client.post(
        "/api/v1/feedback/report",
        headers=user_headers,
        json={
            "question_uid": "q_ch04_test_bcnf_0001",
            "report_type": "typo",
            "detail": "选项D建议补充全称 Boyce-Codd范式",
            "suggested_answer": "D",
        },
    )
    assert fb.status_code == 201
    report_id = fb.json()["id"]

    # Admin lists pending feedback
    fb_list = client.get("/api/v1/admin/feedback?status=pending", headers=ADMIN_HEADERS)
    assert fb_list.status_code == 200
    assert fb_list.json()["pending_count"] >= 1

    # Admin resolves feedback -> automatically dispatches thank-you notification
    res = client.post(
        f"/api/v1/admin/feedback/{report_id}/resolve",
        headers=ADMIN_HEADERS,
        json={"status": "resolved", "resolution_note": "已补充全称并发布热更", "notify_user": True},
    )
    assert res.status_code == 200, res.text
    res_data = res.json()
    assert res_data["report"]["status"] == "resolved"
    assert res_data["notification_sent"] is True
    notif_id = res_data["notification_id"]
    assert notif_id is not None

    # User fetches unread notifications in Mini Program Profile tab
    n_list = client.get("/api/v1/notifications", headers=user_headers)
    assert n_list.status_code == 200
    assert n_list.json()["unread_count"] == 1
    assert "已修正" in n_list.json()["items"][0]["message"]

    # User marks notification read
    n_read = client.post(f"/api/v1/notifications/{notif_id}/read", headers=user_headers)
    assert n_read.status_code == 200
    assert n_read.json()["is_read"] is True

    n_after = client.get("/api/v1/notifications", headers=user_headers)
    assert n_after.json()["unread_count"] == 0
    assert n_after.json()["items"] == []


def test_ebbinghaus_20_00_reminder_job_dry_run_live_and_daily_cap(test_env):
    client, app, settings = test_env
    auth = _login_user(client, code="dev_reminder_user", exam_target_date="2026-05-24")
    user_id = auth["user"]["id"]
    user_headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Grant 2 subscription quotas
    sub_r = client.post(
        "/api/v1/notify/subscribe",
        headers=user_headers,
        json={"template_id": "tpl_ebbinghaus_review", "count_delta": 2},
    )
    assert sub_r.status_code == 200

    # Create a due Ebbinghaus review item (next_review_at in the past)
    day1_2000 = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)  # 20:00 CST (UTC+8)
    with app.state.db_manager.SessionLocal() as db:
        db.add(
            UserQuestionProgress(
                user_id=user_id,
                question_uid="q_ch04_test_bcnf_0001",
                wrong_count=1,
                correct_streak=0,
                next_review_at=day1_2000 - timedelta(hours=2),
                is_mastered=False,
            )
        )
        db.commit()

        # 1. Dry-run preview does NOT consume quota or write last_sent_at
        dry = run_ebbinghaus_reminders(db, settings, live=False, now=day1_2000)
        assert dry.mode == "dry_run"
        assert dry.eligible_count == 1
        assert dry.sent_count == 0
        assert dry.candidates[0].due_review_count == 1
        assert dry.candidates[0].days_left == 14
        quota = db.get(SubscribeQuota, (user_id, "tpl_ebbinghaus_review"))
        assert quota is not None and quota.remaining_count == 2 and quota.last_sent_at is None

        # 2. Live send delivers 1 push, decrements quota to 1, sets last_sent_at
        delivered: list[dict] = []
        live1 = run_ebbinghaus_reminders(
            db, settings, live=True, now=day1_2000, sender_fn=delivered.append
        )
        assert live1.sent_count == 1
        assert len(delivered) == 1
        assert delivered[0]["page"] == "pages/quiz/index?mode=ebbinghaus"
        quota = db.get(SubscribeQuota, (user_id, "tpl_ebbinghaus_review"))
        assert quota is not None and quota.remaining_count == 1 and quota.last_sent_at is not None

        # 3. Same calendar day retry -> strictly capped at 1 push/user/day!
        live_same_day = run_ebbinghaus_reminders(
            db,
            settings,
            live=True,
            now=day1_2000 + timedelta(hours=1),
            sender_fn=delivered.append,
        )
        assert live_same_day.sent_count == 0
        assert live_same_day.skipped_daily_cap_count == 1
        assert len(delivered) == 1

        # 4. Next day 20:00 CST -> allowed to send again, decrements quota to 0
        day2_2000 = day1_2000 + timedelta(days=1)
        live_next_day = run_ebbinghaus_reminders(
            db, settings, live=True, now=day2_2000, sender_fn=delivered.append
        )
        assert live_next_day.sent_count == 1
        assert len(delivered) == 2
        quota = db.get(SubscribeQuota, (user_id, "tpl_ebbinghaus_review"))
        assert quota is not None and quota.remaining_count == 0
