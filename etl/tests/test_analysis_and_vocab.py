"""Unit tests for OCR answer/analysis parsing and Chapter 15 two-column vocab parsing."""

from __future__ import annotations

from softexam_etl.parsers.analysis_aligner import (
    _detect_highlighted_option_letter,
    parse_ocr_answer_and_analysis,
)
from softexam_etl.parsers.english_vocab_parser import parse_two_column_vocab_ocr
from softexam_etl.parsers.ocr import OCRLine, OCRResult
from softexam_etl.parsers.pdf_blocks import PageElement


def test_parse_single_and_multi_blank_ocr_answers() -> None:
    single_ocr = """
    试题（51）分析
    本题考查对数据库数据模型方面基本知识掌握钓程度。
    关系模型对应于程厅设计语言中的概念。
    参考答案
    （51）C
    @酥肉
    """
    per_blank, ordered, analysis = parse_ocr_answer_and_analysis([single_ocr])
    assert per_blank == {"51": "C"}
    assert ordered == ["C"]
    assert "酥肉" not in analysis
    assert "掌握的程度" in analysis
    assert "程序设计语言" in analysis

    multi_ocr = """
    试题（55）~（56）分析
    自然连接会去除重复列，因此属性列数为3，满足连接条件的元组个数为2。
    参考答案
    （55）B  （56）B
    """
    per_blank2, ordered2, analysis2 = parse_ocr_answer_and_analysis([multi_ocr])
    assert per_blank2 == {"55": "B", "56": "B"}
    assert ordered2 == ["B", "B"]
    assert "属性列数为3" in analysis2


def test_parse_two_column_vocab_with_wrapped_chinese_and_watermark() -> None:
    ocr_res = OCRResult(
        lines=[
            OCRLine(text="abstract class 抽象类", bbox=(0.018, 0.02, 0.22, 0.04)),
            OCRLine(text="abstraction 抽象", bbox=(0.018, 0.08, 0.18, 0.04)),
            OCRLine(text="aggregation 聚合关系", bbox=(0.519, 0.02, 0.21, 0.04)),
            OCRLine(
                text="application programming interface(API) 应用程厅",
                bbox=(0.519, 0.44, 0.47, 0.04),
            ),
            OCRLine(text="编程接口", bbox=(0.522, 0.50, 0.09, 0.04)),
            OCRLine(text="architecfural pattern 构架模式", bbox=(0.519, 0.74, 0.28, 0.04)),
            OCRLine(text="@酥肉", bbox=(0.914, 0.945, 0.082, 0.046)),
        ]
    )

    pairs = parse_two_column_vocab_ocr(ocr_res, source_page=2)
    assert len(pairs) == 5
    mapping = {en: zh for en, zh, _ in pairs}
    assert mapping["abstract class"] == "抽象类"
    assert mapping["aggregation"] == "聚合关系"
    assert mapping["application programming interface(API)"] == "应用程序编程接口"
    assert mapping["architectural pattern"] == "构架模式"
    assert all("酥肉" not in zh for _, zh, _ in pairs)


def test_detect_highlighted_option_letter_single_and_inline() -> None:
    single_opt = PageElement(
        kind="text",
        page=12,
        bbox=(53.2, 481.6, 260.0, 497.4),
        text="D. 系统管理成本低、效率高、配置简单",
        font_size=12.0,
    )
    assert _detect_highlighted_option_letter(single_opt, [(53.25, 481.5, 260.25, 497.25)]) == "D"

    inline_opts = PageElement(
        kind="text",
        page=13,
        bbox=(53.2, 603.7, 420.0, 619.5),
        text="（29）A. 瀑布模型     B. V模型      C. 原型模型        D. 螺旋模型",
        font_size=12.0,
    )
    # Yellow rect covers C. 原型模型 around x=239..301
    assert _detect_highlighted_option_letter(inline_opts, [(239.25, 603.75, 301.5, 619.5)]) == "C"

