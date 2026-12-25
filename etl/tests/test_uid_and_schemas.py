"""Unit tests for deterministic question_uid, normalized stem_hash, and Pydantic v2 schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from softexam_etl.schemas import ChapterBundle, Question, SubQuestion, VocabBundle, VocabCard
from softexam_etl.uid import (
    compute_stem_hash,
    generate_question_uid,
    generate_vocab_uid,
    normalize_stem,
)


def test_normalize_stem_strips_punctuation_spaces_blanks_and_sessions() -> None:
    s1 = "采用二维表格结构表达实体类型及实体间联系的数据模型是（51）。（2009年上半年）"
    s2 = "  采用二维表格结构表达实体类型及实体间联系的数据模型是 (55) ! (2015年下半年) "
    assert normalize_stem(s1) == normalize_stem(s2)
    assert compute_stem_hash(s1) == compute_stem_hash(s2)
    assert len(compute_stem_hash(s1)) == 64


def test_question_uid_is_deterministic_and_idempotent() -> None:
    stem = "数据库系统通常采用三级模式结构：外模式、模式和内模式。"
    uid1 = generate_question_uid(
        4, stem, exam_session="2015年下半年", exam_no=51, options_fingerprint="a|b|c|d"
    )
    uid2 = generate_question_uid(
        4,
        " 数据库系统通常采用三级模式结构:外模式、模式和内模式。（51）（2015年下半年） ",
        exam_session="2015年下半年",
        exam_no=51,
        options_fingerprint="a|b|c|d",
    )
    uid_other_ch = generate_question_uid(
        10, stem, exam_session="2015年下半年", exam_no=51, options_fingerprint="a|b|c|d"
    )

    assert uid1 == uid2
    assert uid1.startswith("q_ch04_")
    assert uid1 != uid_other_ch


def test_vocab_uid_idempotent() -> None:
    assert generate_vocab_uid("Abstract Class") == generate_vocab_uid("  abstract   class ")


def test_pydantic_schema_validation_enforces_constraints() -> None:
    valid_q = Question(
        uid="q_ch04_1234567890abcdef",
        chapter_id=4,
        topic_name="数据模型",
        importance="必背",
        exam_session="2009年上半年",
        exam_no=51,
        is_multi_blank=False,
        grid2x2=False,
        shared_stem="采用二维表格结构表达实体类型及实体间联系的数据模型是（51）。",
        sub_questions=[
            SubQuestion(
                label="51",
                options=["层次模型", "网状模型", "关系模型", "面向对象模型"],
                answer="c",  # lowercase auto-normalized to 'C'
                analysis="关系模型用二维表表示实体与联系。",
            )
        ],
        stem_hash=compute_stem_hash("采用二维表格结构表达实体类型及实体间联系的数据模型是"),
    )
    assert valid_q.sub_questions[0].answer == "C"

    bundle = ChapterBundle(
        chapter_id=4,
        stage_no=2,
        name="数据库",
        score_label="固定6分",
        version=1,
        questions=[valid_q],
    )
    roundtrip = ChapterBundle.model_validate_json(bundle.model_dump_json())
    assert roundtrip.questions[0].uid == valid_q.uid

    # Reject invalid chapter_id > 15
    with pytest.raises(ValidationError):
        valid_q.model_copy(update={"chapter_id": 16})
        Question.model_validate({**valid_q.model_dump(), "chapter_id": 16})

    # Reject invalid answer letter 'E'
    with pytest.raises(ValidationError):
        SubQuestion(label="51", options=["A", "B", "C", "D"], answer="E")  # type: ignore[arg-type]

    # Reject invalid stem_hash
    with pytest.raises(ValidationError):
        Question.model_validate({**valid_q.model_dump(), "stem_hash": "not-a-sha256"})


def test_vocab_bundle_schema() -> None:
    vb = VocabBundle(
        sop_tips=["先看首句主题句"],
        sop_steps=["通读全文再填空"],
        cards=[
            VocabCard(
                uid=generate_vocab_uid("abstract class"),
                en="abstract class",
                zh="抽象类",
                category="面向对象与UML",
                source_page=2,
            )
        ],
    )
    assert vb.chapter_id == 15
    assert len(vb.cards) == 1
