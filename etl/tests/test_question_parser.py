"""Unit tests for question_parser (single-choice, multi-blank, 2x2 formula grid, SQL block)."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from softexam_etl.parsers.note_parser import ChapterNoteMetadata
from softexam_etl.parsers.pdf_blocks import PageElement
from softexam_etl.parsers.question_parser import parse_questions_from_elements


def _dummy_png_bytes(color: tuple[int, int, int], size: tuple[int, int] = (120, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_parse_single_and_multi_blank_with_2x2_grid(tmp_path: Path) -> None:
    img_rs = _dummy_png_bytes((250, 250, 250), (400, 180))
    img_a = _dummy_png_bytes((240, 240, 240), (160, 80))
    img_b = _dummy_png_bytes((235, 235, 235), (160, 80))
    img_c = _dummy_png_bytes((230, 230, 230), (160, 80))
    img_d = _dummy_png_bytes((225, 225, 225), (160, 80))

    elements = [
        PageElement(kind="heading", page=1, bbox=(53, 100, 140, 128), text="数据模型", font_size=21.0),
        PageElement(
            kind="text",
            page=1,
            bbox=(75, 145, 538, 161),
            text="采用二维表格结构表达实体类型及实体间联系的数据模型是（51）。（2009年上半年）",
            font_size=12.0,
        ),
        PageElement(
            kind="text",
            page=1,
            bbox=(53, 172, 411, 188),
            text="（51）A. 层次模型     B. 网状模型    C. 关系模型    D. 面向对象模型",
            font_size=12.0,
        ),
        # Multi-blank + diagram + 2x2 formula grid question
        PageElement(kind="heading", page=2, bbox=(53, 104, 140, 132), text="关系代数", font_size=21.0),
        PageElement(
            kind="text",
            page=2,
            bbox=(75, 150, 531, 168),
            text="关系R、S如下图所示，关系代数表达式（55），对关系R、S进行自然连接后的属性列",
            font_size=12.0,
        ),
        PageElement(
            kind="text",
            page=2,
            bbox=(53, 175, 311, 190),
            text="数和元组个数分别为（56）。（2009年上半年）",
            font_size=12.0,
        ),
        PageElement(
            kind="image",
            page=2,
            bbox=(54, 198, 541, 357),
            width=400,
            height=180,
            content_hash="a" * 64,
            image_bytes=img_rs,
            ext="png",
        ),
        PageElement(kind="text", page=2, bbox=(53, 367, 91, 383), text="（55）", font_size=12.0),
        PageElement(kind="text", page=2, bbox=(60, 399, 250, 414), text="A B", font_size=12.0),
        PageElement(
            kind="image",
            page=2,
            bbox=(61, 418, 227, 493),
            width=160,
            height=80,
            content_hash="b" * 64,
            image_bytes=img_a,
            ext="png",
        ),
        PageElement(
            kind="image",
            page=2,
            bbox=(243, 416, 408, 492),
            width=160,
            height=80,
            content_hash="c" * 64,
            image_bytes=img_b,
            ext="png",
        ),
        PageElement(kind="text", page=2, bbox=(60, 506, 250, 521), text="C D", font_size=12.0),
        PageElement(
            kind="image",
            page=2,
            bbox=(61, 523, 227, 603),
            width=160,
            height=80,
            content_hash="d" * 64,
            image_bytes=img_c,
            ext="png",
        ),
        PageElement(
            kind="image",
            page=2,
            bbox=(243, 523, 408, 600),
            width=160,
            height=80,
            content_hash="e" * 64,
            image_bytes=img_d,
            ext="png",
        ),
        PageElement(
            kind="text",
            page=2,
            bbox=(53, 631, 331, 647),
            text="（56）A. 3和0        B. 3和2       C. 6和0       D. 6和2",
            font_size=12.0,
        ),
    ]

    note_meta = ChapterNoteMetadata()
    questions, topics, diag_hashes = parse_questions_from_elements(
        elements,
        chapter_id=4,
        note_meta=note_meta,
        assets_root=tmp_path / "assets",
    )

    assert len(questions) == 2
    assert len(topics) == 2
    assert len(diag_hashes) == 5

    q1 = questions[0]
    assert q1.topic_name == "数据模型"
    assert q1.exam_session == "2009年上半年"
    assert q1.exam_no == 51
    assert q1.is_multi_blank is False
    assert q1.grid2x2 is False
    assert q1.sub_questions[0].options == ["层次模型", "网状模型", "关系模型", "面向对象模型"]

    q2 = questions[1]
    assert q2.topic_name == "关系代数"
    assert q2.exam_session == "2009年上半年"
    assert q2.exam_no == 55
    assert q2.is_multi_blank is True
    assert q2.grid2x2 is True
    assert len(q2.diagram_urls) == 1
    assert (tmp_path / q2.diagram_urls[0]).is_file()
    assert len(q2.sub_questions) == 2
    assert q2.sub_questions[0].label == "55"
    assert len(q2.sub_questions[0].option_images) == 4
    assert q2.sub_questions[1].label == "56"
    assert q2.sub_questions[1].options == ["3和0", "3和2", "6和0", "6和2"]


def test_parse_wrapped_options_across_page_break(tmp_path: Path) -> None:
    elements = [
        PageElement(kind="heading", page=1, bbox=(53, 100, 110, 128), text="CMM", font_size=21.0),
        PageElement(
            kind="text",
            page=1,
            bbox=(53, 695, 403, 711),
            text="以下关于CMM的叙述中，不正确的是（30）。（2014年下半年）",
            font_size=12.0,
        ),
        PageElement(kind="text", page=1, bbox=(53, 722, 91, 738), text="（30）", font_size=12.0),
        PageElement(
            kind="text", page=1, bbox=(53, 748, 243, 763), text="A. CMM是指软件过程能力成熟度模型", font_size=11.2
        ),
        PageElement(
            kind="text",
            page=1,
            bbox=(53, 774, 531, 788),
            text="B. CMM根据软件过程的不同成熟度划分了5个等级，其中，1级被认为成熟度最高，5级被认为成",
            font_size=11.2,
        ),
        PageElement(kind="text", page=1, bbox=(53, 793, 98, 808), text="熟度最低", font_size=11.2),
        # Continues on page 2
        PageElement(
            kind="text",
            page=2,
            bbox=(53, 30, 466, 45),
            text="C. CMMI的任务是将已有的几个CMM模型结合在一起，使之构造成为“集成模型”",
            font_size=11.2,
        ),
        PageElement(
            kind="text",
            page=2,
            bbox=(53, 56, 366, 71),
            text="D. 采用更成熟的CMM模型，一般来说可以提高最终产品的质量",
            font_size=11.2,
        ),
    ]

    questions, _, _ = parse_questions_from_elements(
        elements, chapter_id=10, note_meta=ChapterNoteMetadata(), assets_root=tmp_path / "assets"
    )
    assert len(questions) == 1
    opts = questions[0].sub_questions[0].options
    assert len(opts) == 4
    assert opts[1].endswith("成熟度最低")
    assert opts[2].startswith("CMMI的任务")
