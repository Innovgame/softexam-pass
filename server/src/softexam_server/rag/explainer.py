"""Compliant preset-only textbook RAG explainer with DB cache (rag_explain_cache)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from softexam_server.config import CHAPTER_REGISTRY, ServerSettings
from softexam_server.models import Question, RagExplainCache
from softexam_server.rag.embeddings import EmbeddingProvider
from softexam_server.rag.retriever import RetrievedChunk, hybrid_retrieve_chunks
from softexam_server.schemas import CitationItem, FollowupKey, RagExplainResponse


def _build_retrieval_query(question: Question, followup: FollowupKey) -> str:
    parts = [question.topic_name, question.shared_stem[:240]]
    for sq in (question.sub_questions or [])[:2]:
        opts = [str(o) for o in (sq.get("options") or []) if o]
        if opts:
            parts.append(" ".join(opts[:4])[:120])
        ana = str(sq.get("analysis") or "").strip()
        if ana:
            parts.append(ana[:140])
    if followup == "pitfall":
        parts.append("易错 区别 对比 注意")
    elif followup == "example":
        parts.append("举例 应用 实例 场景")
    return " ".join(p for p in parts if p)


def _format_citations(retrieved: list[RetrievedChunk]) -> list[CitationItem]:
    items: list[CitationItem] = []
    for idx, hit in enumerate(retrieved, start=1):
        ch = hit.chunk
        excerpt = ch.content.strip().replace("\n", " ")
        if len(excerpt) > 220:
            excerpt = excerpt[:217].rstrip() + "..."
        items.append(
            CitationItem(
                index=idx,
                source_type=ch.source_type,
                book_title=ch.book_title,
                chapter_id=ch.chapter_id,
                section_path=ch.section_path,
                page_no=ch.page_no,
                excerpt=excerpt,
                score=hit.score,
            )
        )
    return items


def _summarize_answers(question: Question) -> tuple[str, str]:
    ans_parts: list[str] = []
    ana_parts: list[str] = []
    for sq in question.sub_questions or []:
        label = str(sq.get("label") or "").strip()
        ans = str(sq.get("answer") or "待校对").strip()
        opts = sq.get("options") or []
        ans_text = ""
        if ans in ("A", "B", "C", "D"):
            idx = ord(ans) - ord("A")
            if 0 <= idx < len(opts) and opts[idx]:
                ans_text = f"（{opts[idx]}）"
        prefix = f"第({label})空" if label else "答案"
        ans_parts.append(f"{prefix}：**{ans}**{ans_text}")
        ana = str(sq.get("analysis") or "").strip()
        if ana:
            ana_parts.append(f"- {prefix}：{ana}")
    return "；".join(ans_parts), "\n".join(ana_parts)


def _build_local_grounded_markdown(
    question: Question,
    followup: FollowupKey,
    citations: list[CitationItem],
) -> str:
    """Deterministic, high-signal, strictly grounded explanation using real textbook/note excerpts."""
    ch_meta = CHAPTER_REGISTRY.get(question.chapter_id)
    ch_title = f"第{question.chapter_id}章 {ch_meta.name}" if ch_meta else f"第{question.chapter_id}章"
    ans_line, ana_block = _summarize_answers(question)

    evidence_lines: list[str] = []
    for c in citations:
        page_tag = f"p.{c.page_no}" if c.page_no is not None else "原文"
        evidence_lines.append(
            f"- **[{c.index}] 《{c.book_title}》** · `{c.section_path}`（{page_tag}）：{c.excerpt}"
        )
    evidence_md = (
        "\n".join(evidence_lines)
        if evidence_lines
        else "- 暂未检索到对应教材切片，以下依据本题标准解析说明。"
    )

    cite_tag_1 = "[1]" if len(citations) >= 1 else ""
    cite_tag_2 = "[2]" if len(citations) >= 2 else cite_tag_1

    if followup == "pitfall":
        return (
            f"### 考场易错点与混淆对比 · {question.topic_name}\n\n"
            f"- **所属模块**：{ch_title}（重要度：{question.importance}）\n"
            f"- **标准答案**：{ans_line}\n\n"
            f"#### 1. 高频踩坑预警 {cite_tag_1}\n"
            f"本题围绕「**{question.topic_name}**」命题，考生最容易混淆相近术语或忽略官方教材限定条件。"
            f"依据教材与考点口径 {cite_tag_1}，作答时应紧扣定义边界与关键词匹配，切忌凭直觉望文生义。\n\n"
            f"#### 2. 教材与考点原文对照 {cite_tag_2}\n"
            f"{evidence_md}\n\n"
            f"#### 3. 避坑核查清单\n"
            f"1. 先定位题干关键词与「{question.topic_name}」核心定义 {cite_tag_1}；\n"
            f"2. 排除明显违背软考官方教材口径的干扰项；\n"
            f"3. 若为一材多问连选题，注意前后空之间的逻辑承接关系。"
        )

    if followup == "example":
        return (
            f"### 通俗举例与考法迁移 · {question.topic_name}\n\n"
            f"- **所属模块**：{ch_title} · 标准答案：{ans_line}\n\n"
            f"#### 1. 结合教材口径的直观理解 {cite_tag_1}\n"
            f"在软考《软件设计师》上午综合知识中，「**{question.topic_name}**」通常以概念辨析或工程场景应用题出现。"
            f"对照权威出处 {cite_tag_1}，可以将其拆解为「场景输入 → 核心机制判定 → 结论输出」三步来快速锁定正确选项。\n\n"
            f"#### 2. 教材/笔记关键依据\n"
            f"{evidence_md}\n\n"
            f"#### 3. 题目解析与迁移应用 {cite_tag_2}\n"
            f"{ana_block if ana_block else f'- 结合题干条件直接应用「{question.topic_name}」核心规则即可得出 {ans_line}。'}\n\n"
            f"> **迁移提示**：复习时建议将本题与同考点真题成组对比，记住关键判定词（而非死记选项 ABCD 顺序）。"
        )

    # Default: 教材溯源精讲
    return (
        f"### 教材溯源精讲 · {question.topic_name}\n\n"
        f"- **所属章节**：{ch_title}（{question.importance}）\n"
        f"- **标准答案**：{ans_line}\n\n"
        f"#### 1. 官方教材与笔记溯源依据 {cite_tag_1}\n"
        f"{evidence_md}\n\n"
        f"#### 2. 考点精析与解题路径 {cite_tag_2}\n"
        f"{ana_block if ana_block else f'- 依据教材口径 {cite_tag_1}，本题直接考查「{question.topic_name}」的核心概念与判定规则。'}\n\n"
        f"#### 3. 考场速记结论 {cite_tag_1}\n"
        f"抓住「**{question.topic_name}**」在教材中的权威定义与关键词，对照引用出处 {cite_tag_1} 即可稳定拿分。"
    )


def _call_openai_compatible_llm(
    settings: ServerSettings,
    question: Question,
    followup: FollowupKey,
    citations: list[CitationItem],
) -> str:
    """Optional external LLM provider grounded strictly on retrieved textbook/note excerpts."""
    followup_instructions = {
        "default": "请给出结构化的教材溯源精讲（标准答案、教材口径依据、解题思路与考场速记）。",
        "pitfall": "请重点拆解本题涉及的考场易错点、易混淆概念对比表与避坑口诀。",
        "example": "请结合工程或生活场景给出通俗易懂的举例，并总结同类考题的快速判定方法。",
    }
    evidence_text = "\n".join(
        f"[{c.index}] 《{c.book_title}》 {c.section_path} (p.{c.page_no}): {c.excerpt}"
        for c in citations
    )
    ans_line, ana_block = _summarize_answers(question)
    system_prompt = (
        "你是软考中级（软件设计师）教材溯源助教。"
        "你必须严格以提供的《软件设计师教程（第5版）》及考点笔记原文为准作答；"
        "严禁编造教材未提及的结论；每个关键结论后必须使用 [1]、[2] 标明对应引用出处。"
    )
    user_prompt = (
        f"任务：{followup_instructions[followup]}\n"
        f"考点：{question.topic_name}\n"
        f"题干：{question.shared_stem}\n"
        f"标准答案：{ans_line}\n"
        f"原解析：{ana_block}\n\n"
        f"权威检索依据：\n{evidence_text}"
    )
    url = f"{settings.llm_api_base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        body = resp.json()
        return str(body["choices"][0]["message"]["content"]).strip()


def explain_question(
    session: Session,
    *,
    question: Question,
    followup: FollowupKey,
    settings: ServerSettings,
    embedder: EmbeddingProvider,
    force_refresh: bool = False,
) -> RagExplainResponse:
    """Return cached or freshly generated textbook-grounded explanation for a question."""
    if not force_refresh:
        cached = session.get(RagExplainCache, (question.uid, followup))
        if cached is not None:
            citations_out = [CitationItem(**c) for c in (cached.citations or [])]
            return RagExplainResponse(
                question_uid=question.uid,
                followup=followup,
                answer_markdown=cached.answer_markdown,
                citations=citations_out,
                cache_hit=True,
                provider=cached.provider,
                model_name=cached.model_name,
                generated_at=cached.updated_at or cached.created_at,
            )

    query = _build_retrieval_query(question, followup)
    retrieved = hybrid_retrieve_chunks(
        session,
        query,
        embedder,
        chapter_id=question.chapter_id,
        strict_chapter_filter=False,
        top_k=4,
        prefer_textbook=True,
    )
    citations = _format_citations(retrieved)

    provider = "local"
    model_name = "grounded-template-v1"
    if (
        settings.llm_provider in ("openai", "dashscope")
        and settings.llm_api_base
        and settings.llm_api_key
    ):
        answer_md = _call_openai_compatible_llm(settings, question, followup, citations)
        provider = settings.llm_provider
        model_name = settings.llm_model
    else:
        answer_md = _build_local_grounded_markdown(question, followup, citations)

    # Guarantee [1] inline citation marker whenever citations exist
    if citations and "[1]" not in answer_md:
        answer_md = f"{answer_md}\n\n（依据出处 [1]）"

    now = datetime.now(timezone.utc)
    citations_json: list[dict[str, Any]] = [c.model_dump() for c in citations]

    existing = session.get(RagExplainCache, (question.uid, followup))
    if existing is None:
        session.add(
            RagExplainCache(
                question_uid=question.uid,
                followup_key=followup,
                answer_markdown=answer_md,
                citations=citations_json,
                provider=provider,
                model_name=model_name,
                created_at=now,
                updated_at=now,
            )
        )
    else:
        existing.answer_markdown = answer_md
        existing.citations = citations_json
        existing.provider = provider
        existing.model_name = model_name
        existing.updated_at = now

    if followup == "default":
        question.ai_explain_cache = answer_md

    session.commit()

    return RagExplainResponse(
        question_uid=question.uid,
        followup=followup,
        answer_markdown=answer_md,
        citations=citations,
        cache_hit=False,
        provider=provider,
        model_name=model_name,
        generated_at=now,
    )
