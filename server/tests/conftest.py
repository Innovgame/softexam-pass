"""Shared pytest fixtures with isolated SQLite DB and seeded packs + textbook/note chunks."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from softexam_server.config import ServerSettings
from softexam_server.db import init_database
from softexam_server.ingest.packs import import_packs_directory
from softexam_server.main import create_app
from softexam_server.models import KnowledgeChunk, PublishRelease
from softexam_server.rag.embeddings import LocalDeterministicEmbeddingProvider


def _make_sample_packs(packs_dir: Path) -> None:
    packs_dir.mkdir(parents=True, exist_ok=True)

    ch04_payload = {
        "chapter_id": 4,
        "stage_no": 2,
        "name": "数据库",
        "score_label": "固定6分",
        "version": 1,
        "mindmap_urls": ["assets/ch04/mindmap_01.webp"],
        "topics": [
            {"name": "规范化与BCNF", "importance": "必背", "question_count": 2, "sort_order": 0},
            {"name": "事务ACID与并发控制", "importance": "必背", "question_count": 1, "sort_order": 1},
        ],
        "questions": [
            {
                "uid": "q_ch04_test_bcnf_0001",
                "chapter_id": 4,
                "topic_name": "规范化与BCNF",
                "importance": "必背",
                "source_name": "语雀核心库",
                "exam_session": "2023年下半年",
                "exam_no": 52,
                "is_multi_blank": False,
                "grid2x2": False,
                "shared_stem": "若关系模式R中每一个决定因素都包含候选码，则R最高属于（52）范式。",
                "code_block": None,
                "diagram_urls": [],
                "sub_questions": [
                    {
                        "label": "52",
                        "options": ["1NF", "2NF", "3NF", "BCNF"],
                        "option_images": [],
                        "answer": "D",
                        "analysis": "BCNF要求关系模式中每一个非平凡函数依赖的决定因素都包含候选码。",
                    }
                ],
                "stem_hash": hashlib.sha256(b"test_bcnf_0001").hexdigest(),
                "status": "published",
                "quality_flags": [],
                "source_pages": [12],
                "analysis_image_urls": [],
                "merged_sessions": [],
            },
            {
                "uid": "q_ch04_test_acid_0002",
                "chapter_id": 4,
                "topic_name": "事务ACID与并发控制",
                "importance": "必背",
                "source_name": "语雀核心库",
                "exam_session": "2024年上半年",
                "exam_no": 53,
                "is_multi_blank": True,
                "grid2x2": False,
                "shared_stem": "数据库事务具有ACID特性，其中保证事务要么全做要么全不做的是（53），防止并发脏读需使用（54）。",
                "code_block": None,
                "diagram_urls": [],
                "sub_questions": [
                    {
                        "label": "53",
                        "options": ["原子性", "一致性", "隔离性", "持久性"],
                        "option_images": [],
                        "answer": "A",
                        "analysis": "原子性保证事务中的所有操作不可分割。",
                    },
                    {
                        "label": "54",
                        "options": ["一级封锁协议", "二级封锁协议", "无锁协议", "快照日志"],
                        "option_images": [],
                        "answer": "B",
                        "analysis": "二级封锁协议在读数据前加S锁，读完释放，可防止丢失修改与读脏数据。",
                    },
                ],
                "stem_hash": hashlib.sha256(b"test_acid_0002").hexdigest(),
                "status": "published",
                "quality_flags": [],
                "source_pages": [18],
                "analysis_image_urls": [],
                "merged_sessions": [],
            },
        ],
    }

    ch10_payload = {
        "chapter_id": 10,
        "stage_no": 4,
        "name": "软件工程",
        "score_label": "10分左右",
        "version": 1,
        "mindmap_urls": ["assets/ch10/mindmap_01.webp"],
        "topics": [
            {"name": "CMMI成熟度模型", "importance": "必背", "question_count": 1, "sort_order": 0},
        ],
        "questions": [
            {
                "uid": "q_ch10_test_cmmi_0001",
                "chapter_id": 10,
                "topic_name": "CMMI成熟度模型",
                "importance": "必背",
                "source_name": "语雀核心库",
                "exam_session": "2023年上半年",
                "exam_no": 29,
                "is_multi_blank": False,
                "grid2x2": False,
                "shared_stem": "在CMMI阶段式表示中，组织建立了标准软件过程并能持续遵循的是（29）。",
                "code_block": None,
                "diagram_urls": [],
                "sub_questions": [
                    {
                        "label": "29",
                        "options": ["初始级", "已管理级", "已定义级", "量化管理级"],
                        "option_images": [],
                        "answer": "C",
                        "analysis": "CMMI第3级已定义级完成了组织级标准过程文档化与制度化。",
                    }
                ],
                "stem_hash": hashlib.sha256(b"test_cmmi_0001").hexdigest(),
                "status": "published",
                "quality_flags": [],
                "source_pages": [5],
                "analysis_image_urls": [],
                "merged_sessions": [],
            }
        ],
    }

    vocab_payload = {
        "chapter_id": 15,
        "name": "计算机专业英语",
        "score_label": "固定5分",
        "version": 1,
        "intro_notes": ["高频词速记"],
        "sop_tips": ["先看词性"],
        "sop_steps": ["通读首句"],
        "cards": [
            {
                "uid": "vocab_test_0001",
                "en": "normalization",
                "zh": "规范化",
                "category": "数据库",
                "source_page": 1,
            },
            {
                "uid": "vocab_test_0002",
                "en": "concurrency control",
                "zh": "并发控制",
                "category": "数据库",
                "source_page": 2,
            },
        ],
    }

    files: dict[str, dict[str, Any]] = {
        "ch04_v1.json.gz": ch04_payload,
        "ch10_v1.json.gz": ch10_payload,
        "vocab_v1.json.gz": vocab_payload,
    }
    hashes: dict[str, tuple[str, int]] = {}
    for fname, obj in files.items():
        raw_bytes = gzip.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"))
        out_path = packs_dir / fname
        out_path.write_bytes(raw_bytes)
        hashes[fname] = (hashlib.sha256(raw_bytes).hexdigest(), len(raw_bytes))

    manifest = {
        "globalVersion": "2026.05.1",
        "minClientVersion": "1.0.0",
        "releaseNotes": "Unit test production packs",
        "chapters": [
            {
                "chapterId": 4,
                "name": "数据库",
                "stageNo": 2,
                "version": 1,
                "questionCount": 2,
                "publishedCount": 2,
                "draftCount": 0,
                "sha256": hashes["ch04_v1.json.gz"][0],
                "sizeBytes": hashes["ch04_v1.json.gz"][1],
                "bundleUrl": "https://cdn.example.com/rk/packs/ch04_v1.json.gz",
            },
            {
                "chapterId": 10,
                "name": "软件工程",
                "stageNo": 4,
                "version": 1,
                "questionCount": 1,
                "publishedCount": 1,
                "draftCount": 0,
                "sha256": hashes["ch10_v1.json.gz"][0],
                "sizeBytes": hashes["ch10_v1.json.gz"][1],
                "bundleUrl": "https://cdn.example.com/rk/packs/ch10_v1.json.gz",
            },
        ],
        "vocab": {
            "version": 1,
            "cardCount": 2,
            "sha256": hashes["vocab_v1.json.gz"][0],
            "sizeBytes": hashes["vocab_v1.json.gz"][1],
            "bundleUrl": "https://cdn.example.com/rk/packs/vocab_v1.json.gz",
        },
    }
    (packs_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


@pytest.fixture()
def test_env(tmp_path: Path):
    packs_dir = tmp_path / "packs"
    _make_sample_packs(packs_dir)
    db_file = tmp_path / "test_softexam.db"

    settings = ServerSettings(
        database_url=f"sqlite:///{db_file}",
        packs_dir=packs_dir,
        pack_public_base_url="",
        textbook_pdf_path=tmp_path / "missing_tb.pdf",
        merged_notes_pdf_path=tmp_path / "missing_notes.pdf",
        textbook_ocr_cache_dir=tmp_path / "ocr_cache",
        wx_appid="",
        wx_secret="",
        allow_dev_login=True,
        jwt_secret="unit-test-secret-key-32-characters-ok",
        jwt_expire_hours=24,
        canary_openids=frozenset({"dev_openid_canary"}),
        embedding_provider="local",
        embedding_dim=1024,
        embedding_api_base="",
        embedding_api_key="",
        embedding_model="local",
        llm_provider="local",
        llm_api_base="",
        llm_api_key="",
        llm_model="grounded-template-v1",
        app_host="127.0.0.1",
        app_port=8000,
        raw_data_dir=tmp_path / "raw_pdfs",
        admin_api_key="test-admin-secret",
        wx_subscribe_template_id="tpl_ebbinghaus_review",
    )

    embedder = LocalDeterministicEmbeddingProvider(dim=1024)
    app = create_app(settings=settings, embedder=embedder, auto_init_db=True)

    # Seed packs + textbook & note RAG chunks + canary release
    with app.state.db_manager.SessionLocal() as session:
        import_packs_directory(session, packs_dir, channel="production")

        seed_chunks = [
            (
                "tb_ch09_p521_01",
                "textbook",
                1,
                "软件设计师教程（第5版）",
                4,
                "第9章 数据库技术基础 > 9.5 关系数据库的规范化",
                521,
                "BCNF（Boyce-Codd范式）是3NF的改进形式。若关系模式R属于1NF，且每个非平凡函数依赖X→Y的决定因素X都包含候选码，则R属于BCNF。BCNF消除了主属性对码的部分和传递函数依赖。",
            ),
            (
                "note_p023_01",
                "chapter_note",
                2,
                "软件设计师核心考点笔记（合并页码版）",
                4,
                "第4章 数据库 > 规范化与范式",
                23,
                "范式口诀：1NF属性不可分，2NF消除非主属性部分依赖，3NF消除非主属性传递依赖，BCNF要求所有决定因素都包含候选码。",
            ),
            (
                "tb_ch05_p256_01",
                "textbook",
                1,
                "软件设计师教程（第5版）",
                10,
                "第5章 软件工程基础知识 > 5.1 软件工程概述",
                256,
                "CMMI（能力成熟度模型集成）提供阶段式和连续式两种表示法。阶段式分为5个成熟度等级：1初始级、2已管理级、3已定义级、4量化管理级、5优化级。第3级已定义级建立了组织级标准过程。",
            ),
            (
                "note_p072_01",
                "chapter_note",
                2,
                "软件设计师核心考点笔记（合并页码版）",
                10,
                "第10章 软件工程 > CMMI成熟度",
                72,
                "CMMI阶段式五级速记：初管定量优（初始级、已管理级、已定义级、量化管理级、优化级），第3级已定义级核心是组织级标准过程文档化。",
            ),
        ]
        vecs = embedder.embed_texts([f"{c[5]}\n{c[7]}" for c in seed_chunks])
        for row, vec in zip(seed_chunks, vecs):
            session.add(
                KnowledgeChunk(
                    chunk_uid=row[0],
                    source_type=row[1],
                    source_priority=row[2],
                    book_title=row[3],
                    chapter_id=row[4],
                    section_path=row[5],
                    page_no=row[6],
                    content=row[7],
                    content_hash=hashlib.sha256(row[7].encode("utf-8")).hexdigest(),
                    embedding=vec,
                )
            )

        # Add an active canary release to verify canary vs production routing
        canary_manifest = {
            "globalVersion": "2026.05.2-canary",
            "minClientVersion": "1.0.0",
            "releaseNotes": "Canary release for testing",
            "chapters": [
                {
                    "chapterId": 4,
                    "version": 2,
                    "questionCount": 2,
                    "sha256": "a" * 64,
                    "bundleUrl": "https://cdn.example.com/rk/packs/ch04_v2.json.gz",
                    "filename": "ch04_v2.json.gz",
                }
            ],
            "vocab": None,
        }
        session.add(
            PublishRelease(
                channel="canary",
                global_version="2026.05.2-canary",
                min_client_version="1.0.0",
                release_notes="Canary release for testing",
                manifest_payload=canary_manifest,
                is_active=True,
            )
        )
        session.commit()

    with TestClient(app) as client:
        yield client, app, settings
