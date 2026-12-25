"""Unit tests for deduplication, quality auditing, Gzip packaging, and SHA-256 verification."""

from __future__ import annotations

from pathlib import Path

from softexam_etl.config import ETLSettings
from softexam_etl.dedup import deduplicate_and_audit
from softexam_etl.packager import (
    build_packs_and_manifest,
    read_gzip_json,
    validate_packs_directory,
)
from softexam_etl.schemas import ChapterBundle, Question, SubQuestion, VocabBundle, VocabCard
from softexam_etl.uid import compute_stem_hash, generate_question_uid, generate_vocab_uid


def _make_q(
    *,
    stem: str,
    options: list[str],
    answer: str | None = "B",
    analysis: str = "标准解析内容。",
    session: str | None = "2014年下半年",
    exam_no: int = 30,
    chapter_id: int = 10,
    option_images: list[str] | None = None,
) -> Question:
    return Question(
        uid=generate_question_uid(
            chapter_id, stem, exam_session=session, exam_no=exam_no, options_fingerprint="|".join(options)
        ),
        chapter_id=chapter_id,
        topic_name="CMM",
        importance="必背",
        exam_session=session,
        exam_no=exam_no,
        is_multi_blank=False,
        grid2x2=False,
        shared_stem=stem,
        sub_questions=[
            SubQuestion(
                label=str(exam_no),
                options=options,
                option_images=option_images or [],
                answer=answer,  # type: ignore[arg-type]
                analysis=analysis,
            )
        ],
        stem_hash=compute_stem_hash(stem),
    )


def test_exact_duplicate_merged_and_distinct_same_stem_disambiguated() -> None:
    opts_same = ["CMM定义", "1级最高5级最低", "CMMI集成模型", "提高最终质量"]
    q_2014 = _make_q(
        stem="以下关于CMM的叙述中，不正确的是（30）。",
        options=opts_same,
        answer="B",
        analysis="短解析",
        session="2014年下半年",
    )
    q_2019 = _make_q(
        stem="以下关于 CMM 的叙述中,不正确的是 (30) 。",
        options=opts_same,
        answer="B",
        analysis="更详细的权威解析说明：CMM 1级是初始级，5级是优化级。",
        session="2019年下半年",
    )
    # Distinct question with identical generic stem but completely different options
    q_distinct = _make_q(
        stem="以下关于CMM的叙述中，不正确的是（30）。",
        options=["完全不同的A", "完全不同的B", "完全不同的C", "完全不同的D"],
        answer="A",
        analysis="独立题目解析",
        session="2022年上半年",
    )

    res = deduplicate_and_audit(
        [q_2014, q_2019, q_distinct],
        chapter_id=10,
        chapter_name="软件工程",
        topic_count=1,
    )

    assert res.exact_duplicates_merged == 1
    assert len(res.questions) == 2
    merged = res.questions[0]
    assert "2019年下半年" in merged.merged_sessions
    assert "更详细的权威解析" in merged.sub_questions[0].analysis
    # All remaining stem_hashes must be strictly unique (PostgreSQL UNIQUE constraint)
    assert len({q.stem_hash for q in res.questions}) == 2


def test_quality_audit_routes_incomplete_and_suspected_duplicates_to_draft() -> None:
    q_good = _make_q(
        stem="软件能力成熟度模型CMM将软件能力成熟度自低到高依次划分为5级，第3级的核心是（29）。",
        options=["基本项目管理", "标准开发过程", "主动应对问题", "持续监督改进"],
        answer="B",
        analysis="第3级为已定义级。",
        session="2009年上半年",
        exam_no=29,
    )
    q_near_dup = _make_q(
        stem="软件能力成熟度模型CMM把软件能力成熟度自低到高依次划分为5级，第3级的核心是（29）。",
        options=["基本项目管理", "标准开发过程", "主动应对问题", "持续监督改进"],
        answer="B",
        analysis="第3级为已定义级。",
        session="2011年上半年",
        exam_no=29,
    )
    q_missing_ans = _make_q(
        stem="关于敏捷开发方法极限编程XP的核心实践，以下叙述正确的是（31）。",
        options=["结对编程", "瀑布文档", "单人封闭开发"],  # only 3 options + missing answer
        answer=None,
        analysis="",
        session="2018年上半年",
        exam_no=31,
    )

    res = deduplicate_and_audit(
        [q_good, q_near_dup, q_missing_ans],
        chapter_id=10,
        chapter_name="软件工程",
        topic_count=2,
    )

    assert res.report.published_count == 1
    assert res.report.draft_count == 2
    assert "suspected_duplicate" in res.questions[1].quality_flags
    assert res.questions[1].status == "draft"
    assert {"missing_answer", "options_count_not_4", "missing_analysis"} <= set(
        res.questions[2].quality_flags
    )
    assert res.questions[2].status == "draft"


def test_gzip_packager_and_sha256_validation(tmp_path: Path) -> None:
    settings = ETLSettings(
        raw_data_dir=tmp_path,
        processed_data_dir=tmp_path / "processed",
        global_version="2026.05.1",
        chapter_version=1,
    )
    q = _make_q(
        stem="采用二维表格结构表达实体类型及实体间联系的数据模型是（51）。",
        options=["层次模型", "网状模型", "关系模型", "面向对象模型"],
        answer="C",
        chapter_id=4,
        exam_no=51,
    )
    ch_bundle = ChapterBundle(
        chapter_id=4,
        stage_no=2,
        name="数据库",
        score_label="固定6分",
        version=1,
        questions=[q],
    )
    vocab_bundle = VocabBundle(
        sop_tips=["抓首句"],
        sop_steps=["先通读"],
        cards=[
            VocabCard(
                uid=generate_vocab_uid("relation"),
                en="relation",
                zh="关系",
                category="数据库与数据",
                source_page=5,
            )
        ],
    )

    manifest, _ = build_packs_and_manifest([ch_bundle], vocab_bundle, settings=settings)
    assert manifest.globalVersion == "2026.05.1"
    assert len(manifest.chapters) == 1
    assert manifest.vocab is not None and manifest.vocab.cardCount == 1

    # Validation passes on clean packs
    assert validate_packs_directory(settings.packs_dir) == []

    # Roundtrip check
    decoded = read_gzip_json(settings.packs_dir / "ch04_v1.json.gz")
    assert decoded["chapter_id"] == 4
    assert len(decoded["questions"]) == 1  # type: ignore[arg-type]

    # Tamper detection on SHA-256 mismatch
    pack_path = settings.packs_dir / "ch04_v1.json.gz"
    pack_path.write_bytes(pack_path.read_bytes() + b"corrupt")
    errs = validate_packs_directory(settings.packs_dir)
    assert any("SHA-256 mismatch" in e for e in errs)
