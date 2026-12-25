"""RAG explain compliance, citations, cache hit, and unified search ('一搜三得') tests."""

from __future__ import annotations


def test_rag_explain_citations_cache_and_compliance_guardrail(test_env):
    client, _, _ = test_env

    # 1. WeChat compliance redline: arbitrary free-chat fields must be rejected (422)
    bad_chat = client.post(
        "/api/v1/rag/explain",
        json={
            "question_uid": "q_ch04_test_bcnf_0001",
            "followup": "default",
            "message": "随便聊聊人工智能吧",
        },
    )
    assert bad_chat.status_code == 422

    # 2. Invalid followup preset rejected (422)
    bad_followup = client.post(
        "/api/v1/rag/explain",
        json={
            "question_uid": "q_ch04_test_bcnf_0001",
            "followup": "free_chat",
        },
    )
    assert bad_followup.status_code == 422

    # 3. First default explain call -> cache miss, retrieves real textbook + note citations with [1]
    r1 = client.post(
        "/api/v1/rag/explain",
        json={"question_uid": "q_ch04_test_bcnf_0001", "followup": "default"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["cache_hit"] is False
    assert "[1]" in d1["answer_markdown"]
    assert len(d1["citations"]) >= 1
    first_cit = d1["citations"][0]
    assert first_cit["book_title"] == "软件设计师教程（第5版）"
    assert first_cit["page_no"] == 521
    assert first_cit["source_type"] == "textbook"
    assert "9.5" in first_cit["section_path"]

    # 4. Second call hits rag_explain_cache instantaneously
    r2 = client.post(
        "/api/v1/rag/explain",
        json={"question_uid": "q_ch04_test_bcnf_0001", "followup": "default"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["cache_hit"] is True
    assert d2["answer_markdown"] == d1["answer_markdown"]
    assert d2["citations"] == d1["citations"]

    # 5. Preset followups 'pitfall' and 'example' are cached independently
    for key in ("pitfall", "example"):
        rf1 = client.post(
            "/api/v1/rag/explain",
            json={"question_uid": "q_ch10_test_cmmi_0001", "followup": key},
        )
        assert rf1.status_code == 200
        assert rf1.json()["cache_hit"] is False
        assert "[1]" in rf1.json()["answer_markdown"]
        assert any(c["book_title"] == "软件设计师教程（第5版）" for c in rf1.json()["citations"])

        rf2 = client.post(
            "/api/v1/rag/explain",
            json={"question_uid": "q_ch10_test_cmmi_0001", "followup": key},
        )
        assert rf2.status_code == 200
        assert rf2.json()["cache_hit"] is True


def test_unified_search_three_buckets_and_chapter_filter(test_env):
    client, _, _ = test_env

    # Acronym search: BCNF should hit textbook chunks + topics + questions simultaneously
    r_bcnf = client.get("/api/v1/search/unified", params={"q": "BCNF", "limit": 5})
    assert r_bcnf.status_code == 200, r_bcnf.text
    body = r_bcnf.json()
    assert body["query"] == "BCNF"
    assert len(body["textbook_chunks"]) >= 1
    assert len(body["topics"]) >= 1
    assert len(body["questions"]) >= 1
    assert body["textbook_chunks"][0]["book_title"] == "软件设计师教程（第5版）"
    assert body["questions"][0]["uid"] == "q_ch04_test_bcnf_0001"

    # Acronym search with chapter_id=10 filter for CMMI
    r_cmmi = client.get(
        "/api/v1/search/unified", params={"q": "CMMI", "chapter_id": 10, "limit": 5}
    )
    assert r_cmmi.status_code == 200
    d_cmmi = r_cmmi.json()
    assert all(c["chapter_id"] == 10 for c in d_cmmi["textbook_chunks"])
    assert all(t["chapter_id"] == 10 for t in d_cmmi["topics"])
    assert all(q["chapter_id"] == 10 for q in d_cmmi["questions"])
    assert d_cmmi["questions"][0]["uid"] == "q_ch10_test_cmmi_0001"
